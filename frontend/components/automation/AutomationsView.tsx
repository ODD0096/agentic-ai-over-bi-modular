'use client';

/* The Automation Center: reports on a schedule (AUT-01), alerts on thresholds (AUT-02), approved before
   they are delivered (AUT-03), every task in one overview (AUT-04) and an audit log (AUT-05). */

import { ReportsView } from '@/components/packs/ReportsView';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { ScheduleForm } from './ScheduleForm';
import { TriggerForm } from './TriggerForm';
import { STATUS_LABEL, api, fmtDay, fmtWhen, nameOf, recurrenceText } from './shared';
import type {
	Alert,
	AuditRow,
	Catalog,
	Overview,
	Schedule,
	SystemJob,
	Task,
	Trigger,
} from './types';
import { PageHeader } from '@/components/work/ui';
import styles from './automation.module.css';

type Tab = 'tasks' | 'schedules' | 'triggers' | 'approvals' | 'reports' | 'audit';
type Bucket = 'upcoming' | 'running' | 'awaiting' | 'completed' | 'failed';

const BUCKET_OF: Record<Task['status'], Bucket> = {
	queued: 'upcoming',
	running: 'running',
	awaiting_approval: 'awaiting',
	approved: 'completed',
	delivered: 'completed',
	rejected: 'completed',
	changes_requested: 'completed',
	failed: 'failed',
};
const BUCKETS: [Bucket, string][] = [
	['upcoming', 'Upcoming'],
	['running', 'Running'],
	['awaiting', 'Awaiting approval'],
	['completed', 'Completed'],
	['failed', 'Failed'],
];

export function AutomationsView() {
	const [data, setData] = useState<Overview | null>(null);
	const [catalog, setCatalog] = useState<Catalog | null>(null);
	const [catalogError, setCatalogError] = useState<string | null>(null);
	const [loadError, setLoadError] = useState<string | null>(null);
	// a deep link opens a tab (/automations?tab=reports, where the old /reports page now leads)
	const [tab, setTab] = useState<Tab>(() =>
		typeof window !== 'undefined' &&
		new URLSearchParams(window.location.search).get('tab') === 'reports'
			? 'reports'
			: 'tasks',
	);
	const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

	const load = useCallback(() => {
		api<Overview>('overview')
			.then((d) => {
				setData(d);
				setLoadError(null);
			})
			.catch((e: unknown) =>
				setLoadError(e instanceof Error ? e.message : 'The automations could not be read'),
			);
	}, []);

	useEffect(() => {
		load();
		// the organisation's dashboards, periods, filters and headline figures, for the forms
		api<Catalog>('catalog')
			.then(setCatalog)
			.catch((e: unknown) =>
				setCatalogError(
					e instanceof Error ? e.message : 'Your dashboards could not be read',
				),
			);
	}, [load]);

	// while something runs, look again every few seconds
	const busy = !!data?.tasks.some((t) => t.status === 'queued' || t.status === 'running');
	useEffect(() => {
		if (!busy) return;
		const id = setInterval(load, 5000);
		return () => clearInterval(id);
	}, [busy, load]);

	const done = (text: string) => {
		setMsg({ ok: true, text });
		load();
	};
	const fail = (e: unknown) =>
		setMsg({ ok: false, text: e instanceof Error ? e.message : 'That did not work' });

	const approvals = useMemo(() => data?.tasks.filter((t) => t.can_decide) ?? [], [data]);
	const counts = useMemo(() => {
		const c: Record<Bucket, number> = {
			upcoming: 0,
			running: 0,
			awaiting: 0,
			completed: 0,
			failed: 0,
		};
		data?.tasks.forEach((t) => (c[BUCKET_OF[t.status]] += 1));
		c.upcoming += data?.schedules.filter((s) => s.enabled && s.next_run_at).length ?? 0;
		return c;
	}, [data]);

	return (
		<div className={styles.page}>
			<div className={styles.inner}>
				<PageHeader
					title="Automations"
					sub="Reports on a schedule, alerts on thresholds, approved before they are delivered."
				/>
				{msg && (
					<p className={msg.ok ? styles.okMsg : styles.error} role="status">
						{msg.text}
					</p>
				)}
				{loadError && <p className={styles.error}>{loadError}</p>}
				{!data && !loadError && <p className={styles.muted}>Loading the automations…</p>}

				{data && (
					<>
						<p className={styles.note}>
							Email delivery is off for this organisation; reports are delivered in
							the app, under “Delivered to you”.
						</p>
						<Deliveries data={data} onOpened={load} />
						<SystemJobs jobs={data.system_jobs ?? []} />
						<nav className={styles.tabs} role="tablist" aria-label="Automation views">
							{(
								[
									['tasks', 'Tasks'],
									['schedules', `Schedules (${data.schedules.length})`],
									['triggers', `Triggers (${data.triggers.length})`],
									['approvals', `Approvals (${approvals.length})`],
									['reports', 'Reports'],
									['audit', 'Audit log'],
								] as [Tab, string][]
							).map(([id, label]) => (
								<button
									key={id}
									type="button"
									role="tab"
									aria-selected={tab === id}
									className={tab === id ? styles.tabOn : styles.tab}
									onClick={() => setTab(id)}
								>
									{label}
								</button>
							))}
						</nav>
						{tab === 'tasks' && (
							<Tasks data={data} counts={counts} onDone={done} onError={fail} />
						)}
						{tab === 'schedules' && (
							<Schedules
								data={data}
								catalog={catalog}
								catalogError={catalogError}
								onDone={done}
								onError={fail}
							/>
						)}
						{tab === 'triggers' && (
							<Triggers
								data={data}
								catalog={catalog}
								catalogError={catalogError}
								onDone={done}
								onError={fail}
							/>
						)}
						{tab === 'approvals' && (
							<Approvals tasks={approvals} onDone={done} onError={fail} />
						)}
						{tab === 'reports' && <ReportsView embedded />}
						{tab === 'audit' && <Audit data={data} />}
					</>
				)}
			</div>
		</div>
	);
}

