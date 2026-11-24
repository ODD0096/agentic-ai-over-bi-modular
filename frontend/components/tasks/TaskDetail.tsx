'use client';

/* One task: its properties, the agent's run as it happens (every step with its tool, input and result),
   what it delivered (the report and its files, the dashboard PowerPoint, email drafts, a page) and the
   review — approve, or request changes and the agent runs again. */

import Link from 'next/link';
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { AgentAvatar } from '@/components/personal/agents';
import { uiLang } from '@/lib/i18n/lang';
import { ago, tasksApi } from './api';
import { PriorityIcon, StatusIcon, TOOL_KEYS, TOOL_NAME, TOOL_SHORT, ToolIcon } from './icons';
import { RunBadge, RunTime, initials } from './bits';
import { PRIORITY_LABEL, STATUSES, STATUS_LABEL, type Deliverable, type Draft, type Person, type Report, type TaskDetail as Detail, type TaskEvent } from './types';
import styles from './tasks.module.css';

export function TaskDetail({ id, people, onClose, onChanged, full }: { id: number; people: Person[]; onClose?: () => void; onChanged?: () => void; full?: boolean }) {
	const [d, setD] = useState<Detail | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);

	const load = useCallback(() => {
		tasksApi
			.get(id)
			.then((x) => {
				setD(x);
				setError(null);
			})
			.catch((e: unknown) => setError(e instanceof Error ? e.message : 'The task could not be read'));
	}, [id]);

	const live = d && ['queued', 'running', 'stopping'].includes(d.task.run_state);
	useEffect(() => {
		load();
		const t = setInterval(load, live ? 2000 : 15000);
		return () => clearInterval(t);
	}, [load, live]);

	const act = (p: Promise<unknown>) => {
		setBusy(true);
		setError(null);
		p.then(() => {
			load();
			onChanged?.();
		})
			.catch((e: unknown) => setError(e instanceof Error ? e.message : 'That did not work'))
			.finally(() => setBusy(false));
	};

	if (!d)
		return (
			<div className={styles.detail}>
				<div className={styles.detailBar}>{onClose && <CloseButton onClose={onClose} />}</div>
				<p className={styles.muted}>{error ?? 'Loading the task…'}</p>
			</div>
		);
	const t = d.task;
	const current = d.deliverables.filter((x) => x.current);
	const older = d.deliverables.filter((x) => !x.current);

	return (
		<div className={full ? styles.detailFull : styles.detail}>
			<div className={styles.detailBar}>
				<span className={styles.key} data-no-translate>{t.key}</span>
				<RunBadge task={t} />
				<span className={styles.spacer} />
				{!full && (
					<Link href={`/tasks/${t.id}`} className={styles.link}>
						Open full page
					</Link>
				)}
				{onClose && <CloseButton onClose={onClose} />}
			</div>

			<EditableTitle key={`t${t.id}`} value={t.title} onSave={(title) => act(tasksApi.patch(t.id, { title }))} />

			<div className={styles.actions}>
				{(t.run_state === 'idle' || t.run_state === 'failed') && t.status !== 'in_review' && t.status !== 'done' && (
					<button type="button" className={styles.primary} disabled={busy} onClick={() => act(tasksApi.run(t.id))}>
						{t.run_no ? 'Run again with the agent' : 'Hand to the agent'}
					</button>
				)}
				{(t.run_state === 'running' || t.run_state === 'queued') && (
					<button type="button" className={styles.ghost} disabled={busy} onClick={() => act(tasksApi.stop(t.id))}>
						Stop
					</button>
				)}
				{t.status === 'in_review' && (
					<button type="button" className={styles.primary} disabled={busy} onClick={() => act(tasksApi.approve(t.id))}>
						Approve
					</button>
				)}
				{t.status === 'done' && (
					<button type="button" className={styles.ghost} disabled={busy} onClick={() => act(tasksApi.run(t.id))}>
						Run again
					</button>
				)}
			</div>

			<RunTime task={t} expected={d.expected} />

			{error && <p className={styles.error}>{error}</p>}
			{t.run_error && (
				<p className={styles.error}>
					<b>The last run failed:</b> {t.run_error}
				</p>
			)}

			<div className={styles.detailGrid}>
				<div className={styles.detailMain}>
					<EditableDescription key={`d${t.id}`} value={t.description} onSave={(description) => act(tasksApi.patch(t.id, { description }))} />

					{t.status === 'in_review' && <Review busy={busy} onChanges={(c) => act(tasksApi.changes(t.id, c))} />}

					{(current.length > 0 || d.drafts.some((x) => x.current)) && (
						<section className={styles.block}>
							<h3 className={styles.h3}>Delivered</h3>
							{current.map((x) => (
								<DeliverableView key={x.id} item={x} taskId={t.id} />
							))}
							{d.drafts
								.filter((x) => x.current)
								.map((x) => (
									<DraftView key={x.id} draft={x} />
								))}
						</section>
					)}

					<section className={styles.block}>
						<h3 className={styles.h3}>Activity</h3>
						<Timeline events={d.events} agentName={d.agent.name} people={people} />
						<CommentBox onSend={(c) => act(tasksApi.comment(t.id, c))} busy={busy} />
					</section>

					{(older.length > 0 || d.drafts.some((x) => !x.current)) && (
						<details className={styles.older}>
							<summary>Earlier runs ({older.length + d.drafts.filter((x) => !x.current).length})</summary>
							{older.map((x) => (
								<DeliverableView key={x.id} item={x} taskId={t.id} />
							))}
							{d.drafts
								.filter((x) => !x.current)
								.map((x) => (
									<DraftView key={x.id} draft={x} />
								))}
						</details>
					)}
				</div>

				<aside className={styles.side} aria-label="Properties">
					<label className={styles.sideRow}>
						<span>Status</span>
						<span className={styles.prop}>
							<StatusIcon status={t.status} />
							<select value={t.status} onChange={(e) => act(tasksApi.patch(t.id, { status: e.target.value as typeof t.status }))}>
								{STATUSES.map((s) => (
									<option key={s} value={s}>
										{STATUS_LABEL[s]}
									</option>
								))}
							</select>
						</span>
					</label>
					<label className={styles.sideRow}>
						<span>Priority</span>
						<span className={styles.prop}>
							<PriorityIcon priority={t.priority} />
							<select value={t.priority} onChange={(e) => act(tasksApi.patch(t.id, { priority: Number(e.target.value) }))}>
								{[0, 1, 2, 3, 4].map((p) => (
									<option key={p} value={p}>
										{PRIORITY_LABEL[p]}
									</option>
								))}
							</select>
						</span>
					</label>
					<label className={styles.sideRow}>
						<span>Assignee</span>
						<span className={styles.prop}>
							{t.assignee === 'agent' ? (
								<AgentAvatar look={d.agent.look} size={20} />
							) : (
								<span className={styles.initials} style={{ width: 20, height: 20 }}>
									{initials(people.find((p) => p.id === t.assignee)?.name ?? '?')}
								</span>
							)}
							<select value={t.assignee} onChange={(e) => act(tasksApi.patch(t.id, { assignee: e.target.value }))}>
								<option value="agent">{d.agent.name} (agent)</option>
								{people.map((p) => (
									<option key={p.id} value={p.id}>
										{p.name || p.email}
									</option>
								))}
							</select>
						</span>
					</label>
					<div className={styles.sideRow}>
						<span>Labels</span>
						<LabelEditor key={`l${t.id}`} labels={t.labels} onSave={(labels) => act(tasksApi.patch(t.id, { labels }))} />
					</div>
					<div className={styles.sideRow}>
						<span>Created</span>
						<span>{ago(t.created_at)} ago</span>
					</div>
					<div className={styles.sideRow}>
						<span>Runs</span>
						<span>{t.run_no}</span>
					</div>
					<div className={styles.sideTools}>
						<span>The agent may use</span>
						<span className={styles.toolChips}>
							{TOOL_KEYS.map((k) => (
								<span key={k} className={(t.tools ?? d.tools)[k] ? styles.toolOn : styles.toolOff} title={d.tool_labels[k]}>
									{TOOL_SHORT[k]}
								</span>
							))}
						</span>
						<Link href="/personalize#tools" className={styles.link}>
							Change in Personalization
						</Link>
					</div>
				</aside>
			</div>
		</div>
	);
}

