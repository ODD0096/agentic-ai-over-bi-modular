'use client';

/* Live & monitor in the studio, as in the reference: how many forecasts in production are healthy (hero and tiles), one
   register row per forecast (owner, version, latest official run, health, where it is shown), and an action card only
   for a check that is not OK, assigned to the forecast's business owner. Every check stays listed below, folded. The
   checks themselves are the API's (predict/monitoring); nothing is judged here beyond counting their statuses. */

import { useEffect, useState, type ReactNode } from 'react';
import { api } from '@/lib/predict/api';
import styles from './monitor.module.css';

type Check = {
	spec: string;
	spec_id: number;
	check_name: string;
	status: string;
	detail: string;
	at: string;
};
type Forecast = {
	id: number;
	name: string;
	version: string | null;
	as_of: string | null;
	last_update: string | null;
	in_production: boolean;
};
type Widget = { spec_id: number; status: string; placements: string[] };
type Place = { id: string; label: string };

const OK = new Set(['ok', 'pass']);
const BAD = new Set(['fail', 'alert']);
const PAGES: Record<string, string> = {
	forecasts: 'Forecasts page',
	'planning.forecast': 'Planning → Forecast',
	cockpit: 'Home cockpit',
	'workspace.forecast_cycle': 'Forecast-cycle workspace',
};
const day = (iso: string | null) =>
	iso
		? new Date(iso).toLocaleDateString('en-GB', {
				day: 'numeric',
				month: 'short',
				year: 'numeric',
			})
		: '—';

