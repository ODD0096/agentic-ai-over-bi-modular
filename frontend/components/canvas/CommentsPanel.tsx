'use client';

/* Comment threads on a page: each hangs on highlighted text. Mention a colleague or the agent with @.
   When the agent is mentioned it answers in the thread, or — when asked to change the text — rewrites
   the highlighted text in the page for everyone, and the thread keeps the change with Undo. */

import { useCallback, useEffect, useRef, useState } from 'react';
import type { Editor } from '@tiptap/react';
import { AgentAvatar } from '@/components/personal/agents';
import { canvasApi, colourOf, initials, timeAgo, type AgentInfo, type Comment, type MentionRef, type Person, type Thread } from '@/lib/canvas/api';
import { markRange } from './extensions';
import { removeMark, replaceAtMark, type Collab } from './CanvasEditor';
import { mentionOptions, type MentionOption } from './mentions';
import styles from './canvas.module.css';

export type PendingThread = { markId: string; anchor: string; askAgent: boolean };

type Props = {
	pageId: number;
	editor: Editor | null;
	collab: Collab | null;
	canEdit: boolean;
	me: Person;
	agent: AgentInfo;
	people: Person[];
	activeMark: string | null;
	onActiveMark: (id: string | null) => void;
	pending: PendingThread | null;
	onPendingDone: () => void;
	onCount?: (open: number) => void;
};

