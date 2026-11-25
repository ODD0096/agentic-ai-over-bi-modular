'use client';

/* The chat's canvas: which page is open beside the chat, and "Save to canvas" on every answer.
   A saved answer goes into the open page as one block (question, explanation, rows, SQL, the visual's
   OpenUI program) and appears live for everyone on that page.
   Every conversation has its own canvas page: a new conversation starts with an empty one (made in your
   personal space when the canvas is first opened or an answer is saved), and going back to a conversation
   opens its page again. Conversations from before this kept "My canvas". Pages stay in Spaces. */

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import type { Editor } from '@tiptap/react';
import type { ChatMessage } from '@/types/chat';
import { ANSWER_NODE, encodeAnswer, type SavedAnswer } from '@lib/canvas/answer';
import { canvasApi } from '@lib/canvas/api';
import { parseSqlResponse } from '@lib/parseSqlResponse';
import { chartRows } from '@components/chatPage/OpenUIAnswer';
import styles from './canvas.module.css';
import { answerUiBrowserService } from '@core/services/browser/answerUi';


type Ctx = {
	open: boolean;
	pageId: number | null;
	openCanvas: (pageId?: number) => void;
	closeCanvas: () => void;
	setPageId: (id: number) => void;
	attach: (editor: Editor | null, canEdit: boolean) => void;
	save: (message: ChatMessage) => Promise<void>;
	saved: Set<string>;
	messages: ChatMessage[];
	isLoading: boolean;
	error: string | null;
	clearError: () => void;
	/** the open conversation (null before the first question is sent), for actions that refer to its answers */
	conversationId: string | null;
};

const CanvasCtx = createContext<Ctx | null>(null);
export const useCanvas = () => useContext(CanvasCtx);

/* which canvas page belongs to which conversation, kept in this browser */
const KEY = 'ecl.canvas.byConversation';
const readMap = (): Record<string, number> => {
	try {
		return JSON.parse(localStorage.getItem(KEY) || '{}') as Record<string, number>;
	} catch {
		return {};
	}
};
const link = (conversationId: string, pageId: number) => {
	try {
		localStorage.setItem(KEY, JSON.stringify({ ...readMap(), [conversationId]: pageId }));
	} catch {
		/* the conversation opens "My canvas" next time */
	}
};
const stamp = () => new Date().toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

const stripFences = (s: string) => s.replace(/```[\s\S]*?```/g, '').trim();
const asValue = (v: unknown) => (typeof v === 'string' && v.trim() !== '' && !isNaN(Number(v)) ? Number(v) : v);

/** Everything one turn of the chat said: the question, the explanation, the SQL and the answer's rows. */
export function turnOf(messages: ChatMessage[], id: string): { last: boolean; answer: Omit<SavedAnswer, 'saved_at' | 'saved_by'> } | null {
	const idx = messages.findIndex((m) => m.id === id);
	if (idx < 0 || messages[idx].role !== 'assistant') return null;
	let start = idx;
	while (start > 0 && messages[start - 1].role !== 'user') start--;
	let end = idx;
	while (end < messages.length - 1 && messages[end + 1].role !== 'user') end++;
	const turn = messages.slice(start, end + 1).filter((m) => m.role === 'assistant');
	const question = start > 0 ? messages[start - 1].content : '';
	let rows: Record<string, unknown>[] = [];
	let chartId: string | null = null;
	for (const m of turn) {
		const r = chartRows(m.content);
		if (r?.length) {
			rows = r;
			chartId = m.id;
			break;
		}
	}
	if (!rows.length) {
		const withRows = turn.find((m) => m.sqlResponse);
		const t = parseSqlResponse(withRows?.sqlResponse);
		if (t) rows = t.rows.map((r) => Object.fromEntries(t.columns.map((c) => [c, asValue(r[c])])));
	}
	const columns = rows[0] ? Object.keys(rows[0]) : [];
	return {
		last: turn[turn.length - 1]?.id === id,
		answer: {
			message_id: chartId ?? id,
			question,
			text: turn.map((m) => stripFences(m.content)).filter(Boolean).join('\n\n'),
			rows,
			columns,
			sql: turn.find((m) => m.sql)?.sql ?? null,
			source: null,
			renderer: chartId ? 'openui' : rows.length === 1 && columns.length === 1 ? 'sentence' : 'table',
		},
	};
}

