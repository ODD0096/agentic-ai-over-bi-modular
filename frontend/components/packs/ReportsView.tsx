'use client';

/* Reports: your weekly report schedules and every deck made for you, newest first. A deck is drawn on the server from
   the dashboards' own queries (native PowerPoint charts and tables), so "Make it now" takes a second or two. */

import { useCallback, useEffect, useState } from 'react';
import { PageHeader } from '@/components/work/ui';
import shared from './packs.module.css';
import { ScheduleDialog } from './ExportMenu';
import styles from './reports.module.css';

type Schedule = {
	id: number;
	title: string;
	dashboards: string[];
	period: string;
	weekday: number;
	hour: number;
	tz: string;
	style: string | null;
	enabled: boolean;
	next_run_at: string;
	last_run_at: string | null;
};
type FileRow = {
	id: number;
	title: string;
	dashboards: string[];
	period: string;
	slides: number;
	size: number;
	ms: number;
	trigger: string;
	created_at: string;
};
type Data = { schedules: Schedule[]; files: FileRow[]; dashboards: Record<string, string> };
type Designed = {
	id: number;
	title: string;
	status: 'queued' | 'running' | 'done' | 'needs_review' | 'failed' | 'cancelled';
	source_slides: number;
	report_file_id: number | null;
	checks: { not_in_data?: string[]; chart_values_not_in_data?: number[] };
	progress: string | null;
	error: string | null;
	seconds: number | null;
	created_at: string;
};
type DesignedData = {
	decks: Designed[];
	runner: { reachable: boolean; ready: boolean; agent: string };
};
const DSTATUS: Record<Designed['status'], string> = {
	queued: 'waiting',
	running: 'being designed',
	done: 'ready',
	needs_review: 'needs review',
	failed: 'failed',
	cancelled: 'cancelled',
};

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const PERIOD: Record<string, string> = {
	month: 'month',
	quarter: 'quarter',
	ytd: 'year to date',
	year: '12 months',
};
const when = (iso: string) =>
	new Date(iso).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' });

