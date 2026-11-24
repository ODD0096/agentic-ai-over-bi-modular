'use client';

/* The canvas beside the chat: the open page, live, with its comments; pick another page or make a
   new one; open it full size in Spaces. Resizable from its inner edge. */

import Link from 'next/link';
import { useCallback, useEffect, useRef, useState } from 'react';
import type { Editor } from '@tiptap/react';
import {
	canvasApi,
	CanvasError,
	type PageDetail,
	type PageSummary,
	type Person,
} from '@/lib/canvas/api';
import { CanvasEditor, type Collab, type PresenceEntry, type SaveState } from './CanvasEditor';
import { CommentsPanel, type PendingThread } from './CommentsPanel';
import { useCanvas } from './CanvasContext';
import { Presence, SaveBadge } from './PageBits';
import styles from './canvas.module.css';
import { ExportMenu } from '@/components/canvas/ExportMenu';

const WIDTH_KEY = 'ecl.canvas.width';
const readWidth = () => {
	try {
		const v = Number(localStorage.getItem(WIDTH_KEY));
		return v >= 340 && v <= 1400 ? v : 480;
	} catch {
		return 480;
	}
};

export function CanvasPanel() {
	const ctx = useCanvas();
	// read once on the client (the panel renders nothing on the server: it opens on demand)
	const [width, setWidth] = useState(() => (typeof window === 'undefined' ? 480 : readWidth()));
	const [detail, setDetail] = useState<PageDetail | null>(null);
	const [pages, setPages] = useState<PageSummary[]>([]);
	const [people, setPeople] = useState<Person[]>([]);
	const [tab, setTab] = useState<'page' | 'comments'>('page');
	const [save, setSave] = useState<SaveState>('connecting');
	const [presence, setPresence] = useState<PresenceEntry[]>([]);
	const [editor, setEditor] = useState<Editor | null>(null);
	const [collab, setCollab] = useState<Collab | null>(null);
	const [activeMark, setActiveMark] = useState<string | null>(null);
	const [pending, setPending] = useState<PendingThread | null>(null);
	const [openCount, setOpenCount] = useState(0);
	const [notice, setNotice] = useState<string | null>(null);
	const drag = useRef<{ x: number; w: number } | null>(null);
	const pageId = ctx?.pageId ?? null;
	const attach = ctx?.attach;
	const setPageId = ctx?.setPageId;

	useEffect(() => {
		canvasApi
			.people()
			.then(setPeople)
			.catch(() => setPeople([]));
	}, []);

	const loadPages = useCallback(() => {
		canvasApi
			.pages()
			.then(setPages)
			.catch(() => setPages([]));
	}, []);

	useEffect(() => {
		if (!pageId) return;
		let alive = true;
		canvasApi
			.page(pageId)
			.then((d) => alive && setDetail(d))
			.catch((e: unknown) => {
				// a remembered page that is gone or no longer shared: fall back to your own canvas
				if (alive && e instanceof CanvasError && e.status === 404 && setPageId)
					canvasApi
						.myCanvas()
						.then((p) => alive && setPageId(p.id))
						.catch(() => undefined);
			});
		loadPages();
		return () => {
			alive = false;
		};
	}, [pageId, loadPages, setPageId]);

	const onReady = useCallback((e: Editor | null, c: Collab | null) => {
		setEditor(e);
		setCollab(c);
	}, []);
	useEffect(() => {
		attach?.(editor, !!detail?.can_edit);
	}, [attach, editor, detail?.can_edit]);
	useEffect(() => () => attach?.(null, false), [attach]);

	if (!ctx?.open) return null;

	const onPointerDown = (e: React.PointerEvent) => {
		drag.current = { x: e.clientX, w: width };
		(e.target as HTMLElement).setPointerCapture(e.pointerId);
	};
	const onPointerMove = (e: React.PointerEvent) => {
		if (!drag.current) return;
		const rtl = document.documentElement.dir === 'rtl';
		const dx = (e.clientX - drag.current.x) * (rtl ? 1 : -1);
		setWidth(
			Math.min(Math.max(drag.current.w + dx, 340), Math.min(1400, window.innerWidth - 360)),
		);
	};
	const onPointerUp = () => {
		drag.current = null;
		try {
			localStorage.setItem(WIDTH_KEY, String(width));
		} catch {
			/* the width is not remembered */
		}
	};

	const newPage = async () => {
		const me = await canvasApi.me();
		const p = await canvasApi.createPage(me.personal_space_id, 'Canvas');
		ctx.setPageId(p.id);
	};

	return (
		<aside
			className={styles.panel}
			style={{ ['--cv-w' as string]: `${width}px` }}
			aria-label="Canvas"
		>
			<div
				className={styles.resize}
				role="separator"
				aria-orientation="vertical"
				aria-label="Resize the canvas"
				onPointerDown={onPointerDown}
				onPointerMove={onPointerMove}
				onPointerUp={onPointerUp}
			/>
			<div className={styles.panelHead}>
				<select
					className={styles.pagePick}
					aria-label="Canvas page"
					value={pageId ?? ''}
					onChange={(e) => {
						if (e.target.value === 'new') void newPage();
						else if (e.target.value) ctx.setPageId(Number(e.target.value));
					}}
				>
					{!pages.some((p) => p.id === pageId) && detail && (
						<option value={detail.page.id}>{detail.page.title}</option>
					)}
					{pages.map((p) => (
						<option key={p.id} value={p.id}>
							{p.title} · {p.space_name}
						</option>
					))}
					<option value="new">+ New page</option>
				</select>
				<div className={styles.panelTools}>
					{detail && (
						<Presence list={presence} meName={detail.me.name} agent={detail.agent} />
					)}
					<SaveBadge state={save} />
					{pageId && <ExportMenu pageId={pageId} />}
					{pageId && (
						<Link
							href={`/pages/${pageId}`}
							className={styles.ghostSm}
							title="Open in Canvas: full size, share, add to a space"
						>
							Open in Canvas
						</Link>
					)}
					<button
						type="button"
						className={styles.iconBtn}
						onClick={ctx.closeCanvas}
						aria-label="Close the canvas"
					>
						×
					</button>
				</div>
			</div>
			<div className={styles.panelTabs} role="tablist">
				<button
					type="button"
					role="tab"
					aria-selected={tab === 'page'}
					className={tab === 'page' ? styles.segOn : styles.segBtn}
					onClick={() => setTab('page')}
				>
					Page
				</button>
				<button
					type="button"
					role="tab"
					aria-selected={tab === 'comments'}
					className={tab === 'comments' ? styles.segOn : styles.segBtn}
					onClick={() => setTab('comments')}
				>
					Comments{openCount ? ` (${openCount})` : ''}
				</button>
			</div>
			{(ctx.error || notice) && (
				<p className={styles.errMsg} role="status">
					{ctx.error ?? notice}{' '}
					<button
						type="button"
						className={styles.linkMuted}
						onClick={() => (ctx.error ? ctx.clearError() : setNotice(null))}
					>
						Dismiss
					</button>
				</p>
			)}
			<div className={styles.panelBody}>
				{!pageId || !detail ? (
					<div className={styles.editorSkel} aria-busy="true" />
				) : (
					<>
						<div className={styles.panelPaper} hidden={tab !== 'page'}>
							<p className={styles.panelTitle} data-no-translate>
								{detail.page.title}
							</p>
							<CanvasEditor
								key={pageId}
								pageId={pageId}
								canEdit={detail.can_edit}
								me={detail.me}
								agent={detail.agent}
								people={people}
								compact
								activeMark={activeMark}
								onReady={onReady}
								onStatus={setSave}
								onPresence={setPresence}
								onComment={(markId, anchor, askAgent) => {
									setPending({ markId, anchor, askAgent });
									setTab('comments');
								}}
								onThreadClick={(m) => {
									setActiveMark(m);
									setTab('comments');
								}}
								onNotice={setNotice}
							/>
						</div>
						<div hidden={tab !== 'comments'}>
							<CommentsPanel
								key={pageId}
								pageId={pageId}
								editor={editor}
								collab={collab}
								canEdit={detail.can_edit}
								me={detail.me}
								agent={detail.agent}
								people={people}
								activeMark={activeMark}
								onActiveMark={setActiveMark}
								pending={pending}
								onPendingDone={() => setPending(null)}
								onCount={setOpenCount}
							/>
						</div>
					</>
				)}
			</div>
		</aside>
	);
}