function CloseButton({ onClose }: { onClose: () => void }) {
	return (
		<button type="button" className={styles.iconBtn} aria-label="Close" onClick={onClose}>
			×
		</button>
	);
}

function EditableTitle({ value, onSave }: { value: string; onSave: (v: string) => void }) {
	const [v, setV] = useState(value);
	const ref = useRef<HTMLTextAreaElement>(null);
	// a long title wraps: the field grows with its text
	useLayoutEffect(() => {
		const el = ref.current;
		if (!el) return;
		el.style.height = 'auto';
		el.style.height = `${el.scrollHeight}px`;
	}, [v]);
	return (
		<textarea
			ref={ref}
			rows={1}
			className={styles.detailTitle}
			aria-label="Title"
			value={v}
			maxLength={200}
			data-no-translate
			onChange={(e) => setV(e.target.value.replace(/\n/g, ' '))}
			onBlur={() => v.trim() && v !== value && onSave(v.trim())}
			onKeyDown={(e) => {
				if (e.key === 'Enter') {
					e.preventDefault();
					(e.target as HTMLTextAreaElement).blur();
				}
			}}
		/>
	);
}

function EditableDescription({ value, onSave }: { value: string; onSave: (v: string) => void }) {
	const [v, setV] = useState(value);
	return (
		<textarea
			className={styles.detailDesc}
			aria-label="Description"
			placeholder="Add details: the scope, the period, who it is for, what to deliver…"
			rows={Math.min(10, Math.max(3, v.split('\n').length + 1))}
			value={v}
			data-no-translate
			onChange={(e) => setV(e.target.value)}
			onBlur={() => v !== value && onSave(v)}
		/>
	);
}

