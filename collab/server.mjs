// Live collaboration for ECL Narrator pages (canvas, Spaces).
//
// A Hocuspocus server: every page is one Yjs document named `page:<id>`. People (and the agent's
// edits, applied in the editor of whoever asked) sync through it in real time; presence and carets
// travel as Yjs awareness. The document is kept in Postgres (`ecl_narrator.page.ydoc`), and on every
// store (debounced) the page is also written as TipTap JSON (`page.snapshot`) and plain text
// (`page.text`), so the API can read it for search, the agent and the Word / PowerPoint / Excel synthesis.
//
// Access: a connection needs a short-lived HS256 token minted by the web app (app/api/canvas/token)
// for exactly this page; viewers connect read-only. The key is derived from AUTH_SECRET.

import { createHash } from 'node:crypto';
import { Server } from '@hocuspocus/server';
import { Database } from '@hocuspocus/extension-database';
import { jwtVerify } from 'jose';
import pg from 'pg';
import * as Y from 'yjs';

const env = process.env;
if (!env.AUTH_SECRET) {
	console.error('collab: AUTH_SECRET is not set; refusing to start');
	process.exit(1);
}
// the same derivation as frontend/lib/canvas/token.ts: a key of its own, never AUTH_SECRET itself
const KEY = createHash('sha256').update(`ecl-narrator-collab|${env.AUTH_SECRET}`).digest();
const ISSUER = 'ecl-narrator';
const AUDIENCE = 'ecl-collab';

const pool = new pg.Pool({
	host: env.COLLAB_DB_HOST || env.POSTGRES_HOST || 'postgres',
	port: Number(env.COLLAB_DB_PORT || env.POSTGRES_PORT || 5432),
	user: env.POSTGRES_USER || 'postgres',
	password: env.POSTGRES_PASSWORD,
	database: env.COLLAB_DATABASE || 'ecl_narrator',
	max: 8,
});

const pageId = (documentName) => {
	const m = /^page:(\d+)$/.exec(documentName);
	return m ? Number(m[1]) : null;
};

// ---------------------------------------------------------------- Yjs -> TipTap JSON + text

function textNodes(ytext) {
	return ytext
		.toDelta()
		.filter((d) => typeof d.insert === 'string' && d.insert.length)
		.map((d) => {
			const node = { type: 'text', text: d.insert };
			const marks = Object.entries(d.attributes ?? {}).map(([type, attrs]) => {
				const name = type.split('--')[0]; // y-prosemirror names overlapping marks "<mark>--<hash>"
				return attrs && typeof attrs === 'object' && Object.keys(attrs).length ? { type: name, attrs } : { type: name };
			});
			if (marks.length) node.marks = marks;
			return node;
		});
}

function toJSON(item) {
	if (item instanceof Y.XmlText) return textNodes(item);
	if (item instanceof Y.XmlElement) {
		const node = { type: item.nodeName };
		const attrs = item.getAttributes();
		if (Object.keys(attrs).length) node.attrs = attrs;
		const content = item.toArray().flatMap((c) => toJSON(c));
		if (content.length) node.content = content;
		return [node];
	}
	return [];
}

function snapshotOf(doc) {
	const frag = doc.getXmlFragment('default');
	return { type: 'doc', content: frag.toArray().flatMap((c) => toJSON(c)) };
}

/** Plain text of a page: every block on its own line; a saved answer by its question and text. */
function plainText(node) {
	if (!node) return '';
	if (node.type === 'text') return node.text ?? '';
	if (node.type === 'eclAnswer') {
		try {
			const a = JSON.parse(node.attrs?.data ?? '{}');
			return `[Saved answer] ${a.question ?? ''}\n${a.text ?? ''}`;
		} catch {
			return '[Saved answer]';
		}
	}
	if (node.type === 'hardBreak') return '\n';
	const inner = (node.content ?? []).map(plainText).join(node.type === 'doc' ? '\n' : '');
	return ['paragraph', 'heading', 'blockquote', 'listItem', 'codeBlock'].includes(node.type) ? `${inner}\n` : inner;
}

// ---------------------------------------------------------------- TipTap JSON -> Yjs (a page the API made)