const EMPTY_BUCKET: Record<Bucket, string> = {
	upcoming: 'No report or alert you made is due to run.',
	running: 'Nothing you made is running right now.',
	awaiting: 'No report waits for an approval.',
	completed: 'No report or alert you made has run yet.',
	failed: 'No run failed.',
};

/* Starting points, not running jobs: each opens the Schedules or Triggers form, where a person sets the scope. */
const TEMPLATES: { title: string; what: string; tab: 'schedules' | 'triggers' }[] = [
	{
		title: 'Month-end variance pack',
		what: 'A report of the performance dashboards on the third working day of each month, approved before it is sent.',
		tab: 'schedules',
	},
	{
		title: 'Budget threshold alert',
		what: 'An alert when a headline figure such as opex or capex moves past a limit you set.',
		tab: 'triggers',
	},
];

function SystemJobs({ jobs }: { jobs: SystemJob[] }) {
	return (
		<section className={styles.card} aria-label="Running on a schedule">
			<h2 className={styles.h2}>Running on a schedule</h2>
			{jobs.length ? (
				<ul className={styles.list}>
					{jobs.map((j) => (
						<li key={j.id}>
							<span
								className={`${styles.dot} ${j.last_status === 'failed' ? styles.d_failed : styles.d_upcoming}`}
								aria-hidden
							/>
							<div className={styles.rowMain}>
								<b>{j.name}</b>
								<small>
									{j.what} · {j.cadence}
									{' · last run '}
									{j.last_run_at ? fmtWhen(j.last_run_at) : 'not yet'}
									{j.last_status === 'failed' && ' (failed)'}
									{j.next_run_at &&
										` · next ${fmtWhen(j.next_run_at)} (your time)`}
								</small>
							</div>
						</li>
					))}
				</ul>
			) : (
				<p className={styles.muted}>The platform runs no scheduled job for you yet.</p>
			)}
			<h3 className={styles.h2}>Templates to start from</h3>
			<ul className={styles.list}>
				{TEMPLATES.map((x) => (
					<li key={x.title}>
						<div className={styles.rowMain}>
							<b>{x.title} · template</b>
							<small>
								{x.what} Not running until you set it up under{' '}
								{x.tab === 'schedules' ? 'Schedules' : 'Triggers'}.
							</small>
						</div>
					</li>
				))}
			</ul>
		</section>
	);
}

/** The alert's sentence, written by the server from the dashboard row it watched. */
function alertText(a: Alert): string {
	return a.text ?? `The watched figure crossed its threshold, as of ${fmtDay(a.as_of)}.`;
}

