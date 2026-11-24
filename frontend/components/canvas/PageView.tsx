'use client';

/* A page, full size: its title, who is here, the save state, Share / Add to space / Synthesize, the
   live editor and the comment threads beside it. */

import Link from 'next/link';
import { useCallback, useEffect, useRef, useState } from 'react';
import type { Editor } from '@tiptap/react';
import { canvasApi, CanvasError, type PageDetail, type Person } from '@/lib/canvas/api';
import { CanvasEditor, type Collab, type PresenceEntry, type SaveState } from './CanvasEditor';
import { CommentsPanel, type PendingThread } from './CommentsPanel';
import { AddToSpaceDialog, Presence, SaveBadge, ShareDialog } from './PageBits';
import styles from './canvas.module.css';
import { ExportMenu } from '@/components/canvas/ExportMenu';

export function PageView({ id }: { id: number }) {
	const [detail, setDetail] = useState<PageDetail | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [people, setPeople] = useState<Person[]>([]);
	const [title, setTitle] = useState('');
	const [save, setSave] = useState<SaveState>('connecting');
	const [presence, setPresence] = useState<PresenceEntry[]>([]);
	const [editor, setEditor] = useState<Editor | null>(null);
	const [collab, setCollab] = useState<Collab | null>(null);
	const [activeMark, setActiveMark] = useState<string | null>(null);
	const [pending, setPending] = useState<PendingThread | null>(null);
	const [showComments, setShowComments] = useState(true);
	const [openCount, setOpenCount] = useState(0);
	const [dialog, setDialog] = useState<'share' | 'move' | null>(null);
	const [notice, setNotice] = useState<string | null>(null);
	const titleTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

	const load = useCallback(() => {
		canvasApi
			.page(id)
			.then((d) => {
				setDetail(d);
				setTitle(d.page.title);
			})
			.catch((e: unknown) =>
				setError(
					e instanceof CanvasError && e.status === 404
						? 'This page does not exist, or it is not shared with you.'
						: 'This page could not be opened.',
				),
			);
	}, [id]);
	useEffect(() => {
		load();
		canvasApi
			.people()
			.then(setPeople)
			.catch(() => setPeople([]));
	}, [load]);

	const onReady = useCallback((e: Editor | null, c: Collab | null) => {
		setEditor(e);
		setCollab(c);
	}, []);
	const onComment = useCallback((markId: string, anchor: string, askAgent: boolean) => {
		setPending({ markId, anchor, askAgent });
		setShowComments(true);
	}, []);

	if (error) {
		return (
			<div className={styles.page}>
				<div className={styles.pageInner}>
					<p className={styles.errMsg}>{error}</p>
					<Link href="/spaces" className={styles.link}>
						Back to Canvas
					</Link>
				</div>
			</div>
		);
	}
	if (!detail)
		return (
			<div className={styles.page}>
				<div className={styles.editorSkel} aria-busy="true" />
			</div>
		);

	const renameSoon = (t: string) => {
		setTitle(t);
		if (titleTimer.current) clearTimeout(titleTimer.current);
		titleTimer.current = setTimeout(() => {
			canvasApi.patchPage(id, { title: t }).catch(() => setNotice('The title was not saved'));
		}, 700);
	};

	return (
		<div className={styles.page}>
			<header className={styles.pageHead}>
				<nav className={styles.crumbs} aria-label="Breadcrumb">
					<Link href="/spaces">Canvas</Link>
					<span aria-hidden>›</span>
					<Link
						href={`/spaces/${detail.space.id}`}
						data-no-translate={detail.space.personal ? undefined : ''}
					>
						{detail.space.name}
					</Link>
				</nav>
				<div className={styles.pageTools}>
					<Presence list={presence} meName={detail.me.name} agent={detail.agent} />
					<SaveBadge state={save} />
					<button
						type="button"
						className={styles.ghostSm}
						onClick={() => setDialog('share')}
					>
						Share
					</button>
					{detail.can_edit && (
						<button
							type="button"
							className={styles.ghostSm}
							onClick={() => setDialog('move')}
						>
							Add to a shared canvas
						</button>
					)}
					<ExportMenu pageId={id} />
					<button
						type="button"
						className={showComments ? styles.ghostSmOn : styles.ghostSm}
						onClick={() => setShowComments((v) => !v)}
						aria-pressed={showComments}
					>
						Comments{openCount ? ` (${openCount})` : ''}
					</button>
				</div>
			</header>

			<div className={`${styles.pageBody} ${showComments ? styles.pageBodySplit : ''}`}>
				<main className={styles.paper}>
					<input
						className={styles.titleInput}
						value={title}
						onChange={(e) => renameSoon(e.target.value)}
						readOnly={!detail.can_edit}
						aria-label="Page title"
						data-no-translate
						maxLength={200}
					/>
					{!detail.can_edit && (
						<p className={styles.muted}>
							You can read and comment on this page; its editors change it.
						</p>
					)}
					{notice && (
						<p className={styles.errMsg} role="status">
							{notice}
						</p>
					)}
					<CanvasEditor
						pageId={id}
						canEdit={detail.can_edit}
						me={detail.me}
						agent={detail.agent}
						people={people}
						activeMark={activeMark}
						onReady={onReady}
						onStatus={setSave}
						onPresence={setPresence}
						onComment={onComment}
						onThreadClick={(m) => {
							setActiveMark(m);
							setShowComments(true);
						}}
						onNotice={setNotice}
					/>
				</main>
				{showComments && (
					<aside className={styles.side}>
						<CommentsPanel
							pageId={id}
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
					</aside>
				)}
			</div>

			{dialog === 'share' && (
				<ShareDialog
					spaceId={detail.space.id}
					personal={detail.space.personal}
					onClose={() => setDialog(null)}
				/>
			)}
			{dialog === 'move' && (
				<AddToSpaceDialog
					pageId={id}
					currentSpace={detail.space.id}
					onClose={() => setDialog(null)}
					onMoved={() => {
						setDialog(null);
						load();
					}}
				/>
			)}
		</div>
	);
}