// A page created by the API (an agent task's report) has its TipTap JSON (`page.snapshot`) but no Yjs
// state yet. On first open the live document is built from it, the way y-prosemirror stores a page:
// an element per node (attributes = node attrs), a text per run of text nodes (attributes = marks).
function fillText(ytext, nodes) {
	let at = 0;
	for (const n of nodes) {
		const text = n.text ?? '';
		if (!text) continue;
		const attrs = {};
		for (const m of n.marks ?? []) attrs[m.type] = m.attrs ?? {};
		ytext.insert(at, text, attrs);
		at += text.length;
	}
}

function fillChildren(parent, nodes) {
	const items = [];
	let run = [];
	for (const n of nodes ?? []) {
		if (n?.type === 'text') run.push(n);
		else if (n?.type) {
			if (run.length) items.push({ run });
			run = [];
			items.push({ node: n });
		}
	}
	if (run.length) items.push({ run });
	for (const it of items) {
		if (it.run) {
			const yt = new Y.XmlText();
			parent.insert(parent.length, [yt]);
			fillText(yt, it.run);
		} else {
			const el = new Y.XmlElement(it.node.type);
			parent.insert(parent.length, [el]);
			for (const [k, v] of Object.entries(it.node.attrs ?? {})) if (v !== null && v !== undefined) el.setAttribute(k, v);
			fillChildren(el, it.node.content);
		}
	}
}

function docFromSnapshot(snap) {
	const doc = new Y.Doc();
	doc.transact(() => fillChildren(doc.getXmlFragment('default'), snap?.content ?? []));
	return doc;
}

// ---------------------------------------------------------------- server

const server = new Server({
	name: 'ecl-narrator-collab',
	port: Number(env.COLLAB_PORT || 1234),
	address: env.COLLAB_ADDRESS || '0.0.0.0',
	quiet: true,
	debounce: 1500,
	maxDebounce: 8000,
	websocketOptions: { maxPayload: 8 * 1024 * 1024 },

	async onAuthenticate({ token, documentName, connectionConfig }) {
		const id = pageId(documentName);
		if (!id || !token) throw new Error('Not allowed');
		let payload;
		try {
			({ payload } = await jwtVerify(token, KEY, { issuer: ISSUER, audience: AUDIENCE, algorithms: ['HS256'] }));
		} catch {
			throw new Error('Not allowed');
		}
		if (Number(payload.page_id) !== id || typeof payload.sub !== 'string') throw new Error('Not allowed');
		const exists = await pool.query('SELECT 1 FROM page WHERE id = $1', [id]);
		if (!exists.rowCount) throw new Error('Not allowed');
		connectionConfig.readOnly = payload.can_edit !== true;
		return { user: { id: payload.sub, name: String(payload.name ?? '') }, pageId: id };
	},

	extensions: [
		new Database({
			fetch: async ({ documentName }) => {
				const id = pageId(documentName);
				if (!id) return null;
				const r = await pool.query('SELECT ydoc, snapshot FROM page WHERE id = $1', [id]);
				const row = r.rows[0];
				if (row?.ydoc) return new Uint8Array(row.ydoc);
				// made by the API with content but never opened: build the live document from its snapshot
				const snap = row?.snapshot;
				if (snap && Array.isArray(snap.content) && snap.content.length) return Y.encodeStateAsUpdate(docFromSnapshot(snap));
				return null;
			},
			store: async ({ documentName, state, document, lastContext }) => {
				const id = pageId(documentName);
				if (!id) return;
				const snap = snapshotOf(document);
				const text = plainText(snap).replace(/\n{3,}/g, '\n\n').trim().slice(0, 200000);
				await pool.query(
					`UPDATE page SET ydoc = $1, snapshot = $2, text = $3, updated_at = now(),
					        updated_by = COALESCE($4, updated_by) WHERE id = $5`,
					[state, JSON.stringify(snap), text, lastContext?.user?.id ?? null, id],
				);
			},
		}),
	],
});

await server.listen();
console.log(`collab: listening on ${server.webSocketURL}`);

const stop = async () => {
	await server.destroy();
	await pool.end();
	process.exit(0);
};
process.on('SIGTERM', stop);
process.on('SIGINT', stop);
