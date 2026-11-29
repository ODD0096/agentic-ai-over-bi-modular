'use client';
/* WS5 · Forecast / Latest Estimate (FF-FF-09): what each of the workspace's six screens reads from the three-statement
   plan — the version and why, its input fingerprint and status, and the figures that step needs (actuals rolled in,
   drivers, the owner's entities, the bridge from the last released outlook, the reforecast advice, what the CFO's
   approval rests on). Read only: the step's form, the D5 decision and the G1 approval stay where they are; the API
   checks the person's FP&A scope (group figures need a group-wide scope). */

import { BrainState, type BrainCertified } from './BrainState';
import { DotOrText } from '@/components/home/DotNumber';
import { call } from './api';
import { ErrorBox, useLoad } from './ui';
import styles from './work.module.css';

/** The process template whose steps show this panel. */
export const WS5_CODE = 'fpa_ws05_forecast_latest_estimate';
const STEPS = ['roll', 'drivers', 'owner', 'bridge', 'trigger', 'publish'] as const;

type Kpis = Record<string, number | null> | null;
type View = {
	step: string;
	needs?: string;
	note?: string | null;
	plan?: { plan_id: string; reason: string };
	cutoff?: string;
	periods?: string[];
	input_hash?: string;
	/** whether the forward EBITDA shown is the released outlook's certified figure (B-05) */
	brain?: BrainCertified | null;
	status?: { status: string; failed: string[]; missing: string[] };
	kpis?: Kpis;
	actual_months?: { period: string; revenue: number | null; ebitda: number | null }[];
	tiles?: { id: string; label: string; value: number | null; unit: string; basis: string }[];
	drivers?: {
		driver_id: string;
		name?: string;
		label?: string;
		unit?: string;
		section?: string;
	}[];
	changes?: {
		driver_id: string;
		entity_id: string;
		period_from: string;
		old_value: number | null;
		new_value: number;
		actor_name: string;
		reason: string;
	}[];
	predictive_link?: {
		kind: string;
		forecast_run_id?: number;
		driver_id?: string;
		actor_name: string;
	} | null;
	entities?: { entity_id: string; name: string; kpis: Kpis }[];
	previous?: { id: string; name: string; cutoff: string } | null;
	movements?: {
		kpi: string;
		previous: number | null;
		current: number | null;
		change: number | null;
	}[];
	advice?: { full_reforecast: boolean; why: string; rule?: string };
	checks?: { control_id: string; status: string }[];
	predictive_input?: { ok: boolean; detail: string };
	ready?: boolean;
	unit?: { currency: string | null; scale: string; divisor: number };
};