export function CommentsPanel(p: Props) {
	const [threads, setThreads] = useState<Thread[]>([]);
	const [show, setShow] = useState<'open' | 'resolved'>('open');
	const [busy, setBusy] = useState<number | 'new' | null>(null);
	const [error, setError] = useState<string | null>(null);
	const seen = useRef(0);
	const { onCount, pageId, collab } = p;

	const load = useCallback(() => {
		canvasApi
			.threads(pageId)
			.then((t) => {
				setThreads(t);
				onCount?.(t.filter((x) => x.status === 'open').length);
			})
			.catch(() => undefined);
	}, [pageId, onCount]);

	// others' changes to the comments arrive as a bumped "cv" in their presence; a slow poll as a fallback
	useEffect(() => {
		load();
		const t = setInterval(load, 20000);
		const aw = collab?.provider.awareness;
		const onChange = () => {
			let max = 0;
			aw?.getStates().forEach((s) => {
				const cv = (s as { cv?: number }).cv ?? 0;
				if (cv > max) max = cv;
			});
			if (max > seen.current) {
				seen.current = max;
				load();
			}
		};
		aw?.on('change', onChange);
		return () => {
			clearInterval(t);
			aw?.off('change', onChange);
		};
	}, [load, collab]);

	const announce = () => {
		const v = Date.now();
		seen.current = v;
		collab?.provider.setAwarenessField('cv', v);
		load();
	};

	const askAgent = async (thread: { id: number; mark_id: string; anchor_text: string }, instruction: string) => {
		const range = p.editor ? markRange(p.editor.state.doc, thread.mark_id) : null;
		collab?.provider.setAwarenessField('agent', { name: p.agent.name, look: p.agent.look, task: 'thinking' });
		try {
			const r = await canvasApi.agent(pageId, {
				mode: 'auto',
				instruction,
				selection: range?.text ?? thread.anchor_text,
				thread_id: thread.id,
				mark_id: thread.mark_id,
			});
			if (r.kind === 'rewrite' && p.canEdit && p.editor && range) replaceAtMark(p.editor, thread.mark_id, r.text);
		} finally {
			collab?.provider.setAwarenessField('agent', null);
		}
	};

	const send = async (text: string, mentions: MentionRef[], thread: Thread | null) => {
		setError(null);
		const target = thread ?? null;
		setBusy(target ? target.id : 'new');
		try {
			let t: { id: number; mark_id: string; anchor_text: string };
			if (target) {
				await canvasApi.comment(pageId, { thread_id: target.id, body: text, mentions });
				t = target;
			} else if (p.pending) {
				const c = await canvasApi.comment(pageId, { mark_id: p.pending.markId, anchor_text: p.pending.anchor, body: text, mentions });
				t = { id: c.id, mark_id: p.pending.markId, anchor_text: p.pending.anchor };
				p.onPendingDone();
				p.onActiveMark(p.pending.markId);
			} else return;
			announce();
			if (mentions.some((m) => m.kind === 'agent')) {
				const instruction = text.replace(new RegExp(`@${escapeRe(p.agent.name)}\\b`, 'g'), '').trim() || text;
				await askAgent(t, instruction);
				announce();
			}
		} catch (e) {
			setError(e instanceof Error ? e.message : 'The comment was not saved');
		} finally {
			setBusy(null);
		}
	};

	const undo = async (c: Comment, back: boolean) => {
		if (!c.action || !p.editor) return;
		const ok = replaceAtMark(p.editor, c.action.mark_id, back ? c.action.before : c.action.after);
		if (!ok) {
			setError('The highlighted text is no longer in the page');
			return;
		}
		await canvasApi.patchComment(c.id, { action_status: back ? 'undone' : 'applied' }).catch(() => undefined);
		announce();
	};

	const setStatus = async (t: Thread, status: 'open' | 'resolved') => {
		await canvasApi.patchComment(t.id, { status }).catch(() => undefined);
		announce();
	};

	const remove = async (t: Thread) => {
		await canvasApi.deleteComment(t.id).catch(() => undefined);
		if (p.editor && p.canEdit) removeMark(p.editor, t.mark_id);
		announce();
	};

	const visible = threads.filter((t) => t.status === show);
	const open = threads.filter((t) => t.status === 'open').length;

	return (
		<section className={styles.comments} aria-label="Comments">
			<div className={styles.commentsHead}>
				<b>Comments</b>
				<div className={styles.seg} role="tablist">
					<button type="button" role="tab" aria-selected={show === 'open'} className={show === 'open' ? styles.segOn : styles.segBtn} onClick={() => setShow('open')}>
						Open {open ? `(${open})` : ''}
					</button>
					<button type="button" role="tab" aria-selected={show === 'resolved'} className={show === 'resolved' ? styles.segOn : styles.segBtn} onClick={() => setShow('resolved')}>
						Resolved
					</button>
				</div>
			</div>
			{error && <p className={styles.errMsg}>{error}</p>}

			{p.pending && (
				<div className={`${styles.thread} ${styles.threadOn}`}>
					<blockquote className={styles.quote} data-no-translate>
						{p.pending.anchor}
					</blockquote>
					<Composer
						agent={p.agent}
						people={p.people}
						meId={p.me.id}
						autoFocus
						initial={p.pending.askAgent ? `@${p.agent.name} ` : ''}
						initialMentions={p.pending.askAgent ? [{ kind: 'agent', id: 'agent', name: p.agent.name }] : []}
						busy={busy === 'new'}
						placeholder={p.pending.askAgent ? `Ask ${p.agent.name} to rewrite or explain…` : 'Comment, or @ to mention…'}
						onSend={(text, mentions) => send(text, mentions, null)}
						onCancel={() => {
							if (p.editor && p.pending) removeMark(p.editor, p.pending.markId);
							p.onPendingDone();
						}}
					/>
				</div>
			)}

			{!visible.length && !p.pending && (
				<p className={styles.muted}>
					{show === 'open' ? `Select text in the page to comment, or to ask ${p.agent.name}.` : 'No resolved comments.'}
				</p>
			)}

			{visible.map((t) => (
				<article
					key={t.id}
					className={`${styles.thread} ${p.activeMark === t.mark_id ? styles.threadOn : ''}`}
					onClick={() => {
						p.onActiveMark(t.mark_id);
						if (p.editor) {
							const r = markRange(p.editor.state.doc, t.mark_id);
							if (r) p.editor.commands.setTextSelection({ from: r.from, to: r.to });
						}
					}}
				>
					<blockquote className={styles.quote} data-no-translate>
						{t.anchor_text}
					</blockquote>
					{t.comments.map((c) => (
						<div key={c.id} className={styles.comment}>
							<div className={styles.commentHead}>
								{c.author_kind === 'agent' ? (
									<AgentAvatar look={p.agent.look} size={22} />
								) : (
									<span className={styles.avatarSm} style={{ background: colourOf(`person:${c.author_id}`) }} aria-hidden>
										{initials(c.author_name)}
									</span>
								)}
								<b data-no-translate>{c.author_name}</b>
								<time>{timeAgo(c.created_at)}</time>
							</div>
							<p className={styles.commentBody} data-no-translate>
								{highlightMentions(c.body)}
							</p>
							{c.action && p.canEdit && (
								<button
									type="button"
									className={styles.link}
									onClick={(e) => {
										e.stopPropagation();
										void undo(c, c.action!.status !== 'undone');
									}}
								>
									{c.action.status === 'undone' ? 'Apply again' : 'Undo'}
								</button>
							)}
						</div>
					))}
					{busy === t.id && (
						<p className={styles.agentWorking}>
							<span className={styles.pulse} aria-hidden /> Working on it…
						</p>
					)}
					<div className={styles.threadFoot} onClick={(e) => e.stopPropagation()}>
						{t.status === 'open' ? (
							<>
								<Composer agent={p.agent} people={p.people} meId={p.me.id} busy={busy === t.id} placeholder="Reply, or @ to mention…" onSend={(text, m) => send(text, m, t)} compact />
								<div className={styles.threadActions}>
									<button type="button" className={styles.ghostSm} onClick={() => setStatus(t, 'resolved')}>
										Resolve
									</button>
									{(t.comments[0]?.author_id === p.me.id || p.canEdit) && (
										<button type="button" className={styles.linkMuted} onClick={() => remove(t)}>
											Delete
										</button>
									)}
								</div>
							</>
						) : (
							<button type="button" className={styles.ghostSm} onClick={() => setStatus(t, 'open')}>
								Reopen
							</button>
						)}
					</div>
				</article>
			))}
		</section>
	);
}