function LabelEditor({ labels, onSave }: { labels: string[]; onSave: (l: string[]) => void }) {
	const [draft, setDraft] = useState('');
	return (
		<span className={styles.labelEdit}>
			{labels.map((l) => (
				<button key={l} type="button" className={styles.labelX} onClick={() => onSave(labels.filter((x) => x !== l))} aria-label={`Remove label ${l}`}>
					<span data-no-translate>{l}</span> ×
				</button>
			))}
			<input
				aria-label="Add a label"
				placeholder="+ Label"
				value={draft}
				maxLength={40}
				onChange={(e) => setDraft(e.target.value)}
				onKeyDown={(e) => {
					if (e.key === 'Enter' && draft.trim()) {
						e.preventDefault();
						if (!labels.includes(draft.trim()) && labels.length < 8) onSave([...labels, draft.trim()]);
						setDraft('');
					}
				}}
			/>
		</span>
	);
}

function Review({ busy, onChanges }: { busy: boolean; onChanges: (c: string) => void }) {
	const [open, setOpen] = useState(false);
	const [text, setText] = useState('');
	return (
		<section className={styles.review}>
			<p>
				<b>Waiting for your review.</b> Approve it, or tell the agent what to change and it runs again.
			</p>
			{open ? (
				<>
					<textarea rows={3} value={text} placeholder="What should change? e.g. Add Saudi Arabia's top 5 accounts and keep the email shorter." onChange={(e) => setText(e.target.value)} />
					<div className={styles.actions}>
						<button
							type="button"
							className={styles.primary}
							disabled={busy || !text.trim()}
							onClick={() => {
								onChanges(text.trim());
								setOpen(false);
								setText('');
							}}
						>
							Send to the agent
						</button>
						<button type="button" className={styles.ghost} onClick={() => setOpen(false)}>
							Cancel
						</button>
					</div>
				</>
			) : (
				<button type="button" className={styles.ghost} onClick={() => setOpen(true)}>
					Request changes
				</button>
			)}
		</section>
	);
}