function Deliveries({ data, onOpened }: { data: Overview; onOpened: () => void }) {
	if (!data.deliveries.length) return null;
	return (
		<section className={styles.card} aria-label="Delivered to you">
			<h2 className={styles.h2}>Delivered to you</h2>
			<ul className={styles.list}>
				{data.deliveries.slice(0, 8).map((d) => (
					<li key={d.task_id} className={!d.read_at ? styles.unread : undefined}>
						<div className={styles.rowMain}>
							<b>{d.title}</b>
							<small>
								{d.kind === 'alert' && d.alert
									? alertText(d.alert)
									: `Report v${d.version_no} · ${d.scope_text} · as of ${fmtDay(d.as_of)}`}
								{' · '}
								{fmtWhen(d.delivered_at)}
							</small>
						</div>
						<div className={styles.rowActions}>
							{d.version_id && (
								<a
									className={styles.primarySm}
									href={`/api/automations/report/${d.version_id}`}
									onClick={() =>
										api(`deliveries/${d.task_id}/read`, 'POST')
											.then(onOpened)
											.catch(() => undefined)
									}
								>
									PowerPoint
								</a>
							)}
							{!d.read_at && !d.version_id && (
								<button
									type="button"
									className={styles.ghostSm}
									onClick={() =>
										api(`deliveries/${d.task_id}/read`, 'POST')
											.then(onOpened)
											.catch(() => undefined)
									}
								>
									Mark as read
								</button>
							)}
						</div>
					</li>
				))}
			</ul>
		</section>
	);
}

function Tasks({
	data,
	counts,
	onDone,
	onError,
}: {
	data: Overview;
	counts: Record<Bucket, number>;
	onDone: (t: string) => void;
	onError: (e: unknown) => void;
}) {
	const [bucket, setBucket] = useState<Bucket>(counts.awaiting ? 'awaiting' : 'upcoming');
	const rows = data.tasks.filter((t) => BUCKET_OF[t.status] === bucket);
	const upcoming =
		bucket === 'upcoming'
			? data.schedules
					.filter((s) => s.enabled && s.next_run_at)
					.sort((a, b) => (a.next_run_at! < b.next_run_at! ? -1 : 1))
			: [];
	return (
		<section className={styles.card}>
			<div className={styles.seg} role="tablist" aria-label="Task states">
				{BUCKETS.map(([id, label]) => (
					<button
						key={id}
						type="button"
						role="tab"
						aria-selected={bucket === id}
						className={bucket === id ? styles.segOn : styles.segBtn}
						onClick={() => setBucket(id)}
					>
						{label} <em>{counts[id]}</em>
					</button>
				))}
			</div>
			{!rows.length && !upcoming.length && (
				<p className={styles.muted}>
					{EMPTY_BUCKET[bucket]}
					{(data.system_jobs?.length ?? 0) > 0 &&
						' The jobs the platform runs on its own are listed under “Running on a schedule” above.'}
				</p>
			)}
			<ul className={styles.list}>
				{upcoming.map((s) => (
					<li key={`s${s.id}`}>
						<span className={`${styles.dot} ${styles.d_upcoming}`} aria-hidden />
						<div className={styles.rowMain}>
							<b>{s.name}</b>
							<small>
								Next run {fmtWhen(s.next_run_at)} (your time) · {recurrenceText(s)}{' '}
								· {s.scope_text}
								{s.pending_instruction && ' · with the requested changes'}
							</small>
						</div>
					</li>
				))}
				{rows.map((t) => (
					<TaskRow key={t.id} task={t} data={data} onDone={onDone} onError={onError} />
				))}
			</ul>
		</section>
	);
}