const KPI: Record<string, string> = {
	revenue_fy: 'Revenue, horizon',
	ebitda_fy: 'EBITDA, horizon',
	net_profit_fy: 'Net profit, horizon',
	closing_cash_end: 'Closing cash, end',
	min_closing_cash: 'Lowest closing cash',
};
const STATUS: Record<string, string> = {
	VERIFIED: 'Verified',
	INCOMPLETE: 'Incomplete actuals',
	FAILED_CONTROL: 'An engine check failed',
};
// amounts in the company's reporting scale (millions, thousands): d is the view's divisor
const num = (v: number | null | undefined, d = 1) =>
	v === null || v === undefined
		? 'n/a'
		: (v / d).toLocaleString('en', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const signed = (v: number | null | undefined, d = 1) =>
	v === null || v === undefined
		? 'n/a'
		: `${v > 0 ? '+' : v < 0 ? '−' : ''}${num(Math.abs(v), d)}`;

function KpiTable({ kpis, d }: { kpis: Kpis | undefined; d: number }) {
	if (!kpis) return <p className={styles.note}>No KPI figure: an engine check failed.</p>;
	// statistics in dots (design system: "dotted numbers for statistics"); the text stays for screen readers
	return (
		<div className={styles.kpis}>
			{Object.keys(KPI).map((k) => (
				<div key={k} className={styles.kpi}>
					<span>{KPI[k]}</span>
					<b>
						<DotOrText value={num(kpis[k], d)} size={17} className={styles.kpiDots} />
					</b>
				</div>
			))}
		</div>
	);
}

export function Ws5Panel({ stepKey, processId }: { stepKey: string; processId: string }) {
	const step = (STEPS as readonly string[]).includes(stepKey) ? stepKey : null;
	const { data: v, error } = useLoad(
		() =>
			step
				? call<View>(`/fpa/ws5/${step}?process_id=${encodeURIComponent(processId)}`)
				: Promise.resolve(null),
		[step, processId],
	);
	if (!step) return null;
	if (error) return <ErrorBox error={error} />;
	if (!v) return <p className={styles.muted}>Reading the forecast…</p>;
	if (v.needs) return <p className={styles.note}>{v.needs}</p>;
	const d = v.unit?.divisor || 1;
	const unit =
		`${v.unit?.currency ?? ''} ${v.unit?.scale === 'units' ? '' : (v.unit?.scale ?? '')}`.trim();
	return (
		<section className={styles.stack} aria-label="Forecast for this step">
			<p className={styles.h3}>Forecast · this step</p>
			<p className={styles.small}>
				Version {v.plan?.plan_id} ({v.plan?.reason}) · actuals to {v.cutoff} ·{' '}
				{v.periods?.length} months ahead ·{' '}
				<b>{STATUS[v.status?.status ?? ''] ?? v.status?.status}</b>
				{v.status?.missing.length ? ` (${v.status.missing.slice(0, 4).join(', ')})` : ''} ·
				input {v.input_hash?.slice(0, 12)} · amounts in {unit}
			</p>
			<BrainState b={v.brain} scale={d} what="EBITDA, horizon" />
			{v.note && <p className={styles.note}>{v.note}</p>}

			{step === 'roll' && (
				<>
					<p className={styles.small}>
						Closed months rolled in (group, from the ledger; EBITDA = revenue + cost of
						sales + personnel + other opex, as the plan calculates it)
					</p>
					<div className={styles.tableWrap}>
						<table className={styles.table}>
							<thead>
								<tr>
									<th>Month</th>
									<th>Revenue</th>
									<th>EBITDA</th>
								</tr>
							</thead>
							<tbody>
								{(v.actual_months ?? []).map((m) => (
									<tr key={m.period}>
										<td>{m.period}</td>
										<td>{num(m.revenue, d)}</td>
										<td>{num(m.ebitda, d)}</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
					<p className={styles.small}>The forecast over the horizon</p>
					<KpiTable kpis={v.kpis} d={d} />
				</>
			)}

			{step === 'drivers' && (
				<>
					<p className={styles.small}>
						Predictive input:{' '}
						{v.predictive_link
							? v.predictive_link.kind === 'manual'
								? `built without a predictive run (declared by ${v.predictive_link.actor_name})`
								: `official run ${v.predictive_link.forecast_run_id} feeds ${v.predictive_link.driver_id}`
							: 'none named yet — link the official run, or declare the forecast built without one'}
					</p>
					<div className={styles.tableWrap}>
						<table className={styles.table}>
							<tbody>
								{(v.tiles ?? []).map((t) => (
									<tr key={t.id} title={t.basis}>
										<td>{t.label}</td>
										<td>
											{t.unit === 'count'
												? (t.value ?? 'n/a')
												: num(t.value, d)}
										</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
					<p className={styles.small}>
						Drivers the plan reads:{' '}
						<span data-no-translate>
							{[
								...new Set(
									(v.drivers ?? []).map((d) => d.name ?? d.label ?? d.driver_id),
								),
							].join(', ')}
						</span>
					</p>
					{(v.changes ?? []).length > 0 && (
						<ul className={styles.list}>
							{v.changes!.map((c, i) => (
								<li key={i} className={styles.small} data-no-translate>
									{c.driver_id} · {c.entity_id} from {c.period_from}:{' '}
									{num(c.old_value)} → {num(c.new_value)} ({c.actor_name}:{' '}
									{c.reason})
								</li>
							))}
						</ul>
					)}
				</>
			)}

			{step === 'owner' &&
				(v.entities ?? []).map((e) => (
					<div key={e.entity_id}>
						<p className={styles.small} data-no-translate>
							<b>{e.name}</b>
						</p>
						<KpiTable kpis={e.kpis} d={d} />
					</div>
				))}

			{(step === 'bridge' || step === 'trigger') && (
				<>
					{v.previous ? (
						<>
							<p className={styles.small} data-no-translate>
								From {v.previous.name} (actuals to {v.previous.cutoff}) to this
								version
							</p>
							<div className={styles.tableWrap}>
								<table className={styles.table}>
									<thead>
										<tr>
											<th>KPI</th>
											<th>Released</th>
											<th>This version</th>
											<th>Change</th>
										</tr>
									</thead>
									<tbody>
										{(v.movements ?? []).map((m) => (
											<tr key={m.kpi}>
												<td>{KPI[m.kpi] ?? m.kpi}</td>
												<td>{num(m.previous, d)}</td>
												<td>{num(m.current, d)}</td>
												<td>
													<b>{signed(m.change, d)}</b>
												</td>
											</tr>
										))}
									</tbody>
								</table>
							</div>
						</>
					) : (
						<KpiTable kpis={v.kpis} d={d} />
					)}
					{step === 'trigger' && v.advice && (
						<p className={styles.note}>
							<b>
								{v.advice.full_reforecast
									? 'Advice: a full reforecast'
									: 'Advice: roll forward, no full reforecast'}
							</b>{' '}
							— {v.advice.why}
							{v.advice.rule ? ` (${v.advice.rule})` : ''}. The decision is yours.
						</p>
					)}
				</>
			)}

			{step === 'publish' && (
				<>
					<ul className={styles.list}>
						{(v.checks ?? []).map((c) => (
							<li key={c.control_id} className={styles.small}>
								{c.status === 'PASS' ? '✓' : '✗'} {c.control_id.replace(/_/g, ' ')}
							</li>
						))}
						<li className={styles.small}>
							{v.predictive_input?.ok ? '✓' : '✗'} {v.predictive_input?.detail}
						</li>
					</ul>
					<p className={v.ready ? styles.small : styles.note}>
						{v.ready
							? 'Ready for the CFO: on approval this version is released and keeps exactly this input.'
							: 'Not ready for approval yet: see what is marked ✗.'}
					</p>
				</>
			)}
		</section>
	);
}