function Timeline({ events, agentName, people }: { events: TaskEvent[]; agentName: string; people: Person[] }) {
	const who = (actor: string) => (actor === 'agent' ? agentName : (people.find((p) => p.id === actor)?.name ?? 'Someone'));
	if (!events.length) return <p className={styles.muted}>Nothing yet.</p>;
	return (
		<ol className={styles.timeline}>
			{events.map((e) => {
				if (e.kind === 'step')
					return (
						<li key={e.id} className={e.ok ? styles.step : styles.stepBad}>
							<span className={styles.stepIcon}>
								<ToolIcon tool={e.tool} />
							</span>
							<details className={styles.stepBody}>
								<summary>
									<b>{TOOL_NAME[e.tool] ?? e.tool}</b>
									<span className={styles.stepThought}>{e.thought}</span>
									<span className={styles.when}>{e.ms ? `${(e.ms / 1000).toFixed(1)} s` : ago(e.created_at)}</span>
								</summary>
								<StepDetail e={e} />
							</details>
						</li>
					);
				return (
					<li key={e.id} className={e.kind === 'error' ? styles.noteBad : e.kind === 'comment' ? styles.comment : styles.note}>
						<span className={styles.noteWho} data-no-translate>
							{who(e.actor)}
						</span>
						<span>{e.thought}</span>
						{e.output && (
							<span className={styles.noteText} data-no-translate={e.kind === 'comment' ? '' : undefined}>
								{e.output}
							</span>
						)}
						<span className={styles.when}>{ago(e.created_at)}</span>
					</li>
				);
			})}
		</ol>
	);
}

function StepDetail({ e }: { e: TaskEvent }) {
	const input = e.input ?? {};
	const sql = typeof input.sql === 'string' ? input.sql : '';
	const rest = Object.entries(input).filter(([k, v]) => k !== 'sql' && v !== '' && v != null);
	return (
		<div className={styles.stepDetail}>
			{sql && <pre className={styles.code}>{sql}</pre>}
			{rest.length > 0 && (
				<dl className={styles.kv}>
					{rest.map(([k, v]) => (
						<div key={k}>
							<dt>{k}</dt>
							<dd data-no-translate>{Array.isArray(v) ? v.join(', ') : String(v)}</dd>
						</div>
					))}
				</dl>
			)}
			{e.output && <pre className={styles.output}>{e.output}</pre>}
		</div>
	);
}

function DeliverableView({ item, taskId }: { item: Deliverable; taskId: number }) {
	if (item.kind === 'report') {
		const lang = uiLang();
		const rep: Report | undefined = item.payload.synthesis[lang] ?? item.payload.synthesis[item.payload.lang] ?? Object.values(item.payload.synthesis)[0];
		return (
			<article className={styles.deliverable}>
				<header className={styles.delHead}>
					<ToolIcon tool="write_report" />
					<b>Report</b>
					{rep && (
						<span className={rep.grounding.grounded ? styles.okTag : styles.warnTag}>
							{rep.grounding.grounded ? 'Every figure checked against the query results' : `Check: ${rep.grounding.ungrounded_numbers.join(', ')}`}
						</span>
					)}
				</header>
				{rep && <ReportView rep={rep} answers={item.payload.answers} />}
				{item.payload.files ? (
					<div className={styles.downloads}>
						{(['docx', 'pptx', 'xlsx'] as const).map((f) => (
							<a key={f} className={styles.ghostSm} href={`/api/agent-tasks/export?task=${taskId}&format=${f}&lang=${lang}`} download>
								{f === 'docx' ? 'Word' : f === 'pptx' ? 'PowerPoint' : 'Excel'}
							</a>
						))}
					</div>
				) : (
					<p className={styles.muted}>Files were not allowed for this run (the agent may not generate reports).</p>
				)}
			</article>
		);
	}
	if (item.kind === 'answer')
		return (
			<article className={styles.deliverable}>
				<header className={styles.delHead}>
					<ToolIcon tool="finish" />
					<b>Answer</b>
				</header>
				<p data-no-translate>{item.payload.text}</p>
			</article>
		);
	if (item.kind === 'dashboard_report')
		return (
			<article className={styles.deliverable}>
				<header className={styles.delHead}>
					<ToolIcon tool="dashboard_report" />
					<b data-no-translate>{item.title}</b>
				</header>
				{item.payload.headline && <p data-no-translate>{item.payload.headline}</p>}
				<div className={styles.downloads}>
					<a className={styles.ghostSm} href={`/api/agent-tasks/export?format=dashboard&deliverable=${item.id}`} download>
						PowerPoint
					</a>
				</div>
			</article>
		);
	return (
		<article className={styles.deliverable}>
			<header className={styles.delHead}>
				<ToolIcon tool="write_page" />
				<b>Page</b>
				<span data-no-translate>{item.title}</span>
			</header>
			<div className={styles.downloads}>
				<Link className={styles.ghostSm} href={`/pages/${item.payload.page_id}`}>
					Open the page
				</Link>
			</div>
		</article>
	);
}