/** `embedded`: shown as the Reports tab of Automations (owner, 12 Nov 2026) — no page frame or page title. */
export function ReportsView({ embedded = false }: { embedded?: boolean } = {}) {
	const [d, setD] = useState<Data | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const [creating, setCreating] = useState(false);
	const [busy, setBusy] = useState<number | null>(null);
	const [toast, setToast] = useState<string | null>(null);
	// designed decks (SlidePoise): followed while one is waiting or being designed
	const [dd, setDd] = useState<DesignedData | null>(null);
	const loadDesigned = useCallback(() => {
		fetch('/api/packs/designed-decks', { cache: 'no-store' })
			.then((r) => (r.ok ? r.json() : null))
			.then((x: DesignedData | null) => x && setDd(x))
			.catch(() => undefined);
	}, []);
	const pending = (dd?.decks ?? []).some((x) => x.status === 'queued' || x.status === 'running');
	useEffect(() => {
		loadDesigned();
		if (!pending) return;
		const t = setInterval(loadDesigned, 15_000);
		return () => clearInterval(t);
	}, [loadDesigned, pending]);
	const load = useCallback(() => {
		fetch('/api/packs/reports', { cache: 'no-store' })
			.then(async (r) =>
				r.ok
					? setD(await r.json())
					: setErr('Reports are not available for your organisation.'),
			)
			.catch(() => setErr('Reports could not be loaded.'));
	}, []);
	useEffect(load, [load]);
	const say = (m: string) => {
		setToast(m);
		setTimeout(() => setToast(null), 4000);
	};
	const act = async (url: string, method: string, body?: unknown) => {
		const r = await fetch(url, {
			method,
			headers: body ? { 'Content-Type': 'application/json' } : undefined,
			body: body ? JSON.stringify(body) : undefined,
		});
		if (!r.ok)
			throw new Error((await r.json().catch(() => ({}))).detail ?? 'That did not work.');
		return r.json();
	};
	// nothing made yet: one empty state with the one action instead of three empty sections (audit S2)
	const nothing = !!d && !d.schedules.length && !d.files.length && !(dd?.decks ?? []).length;
	const newReport = (
		<button
			type="button"
			className={styles.primary}
			onClick={() => setCreating(true)}
			disabled={!d}
		>
			New weekly report
		</button>
	);
	const names = (ids: string[]) =>
		ids.map((i) => d?.dashboards[i] ?? 'A dashboard that no longer exists').join(', ');
	return (
		<div className={embedded ? '' : shared.page}>
			<div className={embedded ? 'flex flex-col gap-4' : shared.inner}>
				{embedded ? (
					nothing ? null : (
						<div className="flex flex-wrap items-center justify-between gap-3">
							<p className="m-0 text-sm text-[var(--ff-fg-muted)]">
								Weekly decks made from your dashboards, and every deck made for you.
							</p>
							{newReport}
						</div>
					)
				) : (
					<PageHeader
						title="Reports"
						sub="Weekly decks made from your dashboards, and every deck made for you."
						actions={nothing ? undefined : newReport}
					/>
				)}
				{err && <p className={shared.error}>{err}</p>}
				{nothing && (
					<div className="flex flex-col items-center justify-center gap-3 rounded-[28px] border border-[var(--ff-border)] bg-[var(--ff-glass)] px-6 py-12 text-center">
						<h2 className="m-0 text-xl font-normal tracking-[-0.02em]">
							No reports yet
						</h2>
						<p className="m-0 max-w-[52ch] text-sm text-[var(--ff-fg-muted)]">
							Choose dashboards and a day: a deck with their charts arrives every
							week. You can also make one from Export on any dashboard.
						</p>
						{newReport}
					</div>
				)}
				{d && !nothing && (
					<>
						<h2 className={shared.cardTitle}>Weekly reports</h2>
						{d.schedules.length ? (
							<ul className={styles.list} aria-label="Weekly reports">
								{d.schedules.map((s) => (
									<li key={s.id} className={styles.item}>
										<div className={styles.itemMain}>
											<span className={styles.itemTitle}>{s.title}</span>
											<span className={styles.muted}>
												Every {DAYS[s.weekday]} at{' '}
												{String(s.hour).padStart(2, '0')}:00 ({s.tz}) ·{' '}
												{PERIOD[s.period] ?? s.period} ·{' '}
												{names(s.dashboards)}
											</span>
											<span className={styles.muted}>
												{s.enabled
													? `Next: ${when(s.next_run_at)}`
													: 'Paused'}
												{s.last_run_at
													? ` · last made ${when(s.last_run_at)}`
													: ''}
											</span>
										</div>
										<div className={styles.row}>
											<button
												type="button"
												className={styles.primary}
												disabled={busy === s.id}
												onClick={async () => {
													setBusy(s.id);
													try {
														const f = await act(
															`/api/packs/reports/schedules/${s.id}/run`,
															'POST',
														);
														say(
															f.engine === 'slidepoise'
																? 'Asked: SlidePoise is designing the slides; the deck appears below in about 30 minutes.'
																: 'Asked: Opus 5.5 is writing the slides; the deck appears below in a few minutes.',
														);
														load();
													} catch (e) {
														say((e as Error).message);
													} finally {
														setBusy(null);
													}
												}}
											>
												{busy === s.id ? 'Asking…' : 'Make it now'}
											</button>
											<button
												type="button"
												className={styles.ghost}
												onClick={async () => {
													await act(
														`/api/packs/reports/schedules/${s.id}`,
														'PATCH',
														{ enabled: !s.enabled },
													).catch((e: Error) => say(e.message));
													load();
												}}
											>
												{s.enabled ? 'Pause' : 'Resume'}
											</button>
											<button
												type="button"
												className={styles.danger}
												onClick={async () => {
													await act(
														`/api/packs/reports/schedules/${s.id}`,
														'DELETE',
													).catch((e: Error) => say(e.message));
													load();
												}}
											>
												Delete
											</button>
										</div>
									</li>
								))}
							</ul>
						) : (
							<p className={shared.empty}>
								No weekly report yet. Make one here or from Export on a dashboard.
							</p>
						)}
						{(dd?.decks ?? []).length > 0 && (
							<>
								<h2 className={shared.cardTitle} style={{ marginTop: 18 }}>
									Designed decks
								</h2>
								{dd && !dd.runner.ready && (
									<p className={styles.muted}>
										The deck runner on the host is not reachable now; waiting
										decks start when it is.
									</p>
								)}
								<ul className={styles.list} aria-label="Designed decks">
									{dd!.decks.map((x) => (
										<li key={x.id} className={styles.item}>
											<div className={styles.itemMain}>
												<span className={styles.itemTitle}>
													{x.title} · designed
												</span>
												<span className={styles.muted}>
													{when(x.created_at)} · {DSTATUS[x.status]} ·{' '}
													{x.source_slides} slides
													{x.seconds
														? ` · ${Math.round(x.seconds / 60)} min`
														: ''}
													{x.status === 'running' && x.progress
														? ` · ${x.progress}`
														: ''}
													{x.status === 'queued' && x.progress
														? ` · ${x.progress}`
														: ''}
													{x.status === 'failed' && x.error
														? ` · ${x.error}`
														: ''}
													{x.status === 'needs_review'
														? ` · numbers not in the data: ${[...(x.checks.not_in_data ?? []), ...(x.checks.chart_values_not_in_data ?? []).map(String)].slice(0, 8).join(', ')}`
														: ''}
												</span>
											</div>
											<div className={styles.row}>
												{x.report_file_id && (
													<a
														className={styles.ghost}
														href={`/api/packs/reports/files/${x.report_file_id}`}
													>
														Download
													</a>
												)}
												{x.status === 'queued' && (
													<button
														type="button"
														className={styles.danger}
														onClick={async () => {
															await act(
																`/api/packs/designed-decks/${x.id}`,
																'DELETE',
															).catch((e: Error) => say(e.message));
															loadDesigned();
														}}
													>
														Cancel
													</button>
												)}
											</div>
										</li>
									))}
								</ul>
							</>
						)}
						<h2 className={shared.cardTitle} style={{ marginTop: 18 }}>
							Decks
						</h2>
						{d.files.length ? (
							<ul className={styles.list} aria-label="Decks">
								{d.files.map((f) => (
									<li key={f.id} className={styles.item}>
										<div className={styles.itemMain}>
											<span className={styles.itemTitle}>{f.title}</span>
											<span className={styles.muted}>
												{when(f.created_at)} ·{' '}
												{f.trigger === 'schedule'
													? 'weekly'
													: f.trigger === 'designed'
														? 'designed with SlidePoise'
														: f.trigger === 'designed-review'
															? 'designed with SlidePoise · needs review'
															: 'made by hand'}{' '}
												· {f.slides} slides · {Math.round(f.size / 1024)} kB
												· {PERIOD[f.period] ?? f.period}
											</span>
										</div>
										<div className={styles.row}>
											<a
												className={styles.ghost}
												href={`/api/packs/reports/files/${f.id}`}
											>
												Download
											</a>
											<button
												type="button"
												className={styles.danger}
												aria-label={`Delete ${f.title}`}
												onClick={async () => {
													await act(
														`/api/packs/reports/files/${f.id}`,
														'DELETE',
													).catch((e: Error) => say(e.message));
													load();
												}}
											>
												Delete
											</button>
										</div>
									</li>
								))}
							</ul>
						) : (
							<p className={shared.empty}>No decks yet.</p>
						)}
					</>
				)}
			</div>
			{creating && d && (
				<ScheduleDialog
					dashboards={Object.entries(d.dashboards).map(([id, title]) => ({ id, title }))}
					initial={[]}
					period="quarter"
					filters=""
					onClose={() => setCreating(false)}
					onDone={(m) => {
						setCreating(false);
						say(m);
						load();
					}}
				/>
			)}
			{toast && (
				<div className={styles.toast} role="status">
					{toast}
				</div>
			)}
		</div>
	);
}