function TaskRow({
	task: t,
	data,
	onDone,
	onError,
}: {
	task: Task;
	data: Overview;
	onDone: (t: string) => void;
	onError: (e: unknown) => void;
}) {
	const regen = () =>
		api(`tasks/${t.id}/regenerate`, 'POST')
			.then(() => onDone('A new version is being written.'))
			.catch(onError);
	return (
		<li>
			<span className={`${styles.dot} ${styles[`d_${t.status}`] ?? ''}`} aria-hidden />
			<div className={styles.rowMain}>
				<b>
					{t.title}
					{t.version && <span className={styles.ver}> v{t.version.no}</span>}
				</b>
				<small>
					<span className={styles.status}>{STATUS_LABEL[t.status]}</span>
					{t.kind === 'alert' && t.alert
						? ` · ${alertText(t.alert)}`
						: ` · ${t.scope_text}`}
					{t.version && ` · as of ${fmtDay(t.version.as_of)}`}
					{' · '}
					{fmtWhen(t.finished_at ?? t.started_at ?? t.created_at)}
				</small>
				{t.decided_by && (
					<small>
						{STATUS_LABEL[t.status]} by{' '}
						<span data-no-translate>{nameOf(data.people, t.decided_by)}</span> on{' '}
						{fmtWhen(t.decided_at)}
						{t.decision_note ? `: “${t.decision_note}”` : ''}
					</small>
				)}
				{t.instruction && (
					<small>Written with the requested changes: “{t.instruction}”</small>
				)}
				{t.error && <small className={styles.errText}>{t.error}</small>}
			</div>
			<div className={styles.rowActions}>
				{t.version_id && (
					<a className={styles.ghostSm} href={`/api/automations/report/${t.version_id}`}>
						PowerPoint
					</a>
				)}
				{t.kind === 'report' &&
					['changes_requested', 'failed', 'rejected'].includes(t.status) && (
						<button type="button" className={styles.ghostSm} onClick={regen}>
							{t.status === 'changes_requested'
								? 'Write with the changes'
								: 'Run again'}
						</button>
					)}
			</div>
		</li>
	);
}

type FormProps = {
	data: Overview;
	catalog: Catalog | null;
	catalogError: string | null;
	onDone: (t: string) => void;
	onError: (e: unknown) => void;
};

function Schedules({ data, catalog, catalogError, onDone, onError }: FormProps) {
	const [editing, setEditing] = useState<Schedule | 'new' | null>(null);
	const mayEdit = (s: Schedule) => data.me.is_admin || s.owner_id === data.me.id;
	return (
		<section className={styles.card}>
			<div className={styles.cardHead}>
				<h2 className={styles.h2}>Schedules</h2>
				{editing === null && (
					<button
						type="button"
						className={styles.primary}
						disabled={!catalog}
						onClick={() => setEditing('new')}
					>
						New schedule
					</button>
				)}
			</div>
			{catalogError && <p className={styles.error}>{catalogError}</p>}
			{editing !== null && catalog && (
				<ScheduleForm
					data={data}
					catalog={catalog}
					editing={editing === 'new' ? null : editing}
					onDone={(m) => {
						setEditing(null);
						onDone(m);
					}}
					onCancel={() => setEditing(null)}
				/>
			)}
			{!data.schedules.length && editing === null && (
				<p className={styles.muted}>
					No schedules yet. A schedule prepares a PowerPoint report of your dashboards at
					a set time.
				</p>
			)}
			<ul className={styles.list}>
				{data.schedules.map((s) => (
					<li key={s.id} className={!s.enabled ? styles.off : undefined}>
						<div className={styles.rowMain}>
							<b>{s.name}</b>
							<small>
								{recurrenceText(s)} · {s.scope_text}
							</small>
							<small>
								{s.enabled
									? `Next run ${fmtWhen(s.next_run_at)} (your time)`
									: 'Paused'}{' '}
								·{' '}
								{s.requires_approval
									? `approved by ${s.approvers.map((a) => nameOf(data.people, a)).join(', ')}`
									: 'no approval'}{' '}
								· {s.recipients.length} recipients
								{s.pending_instruction &&
									' · the next run includes requested changes'}
							</small>
						</div>
						{mayEdit(s) && (
							<div className={styles.rowActions}>
								<button
									type="button"
									className={styles.primarySm}
									onClick={() =>
										api(`schedules/${s.id}/run`, 'POST')
											.then(() => onDone(`“${s.name}” is running now.`))
											.catch(onError)
									}
								>
									Run now
								</button>
								<label className={styles.switch}>
									<input
										type="checkbox"
										checked={s.enabled}
										onChange={(e) =>
											api(`schedules/${s.id}`, 'PATCH', {
												enabled: e.target.checked,
											})
												.then(() =>
													onDone(
														e.target.checked
															? 'Schedule active.'
															: 'Schedule paused.',
													),
												)
												.catch(onError)
										}
									/>
									<span>{s.enabled ? 'On' : 'Off'}</span>
								</label>
								<button
									type="button"
									className={styles.ghostSm}
									onClick={() => setEditing(s)}
								>
									Edit
								</button>
								<button
									type="button"
									className={styles.dangerSm}
									onClick={() =>
										window.confirm(
											`Delete the schedule “${s.name}”? Its past tasks and versions stay.`,
										) &&
										api(`schedules/${s.id}`, 'DELETE')
											.then(() => onDone('Schedule deleted.'))
											.catch(onError)
									}
								>
									Delete
								</button>
							</div>
						)}
					</li>
				))}
			</ul>
		</section>
	);
}