function ReportView({ rep, answers }: { rep: Report; answers: { question: string; rows: Record<string, unknown>[]; columns: string[] }[] }) {
	const usedBy = useMemo(() => answers.map((a) => a.question), [answers]);
	return (
		<div className={styles.report} data-no-translate>
			<h4>{rep.title}</h4>
			<p className={styles.headline}>{rep.headline}</p>
			<ul>
				{rep.bullets.map((b, i) => (
					<li key={i}>{b}</li>
				))}
			</ul>
			{rep.sections.map((s, i) => (
				<section key={i}>
					<h5>{s.heading}</h5>
					{s.paragraphs.map((p, j) => (
						<p key={j}>{p}</p>
					))}
					{s.takeaway && (
						<p className={styles.takeaway}>
							<b>Takeaway:</b> {s.takeaway}
						</p>
					)}
					{s.answers.length > 0 && <p className={styles.basedOn}>Based on: {s.answers.map((n) => usedBy[n - 1]).filter(Boolean).join(' · ')}</p>}
				</section>
			))}
			{rep.recommendations.length > 0 && (
				<>
					<h5>Recommendations</h5>
					<ol>
						{rep.recommendations.map((r, i) => (
							<li key={i}>
								<b>{r.action}</b> <span className={styles.owner}>{r.owner}</span> — {r.why}
							</li>
						))}
					</ol>
				</>
			)}
			{rep.open_questions.length > 0 && (
				<>
					<h5>Open questions</h5>
					<ul>
						{rep.open_questions.map((q, i) => (
							<li key={i}>{q}</li>
						))}
					</ul>
				</>
			)}
		</div>
	);
}

function DraftView({ draft }: { draft: Draft }) {
	const [copied, setCopied] = useState(false);
	const mailto = `mailto:${encodeURIComponent(draft.to_addrs.includes('@') ? draft.to_addrs : '')}?subject=${encodeURIComponent(draft.subject)}${
		draft.cc ? `&cc=${encodeURIComponent(draft.cc)}` : ''
	}&body=${encodeURIComponent(draft.body)}`;
	return (
		<article className={styles.deliverable}>
			<header className={styles.delHead}>
				<ToolIcon tool="draft_email" />
				<b>Email draft</b>
				<span className={styles.muted}>Not sent: the agent never sends anything.</span>
			</header>
			<dl className={styles.kv} data-no-translate>
				<div>
					<dt>To</dt>
					<dd>{draft.to_addrs || '—'}</dd>
				</div>
				{draft.cc && (
					<div>
						<dt>Cc</dt>
						<dd>{draft.cc}</dd>
					</div>
				)}
				<div>
					<dt>Subject</dt>
					<dd>{draft.subject}</dd>
				</div>
			</dl>
			<pre className={styles.mailBody} data-no-translate>
				{draft.body}
			</pre>
			<div className={styles.downloads}>
				<button
					type="button"
					className={styles.ghostSm}
					onClick={() =>
						navigator.clipboard
							.writeText(`To: ${draft.to_addrs}\n${draft.cc ? `Cc: ${draft.cc}\n` : ''}Subject: ${draft.subject}\n\n${draft.body}`)
							.then(() => {
								setCopied(true);
								setTimeout(() => setCopied(false), 1600);
							})
							.catch(() => undefined)
					}
				>
					{copied ? 'Copied' : 'Copy'}
				</button>
				<a className={styles.ghostSm} href={mailto}>
					Open in mail app
				</a>
			</div>
		</article>
	);
}

function CommentBox({ onSend, busy }: { onSend: (c: string) => void; busy: boolean }) {
	const [text, setText] = useState('');
	return (
		<form
			className={styles.commentBox}
			onSubmit={(e) => {
				e.preventDefault();
				if (!text.trim()) return;
				onSend(text.trim());
				setText('');
			}}
		>
			<input aria-label="Comment" placeholder="Leave a comment…" value={text} maxLength={4000} onChange={(e) => setText(e.target.value)} />
			<button type="submit" className={styles.ghostSm} disabled={busy || !text.trim()}>
				Comment
			</button>
		</form>
	);
}
