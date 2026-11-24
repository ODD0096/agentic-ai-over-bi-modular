'use client';

/* Tasks: work handed to the agent, in an overview like an issue tracker's — grouped by status, as a list
   or a board — with the agent's live runs, its deliverables and the review (approve or request changes). */

import Link from 'next/link';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AgentAvatar } from '@/components/personal/agents';
import { Assignee, RunBadge } from './bits';
import { ago, tasksApi } from './api';
import { PriorityIcon, StatusIcon, TOOL_KEYS, TOOL_SHORT } from './icons';
import { NewTaskDialog } from './NewTaskDialog';
import { TaskDetail } from './TaskDetail';
import { PRIORITY_LABEL, STATUSES, STATUS_LABEL, type NewTask, type Status, type Task, type TaskList } from './types';
import styles from './tasks.module.css';

type View = 'list' | 'board';
type Scope = 'mine' | 'agent' | 'all';

function readView(): View {
	try {
		return localStorage.getItem('ecl.tasks.view') === 'board' ? 'board' : 'list';
	} catch {
		return 'list';
	}
}

export function TasksView() {
	const router = useRouter();
	const pathname = usePathname();
	const search = useSearchParams();
	const [data, setData] = useState<TaskList | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [scope, setScope] = useState<Scope>('mine');
	const [priority, setPriority] = useState<number | 'all'>('all');
	const [view, setView] = useState<View>('list');
	const [creating, setCreating] = useState<Partial<NewTask> | null>(null);
	const selected = Number(search.get('task')) || null;

	const viewRead = useRef(false);
	const pickView = (v: View) => {
		setView(v);
		try {
			localStorage.setItem('ecl.tasks.view', v);
		} catch {
			/* a remembered view is a convenience only */
		}
	};

	const load = useCallback(() => {
		tasksApi
			.list(scope)
			.then((d) => {
				setData(d);
				setError(null);
				// the remembered list/board view, applied once the overview has something to show
				if (!viewRead.current) {
					viewRead.current = true;
					setView(readView());
				}
			})
			.catch((e: unknown) => setError(e instanceof Error ? e.message : 'The tasks could not be read'));
	}, [scope]);

	// live: every few seconds while the agent works, otherwise now and then
	const busy = !!data?.tasks.some((t) => t.run_state === 'queued' || t.run_state === 'running' || t.run_state === 'stopping');
	useEffect(() => {
		load();
		const t = setInterval(load, busy ? 3000 : 20000);
		return () => clearInterval(t);
	}, [load, busy]);

	// C opens a new task (not while typing)
	useEffect(() => {
		const onKey = (e: KeyboardEvent) => {
			const el = e.target as HTMLElement | null;
			if (e.metaKey || e.ctrlKey || e.altKey || creating) return;
			if (el && (el.closest('input, textarea, select, [contenteditable="true"]') || el.isContentEditable)) return;
			if (e.key === 'c' || e.key === 'C') {
				e.preventDefault();
				setCreating({});
			}
		};
		window.addEventListener('keydown', onKey);
		return () => window.removeEventListener('keydown', onKey);
	}, [creating]);

	const open = (id: number | null) => {
		const params = new URLSearchParams(search.toString());
		if (id) params.set('task', String(id));
		else params.delete('task');
		router.replace(params.toString() ? `${pathname}?${params}` : pathname, { scroll: false });
	};

	const tasks = useMemo(() => (data?.tasks ?? []).filter((t) => priority === 'all' || t.priority === priority), [data, priority]);
	const byStatus = useMemo(() => {
		const m = Object.fromEntries(STATUSES.map((s) => [s, [] as Task[]])) as Record<Status, Task[]>;
		for (const t of tasks) m[t.status]?.push(t);
		return m;
	}, [tasks]);

	return (
		<div className={styles.page}>
			<div className={styles.inner}>
				<header className={styles.top}>
					<div>
						<h1 className={styles.h1}>Tasks</h1>
						<p className={styles.sub}>
							Hand work to <b data-no-translate>{data?.agent.name ?? 'your agent'}</b>: it carries it out with the tools you allow and puts the result up for your review.
						</p>
					</div>
					<button type="button" className={styles.primary} onClick={() => setCreating({})}>
						New task <kbd className={styles.kbd}>C</kbd>
					</button>
				</header>

				{data && (
					<div className={styles.agentStrip}>
						<AgentAvatar look={data.agent.look} size={36} />
						<div className={styles.agentText}>
							<b data-no-translate>{data.agent.name}</b>
							<span className={styles.toolChips}>
								{TOOL_KEYS.map((k) => (
									<span key={k} className={data.tools[k] ? styles.toolOn : styles.toolOff} title={data.tool_labels[k]}>
										{TOOL_SHORT[k]}
									</span>
								))}
							</span>
						</div>
						<Link href="/personalize#tools" className={styles.link}>
							Change what it may use
						</Link>
					</div>
				)}

				<div className={styles.toolbar}>
					<div className={styles.seg} role="radiogroup" aria-label="Whose tasks">
						{(
							[
								['mine', 'My tasks'],
								['agent', 'Assigned to the agent'],
								...(data?.is_admin ? ([['all', 'Everyone']] as const) : []),
							] as [Scope, string][]
						).map(([id, label]) => (
							<button key={id} type="button" role="radio" aria-checked={scope === id} className={scope === id ? styles.segOn : styles.segBtn} onClick={() => setScope(id)}>
								{label}
							</button>
						))}
					</div>
					<select
						aria-label="Priority"
						className={styles.select}
						value={String(priority)}
						onChange={(e) => setPriority(e.target.value === 'all' ? 'all' : Number(e.target.value))}
					>
						<option value="all">All priorities</option>
						{[1, 2, 3, 4, 0].map((p) => (
							<option key={p} value={p}>
								{PRIORITY_LABEL[p]}
							</option>
						))}
					</select>
					<div className={styles.seg} role="radiogroup" aria-label="View">
						{(['list', 'board'] as View[]).map((v) => (
							<button key={v} type="button" role="radio" aria-checked={view === v} className={view === v ? styles.segOn : styles.segBtn} onClick={() => pickView(v)}>
								{v === 'list' ? 'List' : 'Board'}
							</button>
						))}
					</div>
				</div>

				{error && <p className={styles.error}>{error}</p>}
				{!data && !error && <p className={styles.muted}>Loading the tasks…</p>}

				{data && view === 'list' && (
					<div className={styles.list}>
						{STATUSES.filter((s) => byStatus[s].length || s !== 'canceled').map((s) => (
							<section key={s} className={styles.group} aria-label={STATUS_LABEL[s]}>
								<header className={styles.groupHead}>
									<StatusIcon status={s} />
									<b>{STATUS_LABEL[s]}</b>
									<span className={styles.count}>{byStatus[s].length}</span>
									<button type="button" className={styles.addIn} aria-label={`New task in ${STATUS_LABEL[s]}`} onClick={() => setCreating({ status: s, start: false })}>
										+
									</button>
								</header>
								{byStatus[s].map((t) => (
									<button key={t.id} type="button" className={selected === t.id ? styles.rowOn : styles.row} onClick={() => open(t.id)}>
										<PriorityIcon priority={t.priority} />
										<span className={styles.key} data-no-translate>{t.key}</span>
										<StatusIcon status={t.status} />
										<span className={styles.title} data-no-translate>
											{t.title}
										</span>
										<span className={styles.runCell}>
											<RunBadge task={t} />
										</span>
										<span className={styles.labels}>
											{t.labels.map((l) => (
												<span key={l} className={styles.label} data-no-translate>
													{l}
												</span>
											))}
										</span>
										<Assignee task={t} data={data} />
										<span className={styles.when}>{ago(t.updated_at)}</span>
									</button>
								))}
							</section>
						))}
						{!tasks.length && (
							<div className={styles.empty}>
								<p>No tasks yet. Give the agent something to do: a report, an analysis, a draft for a colleague.</p>
								<button type="button" className={styles.primary} onClick={() => setCreating({ start: true })}>
									New task
								</button>
							</div>
						)}
					</div>
				)}

				{data && view === 'board' && (
					<div className={styles.board}>
						{STATUSES.map((s) => (
							<section key={s} className={styles.column} aria-label={STATUS_LABEL[s]}>
								<header className={styles.groupHead}>
									<StatusIcon status={s} />
									<b>{STATUS_LABEL[s]}</b>
									<span className={styles.count}>{byStatus[s].length}</span>
									<button type="button" className={styles.addIn} aria-label={`New task in ${STATUS_LABEL[s]}`} onClick={() => setCreating({ status: s, start: false })}>
										+
									</button>
								</header>
								{byStatus[s].map((t) => (
									<button key={t.id} type="button" className={selected === t.id ? styles.cardOn : styles.card} onClick={() => open(t.id)}>
										<span className={styles.cardTop}>
											<span className={styles.key} data-no-translate>{t.key}</span>
											<Assignee task={t} data={data} size={20} />
										</span>
										<span className={styles.cardTitle} data-no-translate>
											{t.title}
										</span>
										<span className={styles.cardMeta}>
											<PriorityIcon priority={t.priority} />
											<RunBadge task={t} />
											{t.labels.slice(0, 2).map((l) => (
												<span key={l} className={styles.label} data-no-translate>
													{l}
												</span>
											))}
										</span>
									</button>
								))}
							</section>
						))}
					</div>
				)}
			</div>

			{selected && data && (
				<div className={styles.drawerWrap}>
					<button type="button" className={styles.scrim} aria-label="Close the task" onClick={() => open(null)} />
					<aside className={styles.drawer} aria-label="Task">
						<TaskDetail id={selected} people={data.people} onClose={() => open(null)} onChanged={load} />
					</aside>
				</div>
			)}

			{creating && data && (
				<NewTaskDialog
					initial={creating}
					people={data.people}
					agentName={data.agent.name}
					onClose={() => setCreating(null)}
					onCreated={(t) => {
						setCreating(null);
						load();
						open(t.id);
					}}
				/>
			)}
		</div>
	);
}
