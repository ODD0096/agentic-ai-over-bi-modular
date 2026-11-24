'use client';

/* Admin → Data operations → Orchestration: Dagster inside the app (owner, 20 Nov 2026: "where can I see Dagster? I want
   it integrated in the UI"). "In the app" draws the organisation's assets, schedules and runs from Dagster's API in the
   cockpit's own look — each pipeline's tables with what they depend on, their latest materialisation and the checks of
   it; start or stop a schedule, run a job. "Dagster" embeds Dagster's own UI on the same page for everything else (run
   logs, the full lineage graph), opened at the asset group or run chosen here. */

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { api } from '@/lib/predict/api';
import s from './dataOperations.module.css';

type Asset = {
	key: string;
	name: string;
	group: string;
	description: string | null;
	executable: boolean;
	deps: string[];
	materialized_at: number | null;
	run_id: string | null;
	checks: { name: string; status: string | null }[];
};
type Run = {
	runId: string;
	jobName: string;
	status: string;
	startTime: number | null;
	endTime: number | null;
	url: string;
};
type Schedule = { name: string; cron: string; timezone: string; job: string; on: boolean };
type Overview = {
	url: string;
	assets: Asset[];
	runs: Run[];
	schedules: Schedule[];
	/** Dagster's own UI shows every organisation: platform administrators only */
	full_ui: boolean;
};
/** "corvane_capex_projects" → "Capex projects" (sentence case, no organisation prefix) */
const ACRONYMS: Record<string, string> = { erp: 'ERP', hr: 'HR', fx: 'FX', gl: 'GL' };
/** a name without the organisation's database prefix ("corvane_"), in sentence case with its acronyms */
const label = (x: string, prefix = '') => {
	const t = (prefix && x.startsWith(prefix) ? x.slice(prefix.length) : x)
		.split('_')
		.map((w) => ACRONYMS[w] ?? w)
		.join(' ');
	return t.charAt(0).toUpperCase() + t.slice(1);
};

const at = (sec?: number | null) =>
	sec
		? new Date(sec * 1000).toLocaleString('en-GB', {
				day: 'numeric',
				month: 'short',
				hour: '2-digit',
				minute: '2-digit',
			})
		: '—';
/** "corvane_energy_group__treasury_to_warehouse" → "Treasury to warehouse"; the job of that group */
const groupName = (g: string) => {
	const rest = g.split('__').slice(1).join(' ').replace(/_/g, ' ');
	return rest.charAt(0).toUpperCase() + rest.slice(1);
};
const groupJob = (g: string) => {
	const [tenant, rest] = g.split('__');
	return rest === 'reconciliation' ? `reconcile__${tenant}` : `copy__${g}`;
};
const jobName = (j: string) =>
	j.startsWith('reconcile__') ? 'Reconciliation' : groupName(j.replace(/^copy__/, ''));
const cron = (c: string, tz: string) => {
	const [m, h, dom, mon, dow] = c.split(' ');
	return dom === '*' && mon === '*' && dow === '*'
		? `every day at ${h.padStart(2, '0')}:${m.padStart(2, '0')} (${tz})`
		: `${c} (${tz})`;
};
const TONE: Record<string, string> = {
	SUCCESS: 'ok',
	SUCCEEDED: 'ok',
	FAILURE: 'bad',
	FAILED: 'bad',
	CANCELED: 'bad',
};
const LABEL: Record<string, string> = {
	SUCCESS: 'Succeeded',
	FAILURE: 'Failed',
	CANCELED: 'Cancelled',
	STARTED: 'Running',
	QUEUED: 'Queued',
	STARTING: 'Starting',
	SUCCEEDED: 'Passed',
	FAILED: 'Failed',
	IN_PROGRESS: 'Running',
	SKIPPED: 'Skipped',
	EXECUTION_FAILED: 'Failed',
};
function Chip({ status }: { status: string }) {
	return (
		<span className={`${s.chip} ${TONE[status] ? s[TONE[status]] : ''}`}>
			{LABEL[status] ?? status.toLowerCase()}
		</span>
	);
}