export function CanvasProvider({
	messages,
	isLoading,
	conversationId,
	children,
}: {
	messages: ChatMessage[];
	isLoading: boolean;
	/** the open conversation; null for a new one that has not been sent yet */
	conversationId: string | null;
	children: ReactNode;
}) {
	const [open, setOpen] = useState(false);
	const [pageId, setPage] = useState<number | null>(null);
	const [saved, setSaved] = useState<Set<string>>(new Set());
	const [error, setError] = useState<string | null>(null);
	const editorRef = useRef<{ editor: Editor | null; canEdit: boolean }>({ editor: null, canEdit: false });
	const queue = useRef<SavedAnswer[]>([]);
	const meName = useRef<string | null>(null);

	const insert = (editor: Editor, a: SavedAnswer) => {
		editor
			.chain()
			.insertContentAt(editor.state.doc.content.size, [{ type: ANSWER_NODE, attrs: { data: encodeAnswer(a) } }, { type: 'paragraph' }])
			.run();
	};

	const pageRef = useRef<number | null>(null);
	const convRef = useRef<string | null>(conversationId);
	const setPageId = useCallback((id: number) => {
		pageRef.current = id;
		setPage(id);
		if (convRef.current) link(convRef.current, id);
	}, []);

	// The page for this conversation: its own, "My canvas" for one from before, a new empty one for a new chat.
	const ensurePage = useCallback(() => {
		if (pageRef.current) return;
		const conv = convRef.current;
		const mine = conv ? readMap()[conv] : undefined;
		if (mine) return setPageId(mine);
		const made = conv
			? canvasApi.myCanvas()
			: canvasApi.me().then((m) => canvasApi.createPage(m.personal_space_id, `Canvas · ${stamp()}`));
		made.then((p) => convRef.current === conv && setPageId(p.id)).catch(() => setError('The canvas could not be opened'));
	}, [setPageId]);

	// Switching conversation switches the page; the first question of a new chat keeps the page it started with.
	const [seenConv, setSeenConv] = useState(conversationId);
	if (seenConv !== conversationId) {
		setSeenConv(conversationId);
		if (!(seenConv === null && conversationId)) {
			setPage(null);
			setSaved(new Set());
		}
	}
	useEffect(() => {
		const prev = convRef.current;
		convRef.current = conversationId;
		if (prev === conversationId) return;
		if (prev === null && conversationId) {
			if (pageRef.current) link(conversationId, pageRef.current);
			return;
		}
		pageRef.current = null;
		queue.current = [];
		// after this render, so the page switch never sets state inside the effect itself
		if (open) void Promise.resolve().then(ensurePage);
	}, [conversationId, open, ensurePage]);

	const openCanvas = useCallback(
		(id?: number) => {
			setOpen(true);
			if (id) return setPageId(id);
			ensurePage();
		},
		[setPageId, ensurePage],
	);

	const attach = useCallback((editor: Editor | null, canEdit: boolean) => {
		editorRef.current = { editor, canEdit };
		if (editor && !canEdit && queue.current.length) {
			setError('You can only read this page: pick or make a page you can edit to save answers to it.');
			return;
		}
		if (editor && canEdit && queue.current.length) {
			const items = queue.current.splice(0);
			for (const a of items) insert(editor, a);
		}
	}, []);

	const save = useCallback(
		async (message: ChatMessage) => {
			const t = turnOf(messages, message.id);
			if (!t) return;
			setError(null);
			if (!meName.current) meName.current = await canvasApi.me().then((m) => m.me.name).catch(() => '');
			// the visual's OpenUI program, when the answer has one
			const source = t.answer.renderer === 'openui'
				? await answerUiBrowserService.getOpenUiAnswer(t.answer.message_id)
						.then((r) => (r.ok ? (r.json() as Promise<{ source?: string }>) : null))
						.then((d) => d?.source ?? null)
						.catch(() => null)
				: null;
			const a: SavedAnswer = { ...t.answer, source, saved_at: new Date().toISOString(), saved_by: meName.current ?? '' };
			const { editor, canEdit } = editorRef.current;
			if (open && editor && canEdit) insert(editor, a);
			else if (open && editor && !canEdit) {
				setError('You can only read this page: pick or make a page you can edit to save answers to it.');
				return;
			} else {
				queue.current.push(a);
				openCanvas();
			}
			setSaved((s) => new Set(s).add(message.id));
		},
		[messages, open, openCanvas],
	);

	const value = useMemo<Ctx>(
		() => ({
			open,
			pageId,
			openCanvas,
			closeCanvas: () => setOpen(false),
			setPageId,
			attach,
			save,
			saved,
			messages,
			isLoading,
			error,
			clearError: () => setError(null),
			conversationId,
		}),
		[open, pageId, openCanvas, setPageId, attach, save, saved, messages, isLoading, error, conversationId],
	);
	return <CanvasCtx.Provider value={value}>{children}</CanvasCtx.Provider>;
}

/** "Save to canvas" on the last assistant message of a turn (the answer as a whole). */
export function SaveToCanvas({ message }: { message: ChatMessage }) {
	const ctx = useCanvas();
	const t = useMemo(() => (ctx ? turnOf(ctx.messages, message.id) : null), [ctx, message.id]);
	if (!ctx || !t?.last) return null;
	const isLatest = ctx.messages[ctx.messages.length - 1]?.id === message.id;
	if (ctx.isLoading && isLatest) return null;
	const done = ctx.saved.has(message.id);
	return (
		<button
			type="button"
			className={done ? styles.saveBtnDone : styles.saveBtn}
			onClick={() => void ctx.save(message)}
			title={done ? 'Saved to the canvas — save again to add it once more' : 'Save this answer to the canvas'}
		>
			<span aria-hidden>{done ? '✓' : '+'}</span> {done ? 'Saved to canvas' : 'Save to canvas'}
		</button>
	);
}

/** Open or close the canvas beside the chat. */
export function CanvasToggle() {
	const ctx = useCanvas();
	if (!ctx) return null;
	return (
		<button
			type="button"
			className={ctx.open ? styles.toggleOn : styles.toggle}
			aria-pressed={ctx.open}
			onClick={() => (ctx.open ? ctx.closeCanvas() : ctx.openCanvas())}
			title="Your canvas: save answers, write and comment together, then synthesize"
		>
			<svg viewBox="0 0 20 20" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden>
				<rect x="3" y="3.5" width="14" height="13" rx="2" />
				<path d="M11.5 3.5v13" />
			</svg>
			Canvas
		</button>
	);
}