function Triggers({ data, catalog, catalogError, onDone, onError }: FormProps) {
	const [editing, setEditing] = useState<Trigger | 'new' | null>(null);
	const mayEdit = (t: Trigger) => data.me.is_admin || t.owner_id === data.me.id;
	return (
		<section className={styles.card}>
			<div className={styles.cardHead}>
				<h2 className={styles.h2}>Triggers</h2>
				{editing === null && (
					<button
						type="button"
						className={styles.primary}
						disabled={!catalog}
						onClick={() => setEditing('new')}
					>
						New trigger
					</button>
				)}
			</div>
			{catalogError && <p className={styles.error}>{catalogError}</p>}
			{editing !== null && catalog && (
				<TriggerForm
					data={data}
					catalog={catalog}
					editing={editing === 'new' ? null : editing}
					onDone={(m) => {
						setEditing(null);
						onDone(m);
					}}
					onCancel={() => setEditing(null)}
				/>
			)}
			{!data.triggers.length && editing === null && (
				<p className={styles.muted}>
					No triggers yet. A trigger alerts you when a headline figure of your dashboards
					crosses a threshold or moves more than you allow.
				</p>
			)}
			<ul className={styles.list}>
				{data.triggers.map((t) => {
					// a trigger that fired and has not re-armed is still past its threshold
					const above = t.last_checked_at != null && !t.armed;
					return (
						<li key={t.id} className={!t.enabled ? styles.off : undefined}>
							<span
								className={`${styles.dot} ${above ? styles.d_failed : styles.d_delivered}`}
								aria-hidden
							/>
							<div className={styles.rowMain}>
								<b>{t.name}</b>
								<small>
									{t.rule_text} · checked{' '}
									{t.frequency === 'hourly'
										? 'every hour'
										: t.frequency === 'daily'
											? 'every day'
											: 'every week'}{' '}
									· {t.action === 'alert' ? 'alert' : 'alert and report'}
								</small>
								<small>
									{t.last_text ? (
										<>
											Last reading{' '}
											<b className={above ? styles.bad : styles.good}>
												{t.last_text}
											</b>{' '}
											as of {fmtDay(t.last_asof)}, checked{' '}
											{fmtWhen(t.last_checked_at)}
										</>
									) : (
										'Not checked yet'
									)}
									{' · '}
									{t.armed
										? 'armed'
										: 'fired; re-arms when the condition no longer holds'}
									{t.enabled && t.next_check_at
										? ` · next check ${fmtWhen(t.next_check_at)}`
										: ''}
								</small>
							</div>
							{mayEdit(t) && (
								<div className={styles.rowActions}>
									<button
										type="button"
										className={styles.primarySm}
										onClick={() =>
											api<{ above: boolean; fired: unknown }>(
												`triggers/${t.id}/check`,
												'POST',
											)
												.then((r) =>
													onDone(
														r.fired
															? `“${t.name}” fired.`
															: r.above
																? 'The condition still holds; it fired before.'
																: 'The condition is not met.',
													),
												)
												.catch(onError)
										}
									>
										Check now
									</button>
									<label className={styles.switch}>
										<input
											type="checkbox"
											checked={t.enabled}
											onChange={(e) =>
												api(`triggers/${t.id}`, 'PATCH', {
													enabled: e.target.checked,
												})
													.then(() =>
														onDone(
															e.target.checked
																? 'Trigger active.'
																: 'Trigger paused.',
														),
													)
													.catch(onError)
											}
										/>
										<span>{t.enabled ? 'On' : 'Off'}</span>
									</label>
									<button
										type="button"
										className={styles.ghostSm}
										onClick={() => setEditing(t)}
									>
										Edit
									</button>
									<button
										type="button"
										className={styles.dangerSm}
										onClick={() =>
											window.confirm(
												`Delete the trigger “${t.name}”? Its past alerts stay.`,
											) &&
											api(`triggers/${t.id}`, 'DELETE')
												.then(() => onDone('Trigger deleted.'))
												.catch(onError)
										}
									>
										Delete
									</button>
								</div>
							)}
						</li>
					);
				})}
			</ul>
		</section>
	);
}