export function Orchestration() {
	const qc = useQueryClient();
	const [view, setView] = useState<'app' | 'dagster'>('app');
	const [frame, setFrame] = useState<string | null>(null);
	const [busy, setBusy] = useState<string | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const q = useQuery({
		queryKey: ['dops-dagster'],
		queryFn: () => api<Overview>('/api/data-operations/dagster'),
		refetchInterval: 5000,
	});
	const o = q.data;
	// a deep link opens Dagster's own UI here for platform administrators, in a new tab for nobody else (it shows
	// every organisation)
	const open = (url: string) => {
		if (!o?.full_ui) return;
		setFrame(url);
		setView('dagster');
	};
	const act = async (key: string, f: () => Promise<unknown>) => {
		setBusy(key);
		setErr(null);
		try {
			await f();
			await qc.invalidateQueries({ queryKey: ['dops-dagster'] });
			await qc.invalidateQueries({ queryKey: ['data-operations'] });
		} catch (e) {
			setErr((e as Error).message);
		} finally {
			setBusy(null);
		}
	};
	const groups = o ? [...new Set(o.assets.map((a) => a.group))] : [];
	// asset keys start with the organisation's id (corvane_energy_group): its databases share the first word
	const prefix = o?.assets[0] ? `${o.assets[0].key.split('_')[0]}_` : '';
	const byKey = new Map((o?.assets ?? []).map((a) => [a.key, a]));
	return (
		<>
			<div className={s.filters} role="group" aria-label="Orchestration view">
				{(
					[
						['app', 'In the app'],
						...(o?.full_ui ? ([['dagster', 'Dagster']] as const) : []),
					] as const
				).map(([k, l]) => (
					<button
						key={k}
						type="button"
						aria-pressed={view === k}
						className={`${s.pill} ${view === k ? s.pillOn : ''}`}
						onClick={() => setView(k)}
					>
						{l}
					</button>
				))}
				<span className={s.cardSub}>
					{q.isError
						? (q.error as Error).message
						: o
							? `Dagster · ${o.assets.filter((a) => a.executable).length} assets, ${o.schedules.length} ${o.schedules.length === 1 ? 'schedule' : 'schedules'} · updates every 5 seconds`
							: 'Reading Dagster…'}
				</span>
			</div>
			{err && <p className={s.msgBad}>{err}</p>}
			{view === 'dagster' ? (
				<section className={`${s.glass} ${s.embed}`}>
					{o ? (
						<iframe
							title="Dagster"
							className={s.frame}
							src={frame ?? `${o.url}/assets`}
						/>
					) : (
						<p className={s.empty}>Dagster is not reachable.</p>
					)}
				</section>
			) : (
				<div className={s.grid}>
					{groups.map((g) => {
						const own = o!.assets.filter((a) => a.group === g && a.executable);
						const last = Math.max(0, ...own.map((a) => a.materialized_at ?? 0));
						return (
							<section key={g} className={`${s.card} ${s.span2}`}>
								<div className={s.cardHead}>
									<h2 className={s.cardTitle}>{groupName(g)}</h2>
									<span className={s.actions}>
										<button
											type="button"
											className={s.secondary}
											disabled={busy === g}
											onClick={() =>
												act(g, () =>
													api(
														`/api/data-operations/dagster/jobs/${groupJob(g)}/run`,
														{
															method: 'POST',
														},
													),
												)
											}
										>
											{busy === g ? 'Starting…' : 'Run now'}
										</button>
										{o!.full_ui && (
											<button
												type="button"
												className={s.link}
												onClick={() =>
													open(
														`${o!.url}/locations/data_operations/asset-groups/${g}`,
													)
												}
											>
												Graph in Dagster
											</button>
										)}
									</span>
								</div>
								<p className={s.cardSub}>
									{last
										? `Last materialised ${at(last)}`
										: 'Not materialised in Dagster yet'}{' '}
									· {own.length} assets
								</p>
								<div className={s.list} style={{ maxHeight: 'none' }}>
									{own.map((a) => (
										<div key={a.key} className={s.dagRow}>
											<span className={s.dagDeps}>
												{a.deps.map((d) => (
													<span
														key={d}
														className={s.dagNode}
														title={byKey.get(d)?.description ?? d}
													>
														{label(d.split('/').slice(-1)[0], prefix)}
													</span>
												))}
											</span>
											<span className={s.dagArrow} aria-hidden="true">
												→
											</span>
											<span
												className={`${s.dagNode} ${s.dagMain}`}
												title={a.description ?? ''}
											>
												<b>{label(a.name, prefix)}</b>
												<small>
													{a.materialized_at
														? `materialised ${at(a.materialized_at)}`
														: 'never materialised'}
												</small>
												<span className={s.dagChecks}>
													{a.checks.map((c) => (
														<span
															key={c.name}
															title={c.name.replace(/_/g, ' ')}
														>
															<Chip status={c.status ?? 'not run'} />
														</span>
													))}
												</span>
											</span>
										</div>
									))}
								</div>
							</section>
						);
					})}
					<section className={s.card}>
						<h2 className={s.cardTitle}>Schedules</h2>
						{o?.schedules.length ? (
							<div className={s.list}>
								{o.schedules.map((sc) => (
									<div key={sc.name} className={s.row}>
										<span className={s.rowMain}>
											<span className={s.rowTitle}>{jobName(sc.job)}</span>
											<span className={s.rowSub}>
												{cron(sc.cron, sc.timezone)}
											</span>
										</span>
										<button
											type="button"
											role="switch"
											aria-checked={sc.on}
											aria-label={`${jobName(sc.job)} schedule`}
											className={`${s.switch} ${sc.on ? s.switchOn : ''}`}
											disabled={busy === sc.name}
											onClick={() =>
												act(sc.name, () =>
													api(
														`/api/data-operations/dagster/schedules/${sc.name}`,
														{
															method: 'POST',
															body: { on: !sc.on },
														},
													),
												)
											}
										/>
									</div>
								))}
							</div>
						) : (
							<p className={s.empty}>
								No schedule: pipelines run when someone runs them.
							</p>
						)}
						<h2 className={s.cardTitle}>Recent runs</h2>
						{o?.runs.length ? (
							<div className={s.list}>
								{o.runs.map((r) => (
									<button
										key={r.runId}
										type="button"
										className={`${s.row} ${s.pickRow}`}
										disabled={!o.full_ui}
										onClick={() => open(r.url)}
									>
										<span className={s.rowMain}>
											<span className={s.rowTitle}>{jobName(r.jobName)}</span>
											<span className={s.rowSub}>
												{at(r.startTime)}
												{r.startTime && r.endTime
													? ` · ${Math.round(r.endTime - r.startTime)} s`
													: ''}
											</span>
										</span>
										<Chip status={r.status} />
									</button>
								))}
							</div>
						) : (
							<p className={s.empty}>No run in Dagster yet.</p>
						)}
					</section>
				</div>
			)}
		</>
	);
}
