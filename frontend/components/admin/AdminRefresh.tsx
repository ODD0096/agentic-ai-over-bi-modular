'use client';

/* Admin → AI refresh: every minute the platform checks whether the organisation's data (or its own prompts and AI
   skills) changed; when they did, it writes the AI content people open again — every tile's analysis, the home's
   cards, the chat's starter questions and everyone's dashboard suggestions — so it is ready before anyone opens it.
   This page shows the last check, the data date, each run and what it wrote; "Refresh now" starts a run. */

import { PageHeader } from '@components/work/ui';
import { useCallback, useEffect, useState } from 'react';
import styles from './admin.module.css';
import { plainError } from '@lib/failText';
import { adminBrowserService } from '@core/services/browser/admin';

type Run = {
	id: number;
	trigger: string;
	asof: string | null;
	started_at: string;
	finished_at: string | null;
	status: string;
	items: Record<string, number>;
	errors: string[];
};
type View = {
	organisation: string;
	every_seconds: number;
	tiles: number;
	now: string;
	state: {
		checked_at: string | null;
		changed_at: string | null;
		asof: string | null;
		running: boolean;
		last_error: string | null;
	} | null;
	runs: Run[];
};

const ago = (iso: string | null | undefined, now: string) => {
	if (!iso) return 'never';
	const s = Math.max(0, Math.round((new Date(now).getTime() - new Date(iso).getTime()) / 1000));
	if (s < 60) return `${s} s ago`;
	if (s < 3600) return `${Math.round(s / 60)} min ago`;
	if (s < 86400) return `${Math.round(s / 3600)} h ago`;
	return new Date(iso).toLocaleDateString('en-GB', {
		day: 'numeric',
		month: 'short',
		year: 'numeric',
	});
};
const took = (r: Run) =>
	r.finished_at
		? `${Math.max(1, Math.round((new Date(r.finished_at).getTime() - new Date(r.started_at).getTime()) / 1000))} s`
		: 'running';
const ITEM: Record<string, string> = {
	analyses_written: 'analyses written',
	analyses_unchanged: 'analyses still current',
	home_cards: 'home cards',
	starter_questions: 'starter questions',
	dashboard_suggestions: 'people’s dashboard suggestions',
};

export function AdminRefresh() {
	const [v, setV] = useState<View | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [asked, setAsked] = useState(false);
	const load = useCallback(() => {
		adminBrowserService
			.getAiRefresh()
			.then(async (r) =>
				r.ok
					? r.json()
					: Promise.reject(
							new Error((await r.json().catch(() => ({}))).detail ?? 'Not available'),
						),
			)
			.then((x: View) => {
				setV(x);
				setError(null);
			})
			.catch((e: Error) => setError(plainError(e)));
	}, []);
	useEffect(() => {
		load();
		// the checks run every minute; the page follows them
		const t = setInterval(load, 10_000);
		return () => clearInterval(t);
	}, [load]);
	const runNow = async () => {
		setAsked(true);
		await adminBrowserService.refreshAi().catch(() => undefined);
		load();
	};
	const running = !!v?.state?.running || v?.runs[0]?.status === 'running';
	return (
		<div className={styles.page}>
			<PageHeader
				title="AI refresh"
				sub={`When ${v?.organisation ?? 'your organisation'}'s data, prompts or skills change, the analyses, Home cards and chat starters are written again before anyone opens them.`}
				actions={
					<button
						type="button"
						className={styles.primaryBtn}
						disabled={running}
						onClick={() => void runNow()}
					>
						{running ? 'Refreshing…' : 'Refresh now'}
					</button>
				}
			/>
			{error && <p className={styles.error}>{error}</p>}
			{!v && !error && <div className={styles.skeleton} />}
			{v && (
				<>
					<section className={styles.stats} aria-label="Status">
						<div className={styles.stat}>
							<span>Last check</span>
							<b>{ago(v.state?.checked_at, v.now)}</b>
							<span>every {Math.round(v.every_seconds)} s</span>
						</div>
						<div className={styles.stat}>
							<span>Data up to</span>
							<b>{v.state?.asof ?? '—'}</b>
							<span>the latest date in the data</span>
						</div>
						<div className={styles.stat}>
							<span>Last written</span>
							<b>{ago(v.state?.changed_at, v.now)}</b>
							<span>
								{running ? 'a run is going on now' : 'after the last change'}
							</span>
						</div>
						<div className={styles.stat}>
							<span>Tiles kept analysed</span>
							<b>{v.tiles}</b>
							<span>at each dashboard&apos;s default view</span>
						</div>
					</section>
					{v.state?.last_error && (
						<p className={styles.error}>Last problem: {v.state.last_error}</p>
					)}
					{asked && running && (
						<p className={styles.muted}>
							Writing the AI content again; this page updates itself.
						</p>
					)}
					<section className={styles.panel} aria-label="Runs">
						<h2>Runs</h2>
						{v.runs.length === 0 && (
							<p className={styles.muted}>No run yet; the first check starts one.</p>
						)}
						{v.runs.length > 0 && (
							<div className={styles.tableWrap}>
								<table className={styles.table}>
									<thead>
										<tr>
											<th>Started</th>
											<th>Why</th>
											<th>Data up to</th>
											<th>Took</th>
											<th>What was written</th>
											<th>Status</th>
										</tr>
									</thead>
									<tbody>
										{v.runs.map((r) => (
											<tr key={r.id}>
												<td>{ago(r.started_at, v.now)}</td>
												<td>{r.trigger}</td>
												<td>{r.asof ?? '—'}</td>
												<td>{took(r)}</td>
												<td className={styles.muted}>
													{Object.entries(r.items)
														.filter(([, n]) => n > 0)
														.map(
															([k, n]) =>
																`${n} ${ITEM[k] ?? k.replace(/_/g, ' ')}`,
														)
														.join(' · ') || '—'}
													{r.errors.length > 0 && (
														<span title={r.errors.join('\n')}>
															{' '}
															· {r.errors.length} could not be written
														</span>
													)}
												</td>
												<td>
													<span className={styles.tag}>{r.status}</span>
												</td>
											</tr>
										))}
									</tbody>
								</table>
							</div>
						)}
					</section>
				</>
			)}
		</div>
	);
}