const escapeRe = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

function highlightMentions(text: string) {
	const parts = text.split(/(@[\p{L}\p{N}_.-]+(?:\s[\p{Lu}][\p{L}]+)?)/u);
	return parts.map((s, i) => (s.startsWith('@') ? <span key={i} className="cv-mention">{s}</span> : <span key={i}>{s}</span>));
}

/** A comment box with an @-menu for the agent and colleagues. */
function Composer({
	agent,
	people,
	meId,
	onSend,
	onCancel,
	busy,
	placeholder,
	initial = '',
	initialMentions = [],
	autoFocus,
	compact,
}: {
	agent: AgentInfo;
	people: Person[];
	meId: string;
	onSend: (text: string, mentions: MentionRef[]) => void | Promise<void>;
	onCancel?: () => void;
	busy: boolean;
	placeholder: string;
	initial?: string;
	initialMentions?: MentionRef[];
	autoFocus?: boolean;
	compact?: boolean;
}) {
	const [text, setText] = useState(initial);
	const [mentions, setMentions] = useState<MentionRef[]>(initialMentions);
	const [menu, setMenu] = useState<{ query: string; at: number } | null>(null);
	const [active, setActive] = useState(0);
	const area = useRef<HTMLTextAreaElement>(null);
	const options: MentionOption[] = menu ? mentionOptions(menu.query, agent, people, meId) : [];

	const onChange = (value: string, caret: number) => {
		setText(value);
		const m = /(^|\s)@([\p{L}\p{N}_.-]*)$/u.exec(value.slice(0, caret));
		setMenu(m ? { query: m[2], at: caret - m[2].length - 1 } : null);
		setActive(0);
	};
	const pick = (o: MentionOption) => {
		if (!menu) return;
		const name = o.kind === 'date' ? o.label : `@${o.label}`;
		const caret = area.current?.selectionStart ?? text.length;
		const next = `${text.slice(0, menu.at)}${name} ${text.slice(caret)}`;
		setText(next);
		setMenu(null);
		if (o.kind !== 'date') setMentions((cur) => [...cur.filter((x) => x.id !== o.id), { kind: o.kind, id: o.kind === 'person' ? o.id.slice(7) : 'agent', name: o.label }]);
		requestAnimationFrame(() => area.current?.focus());
	};
	const submit = () => {
		const body = text.trim();
		if (!body || busy) return;
		const live = mentions.filter((m) => body.includes(`@${m.name}`));
		void Promise.resolve(onSend(body, live)).then(() => {
			setText('');
			setMentions([]);
		});
	};

	return (
		<div className={styles.composer}>
			<textarea
				ref={area}
				className={compact ? styles.composerAreaSm : styles.composerArea}
				value={text}
				placeholder={placeholder}
				autoFocus={autoFocus}
				rows={compact ? 1 : 2}
				onChange={(e) => onChange(e.target.value, e.target.selectionStart)}
				onKeyDown={(e) => {
					if (menu && options.length) {
						if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
							e.preventDefault();
							setActive((a) => (a + (e.key === 'ArrowDown' ? 1 : options.length - 1)) % options.length);
							return;
						}
						if (e.key === 'Enter' || e.key === 'Tab') {
							e.preventDefault();
							pick(options[active]);
							return;
						}
						if (e.key === 'Escape') {
							setMenu(null);
							return;
						}
					}
					if (e.key === 'Enter' && !e.shiftKey) {
						e.preventDefault();
						submit();
					}
					if (e.key === 'Escape' && onCancel) onCancel();
				}}
			/>
			{menu && options.length > 0 && (
				<div className={styles.composerMenu} role="listbox">
					{options.map((o, i) => (
						<button
							key={o.id}
							type="button"
							role="option"
							aria-selected={i === active}
							className={i === active ? styles.menuItemOn : styles.menuItem}
							onMouseDown={(e) => {
								e.preventDefault();
								pick(o);
							}}
						>
							{o.kind === 'agent' ? (
								<AgentAvatar look={agent.look} size={20} />
							) : o.kind === 'person' ? (
								<span className={styles.avatarSm} style={{ background: colourOf(o.id) }} aria-hidden>
									{initials(o.label)}
								</span>
							) : (
								<span className={styles.dateDot} aria-hidden>
									◷
								</span>
							)}
							<span data-no-translate={o.kind === 'person' ? '' : undefined}>{o.kind === 'date' ? o.sub : o.label}</span>
						</button>
					))}
				</div>
			)}
			<div className={styles.composerRow}>
				{onCancel && (
					<button type="button" className={styles.linkMuted} onClick={onCancel}>
						Cancel
					</button>
				)}
				<button type="button" className={styles.primarySm} disabled={!text.trim() || busy} onClick={submit}>
					{busy ? 'Sending…' : 'Send'}
				</button>
			</div>
		</div>
	);
}