function Approvals({
	tasks,
	onDone,
	onError,
}: {
	tasks: Task[];
	onDone: (t: string) => void;
	onError: (e: unknown) => void;
}) {
	return (
		<section className={styles.card}>
			<h2 className={styles.h2}>Waiting for your decision</h2>
			{!tasks.length && <p className={styles.muted}>Nothing waits for your approval.</p>}
			<ul className={styles.list}>
				{tasks.map((t) => (
					<Decision key={t.id} task={t} onDone={onDone} onError={onError} />
				))}
			</ul>
		</section>
	);
}

function Decision({
	task: t,
	onDone,
	onError,
}: {
	task: Task;
	onDone: (t: string) => void;
	onError: (e: unknown) => void;
}) {
	const [note, setNote] = useState('');
	const [busy, setBusy] = useState(false);
	const decide = (decision: 'approve' | 'reject' | 'changes') => {
		setBusy(true);
		api(`tasks/${t.id}/decision`, 'POST', { decision, note })
			.then(() =>
				onDone(
					decision === 'approve'
						? 'Approved and delivered.'
						: decision === 'reject'
							? 'Rejected.'
							: 'Changes requested; the next version will include them.',
				),
			)
			.catch(onError)
			.finally(() => setBusy(false));
	};
	return (
		<li className={styles.decision}>
			<div className={styles.rowMain}>
				<b>
					{t.title}
					{t.version && <span className={styles.ver}> v{t.version.no}</span>}
				</b>
				<small>
					{t.scope_text}
					{t.version && ` · as of ${fmtDay(t.version.as_of)}`}
					{t.version?.slides ? ` · ${t.version.slides} slides` : ''} · written{' '}
					{fmtWhen(t.finished_at)} · for {t.recipients.length} recipients
				</small>
				<textarea
					rows={2}
					maxLength={2000}
					value={note}
					aria-label="Reason or requested changes"
					placeholder="Reason (needed to reject) or the changes you want (needed to request changes)"
					onChange={(e) => setNote(e.target.value)}
				/>
			</div>
			<div className={styles.rowActions}>
				{t.version_id && (
					<a className={styles.ghostSm} href={`/api/automations/report/${t.version_id}`}>
						Review PowerPoint
					</a>
				)}
				<button
					type="button"
					className={styles.primarySm}
					disabled={busy}
					onClick={() => decide('approve')}
				>
					Approve
				</button>
				<button
					type="button"
					className={styles.ghostSm}
					disabled={busy || note.trim().length < 3}
					onClick={() => decide('changes')}
				>
					Request changes
				</button>
				<button
					type="button"
					className={styles.dangerSm}
					disabled={busy || note.trim().length < 3}
					onClick={() => decide('reject')}
				>
					Reject
				</button>
			</div>
		</li>
	);
}

function Audit({ data }: { data: Overview }) {
	const [rows, setRows] = useState<AuditRow[] | null>(null);
	const [error, setError] = useState<string | null>(null);
	useEffect(() => {
		api<AuditRow[]>('audit?limit=300')
			.then(setRows)
			.catch((e: unknown) =>
				setError(e instanceof Error ? e.message : 'The audit log could not be read'),
			);
	}, []);
	return (
		<section className={styles.card}>
			<h2 className={styles.h2}>Audit log</h2>
			<p className={styles.muted}>
				{data.me.is_admin
					? 'Every action by everyone. Entries cannot be changed or deleted.'
					: 'Your actions and those on your schedules, triggers and tasks. Entries cannot be changed or deleted.'}
			</p>
			{error && <p className={styles.error}>{error}</p>}
			{!rows && !error && <p className={styles.muted}>Loading…</p>}
			{rows && !rows.length && <p className={styles.muted}>No entries yet.</p>}
			{rows && rows.length > 0 && (
				<div className={styles.tableWrap}>
					<table>
						<thead>
							<tr>
								<th>Time</th>
								<th>User</th>
								<th>Action</th>
								<th>Task</th>
								<th>Version</th>
								<th>Detail</th>
							</tr>
						</thead>
						<tbody>
							{rows.map((r) => (
								<tr key={r.id}>
									<td>{fmtWhen(r.at)}</td>
									<td
										data-no-translate={
											r.user_id !== 'automation' ? '' : undefined
										}
									>
										{nameOf(data.people, r.user_id)}
									</td>
									<td>{r.action}</td>
									<td>{r.task_id ? `#${r.task_id}` : '—'}</td>
									<td>{r.version_id ? `#${r.version_id}` : '—'}</td>
									<td className={styles.detail}>{r.detail || '—'}</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
			)}
		</section>
	);
}