export function ProductionMonitor({
	checks,
	owner,
	label,
	runChecks,
	onRuns,
}: {
	checks: Check[];
	/** the business owner of a prediction, by name */
	owner: (specId: number) => string | null;
	/** a check's name in words */
	label: (check: string) => string;
	/** the "Run checks" button, or null for a person who may not run them */
	runChecks: ReactNode;
	onRuns: () => void;
}) {
	const [forecasts, setForecasts] = useState<Forecast[]>([]);
	const [widgets, setWidgets] = useState<Widget[]>([]);
	const [places, setPlaces] = useState<Place[]>([]);
	const [showAll, setShowAll] = useState(false);
	useEffect(() => {
		let live = true;
		api<Forecast[]>('/api/predict/forecasts')
			.then((f) => live && setForecasts(f))
			.catch(() => undefined);
		// who may not manage widgets sees no placement column values; the register still shows
		api<{ widgets: Widget[] }>('/api/predict/insights/widgets/admin')
			.then((w) => live && setWidgets(w.widgets))
			.catch(() => undefined);
		api<Place[]>('/api/predict/placements')
			.then((p) => live && setPlaces(p))
			.catch(() => undefined);
		return () => {
			live = false;
		};
	}, []);

	const bySpec = new Map<number, Check[]>();
	for (const c of checks) bySpec.set(c.spec_id, [...(bySpec.get(c.spec_id) ?? []), c]);
	const ids = [
		...new Set([
			...forecasts.filter((f) => f.in_production).map((f) => f.id),
			...bySpec.keys(),
		]),
	];
	const health = (id: number) => {
		const cs = bySpec.get(id) ?? [];
		if (!cs.length) return 'unchecked';
		if (cs.some((c) => BAD.has(c.status))) return 'review';
		if (cs.some((c) => !OK.has(c.status))) return 'watch';
		return 'healthy';
	};
	const healthy = ids.filter((id) => health(id) === 'healthy').length;
	const attention = checks.filter((c) => !OK.has(c.status));
	const lastChecked = checks.reduce<string | null>((a, c) => (!a || c.at > a ? c.at : a), null);
	const placeLabel = (p: string) => PAGES[p] ?? places.find((x) => x.id === p)?.label ?? p;
	const shownOn = (id: number) =>
		[
			...new Set(
				widgets
					.filter((w) => w.spec_id === id && w.status === 'published')
					.flatMap((w) => w.placements.map(placeLabel)),
			),
		].join(', ');

	if (!ids.length)
		return (
			<section className={styles.empty} aria-label="Production register">
				<h3 className={styles.title}>Nothing in production yet</h3>
				<p className={styles.sub}>
					A forecast appears here once an administrator has authorised a version and the
					first official run is made.
				</p>
			</section>
		);

	return (
		<div className={styles.wrap}>
			<section className={styles.hero} aria-label="Model health">
				<div className={styles.heroLead}>
					<p className={styles.eyebrow}>Healthy forecasts</p>
					<strong className={styles.big}>
						{healthy}
						<span>/{ids.length}</span>
					</strong>
					<span className={styles.sub}>
						in production with every check OK
						{lastChecked ? ` · last checked ${day(lastChecked)}` : ''}
					</span>
					<div className={styles.heroActions}>{runChecks}</div>
				</div>
				<div className={styles.tiles}>
					<div className={styles.tile}>
						<span className={styles.tileLabel}>In production</span>
						<strong className={styles.tileValue}>{ids.length}</strong>
					</div>
					<div className={attention.length ? styles.tileWarn : styles.tileOk}>
						<span className={styles.tileLabel}>Need attention</span>
						<strong className={styles.tileValue}>{attention.length}</strong>
						<span className={styles.tileSub}>
							{attention.length === 1 ? 'check' : 'checks'} not OK
						</span>
					</div>
					<div className={styles.tile}>
						<span className={styles.tileLabel}>Checks recorded</span>
						<strong className={styles.tileValue}>{checks.length}</strong>
					</div>
				</div>
			</section>

			<section className={styles.card} aria-label="Production register">
				<header className={styles.head}>
					<div>
						<p className={styles.eyebrow}>Production register</p>
						<h3 className={styles.title}>One row per forecast in production</h3>
					</div>
					<button type="button" className={styles.link} onClick={onRuns}>
						Compare training runs →
					</button>
				</header>
				<div className={styles.tableWrap}>
					<table className={styles.table}>
						<thead>
							<tr>
								<th>Forecast</th>
								<th>Owner</th>
								<th>Version</th>
								<th>Latest run</th>
								<th>Health</th>
								<th>Shown on</th>
							</tr>
						</thead>
						<tbody>
							{ids.map((id) => {
								const f = forecasts.find((x) => x.id === id);
								const h = health(id);
								return (
									<tr key={id}>
										<td className={styles.name}>
											{f?.name ?? bySpec.get(id)?.[0].spec}
										</td>
										<td>{owner(id) ?? 'Not named'}</td>
										<td>{f?.version ?? '—'}</td>
										<td>
											{f?.last_update
												? day(f.last_update)
												: 'No official run'}
											{f?.as_of ? (
												<span className={styles.muted}>
													{' '}
													· data to {day(f.as_of)}
												</span>
											) : null}
										</td>
										<td>
											<span className={styles[`h_${h}`]}>
												{h === 'healthy'
													? 'Healthy'
													: h === 'watch'
														? 'Watch'
														: h === 'review'
															? 'Needs review'
															: 'Not checked yet'}
											</span>
										</td>
										<td>
											{shownOn(id) || (
												<span className={styles.muted}>Not placed</span>
											)}
										</td>
									</tr>
								);
							})}
						</tbody>
					</table>
				</div>
			</section>

			<section className={styles.card} aria-label="Needs attention">
				<header className={styles.head}>
					<div>
						<p className={styles.eyebrow}>Action queue</p>
						<h3 className={styles.title}>What needs attention?</h3>
					</div>
				</header>
				{attention.length ? (
					<ul className={styles.actions}>
						{attention.map((c) => (
							<li
								key={`${c.spec_id}-${c.check_name}`}
								className={BAD.has(c.status) ? styles.actBad : styles.actWarn}
							>
								<span className={styles.actHead}>
									<strong>{label(c.check_name)}</strong>
									<span className={styles.actFor}>{c.spec}</span>
								</span>
								<span className={styles.actDetail}>{c.detail}</span>
								<span className={styles.actWho}>
									Assigned to {owner(c.spec_id) ?? 'the business owner'} · checked{' '}
									{day(c.at)}
								</span>
							</li>
						))}
					</ul>
				) : (
					<p className={styles.allOk}>
						Nothing needs attention: all {checks.length} checks are OK.
					</p>
				)}
				<button
					type="button"
					className={styles.link}
					aria-expanded={showAll}
					onClick={() => setShowAll((s) => !s)}
				>
					{showAll ? 'Hide the checks' : `Every check (${checks.length})`}
				</button>
				{showAll && (
					<ul className={styles.checks} aria-label="Every check">
						{checks.map((c) => (
							<li key={`${c.spec_id}-${c.check_name}`}>
								<span>
									{label(c.check_name)}
									<span className={styles.muted}> · {c.spec}</span>
								</span>
								<span className={styles.muted}>{c.detail}</span>
								<span
									className={OK.has(c.status) ? styles.h_healthy : styles.h_watch}
								>
									{OK.has(c.status) ? 'OK' : c.status}
								</span>
							</li>
						))}
					</ul>
				)}
			</section>
		</div>
	);
}
