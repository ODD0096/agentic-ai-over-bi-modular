'use client';

/* Planning → Scenarios (spec v2.0 D2.3, L2): a scenario is a branch — the base forecast (by its hash) plus changed
   business drivers. Moving a slider changes nothing; "Preview impact" asks the engine for baseline, scenario and
   delta with the tie-out checks and the constraints (minimum cash, facility headroom, leverage). A preview is never
   an official forecast; "Save as scenario" stores the branch and its result hash, and the approved plan stays as it
   is. Sensitivity, two-way grids, Monte Carlo (only with distributions set here) and the cash-floor optimiser run on
   the same engine; an infeasible answer is shown as infeasible. */

import { useMemo, useState } from 'react';
import { LineChart } from '@components/packs/charts';
import w from '@components/work/work.module.css';
import { FpaError, post } from '@components/fpa/api';
import s from '../fpa.module.css';
import { chartMoney, money as fmtMoney, month, num, pct, type Money } from '@components/fpa/format';
import type { Context, Driver, Lines, Preview } from '@components/fpa/types';
import {
	Card,
	Dialog,
	Loading,
	Problem,
	ReasonField,
	Section,
	Status,
	useFpa,
} from '@components/fpa/ui';

type Saved = {
	id: string;
	name: string;
	kind: string;
	status: string;
	deltas: {
		driver_id: string;
		period_from: string;
		entity_id?: string | null;
		pct_change?: number;
		new_value?: number;
		abs_change?: number;
	}[];
	summary: { kpis: Preview['kpis']; feasible: boolean } | null;
	stale: boolean;
	stale_reason: string | null;
};
type View = {
	base_plan_id: string;
	base_hash: string;
	cutoff: string;
	periods: string[];
	base_kpis: Record<string, number | null>;
	scenarios: Saved[];
	controls: Driver[];
	group: Lines;
};

const SLIDERS: {
	id: string;
	label: string;
	unit: string;
	min: number;
	max: number;
	step: number;
}[] = [
	{ id: 'volume', label: 'Volume', unit: '%', min: -20, max: 20, step: 1 },
	{ id: 'price', label: 'Price', unit: '%', min: -20, max: 20, step: 1 },
	{
		id: 'revenue',
		label: 'Revenue (where no volume × price)',
		unit: '%',
		min: -20,
		max: 20,
		step: 1,
	},
	{ id: 'cogs_pct', label: 'COGS % of revenue', unit: 'pts', min: -5, max: 5, step: 0.5 },
	{ id: 'inflation_pct', label: 'Cost inflation', unit: 'pts', min: -3, max: 6, step: 0.5 },
	{ id: 'dso_days', label: 'DSO', unit: 'days', min: -15, max: 30, step: 1 },
];

export function ScenariosTab({ ctx, money }: { ctx: Context; money: Money }) {
	const v = useFpa<View>('/fpa/planning/scenarios');
	const [move, setMove] = useState<Record<string, number>>({});
	const [from, setFrom] = useState<string>('');
	const [pv, setPv] = useState<Preview | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const [selected, setSelected] = useState<string>('base');
	const [dialog, setDialog] = useState<null | 'save' | 'sens' | 'mc' | 'opt' | 'compare'>(null);
	const canPreview = ctx.scope.permissions.includes('fpa:scenario:preview');
	const canSave = ctx.scope.permissions.includes('fpa:scenario:save');
	const available = useMemo(
		() => new Set((v.data?.controls ?? []).map((c) => c.driver_id)),
		[v.data],
	);
	if (v.error) return <Problem error={v.error} />;
	if (!v.data) return <Loading />;
	const d = v.data;
	const start = from || d.periods[0];
	const deltas = Object.entries(move)
		.filter(([, x]) => x !== 0)
		.map(([id, x]) =>
			SLIDERS.find((sl) => sl.id === id)?.unit === '%'
				? { driver_id: id, period_from: start, pct_change: x, reason: 'what-if' }
				: { driver_id: id, period_from: start, abs_change: x, reason: 'what-if' },
		);
	const preview = async (ds: Record<string, unknown>[] = deltas) => {
		setBusy(true);
		setErr(null);
		try {
			setPv(await post<Preview>('/fpa/scenarios/preview', { deltas: ds }));
		} catch (e) {
			setErr(e instanceof FpaError ? e.message : String(e));
		} finally {
			setBusy(false);
		}
	};
	const pick = (id: string) => {
		setSelected(id);
		const sc = d.scenarios.find((x) => x.id === id);
		if (!sc) {
			setMove({});
			setPv(null);
			return;
		}
		const m: Record<string, number> = {};
		for (const x of sc.deltas) m[x.driver_id] = x.pct_change ?? x.abs_change ?? 0;
		setMove(m);
		if (sc.deltas[0]?.period_from) setFrom(sc.deltas[0].period_from);
		void preview(sc.deltas.map((x) => ({ ...x, reason: 'saved scenario' })));
	};
	const k = pv?.kpis;
	const tile = (label: string, key: string) => {
		const b = k?.[key]?.baseline ?? d.base_kpis[key] ?? null;
		const a = k?.[key]?.adjusted ?? null;
		return (
			<div className={s.cmp} key={key}>
				<div className={s.kpiLabel}>
					<span>{label}</span>
				</div>
				<div className={s.cmpBig}>{fmtMoney(a ?? b, money)}</div>
				<div className={s.cmpRow}>
					<span>Baseline</span>
					<span>{fmtMoney(b, money)}</span>
				</div>
				<div className={s.cmpRow}>
					<span>Delta</span>
					<span
						className={a === null ? s.dim : (a ?? 0) - (b ?? 0) >= 0 ? s.good : s.bad}
					>
						{a === null ? '—' : fmtMoney((a ?? 0) - (b ?? 0), money, { sign: true })}
					</span>
				</div>
			</div>
		);
	};
	const rows = pv
		? d.periods.flatMap((p) => [
				{
					x: `${p}-01`,
					series: 'Baseline closing cash',
					value: (pv.baseline.group.closing_cash?.[p] ?? null) as number | null,
				},
				{
					x: `${p}-01`,
					series: 'Scenario closing cash',
					value: (pv.adjusted.group.closing_cash?.[p] ?? null) as number | null,
				},
			])
		: d.periods.map((p) => ({
				x: `${p}-01`,
				series: 'Baseline closing cash',
				value: (d.group.closing_cash?.[p] ?? null) as number | null,
			}));
	chartMoney(money);
	return (
		<div className={s.frame}>
			<div className={s.headRow}>
				<div className={s.pillRow} role="radiogroup" aria-label="Scenario">
					<button
						type="button"
						role="radio"
						aria-checked={selected === 'base'}
						className={`${s.pill} ${selected === 'base' ? s.pillOn : ''}`}
						onClick={() => pick('base')}
					>
						Base
					</button>
					{d.scenarios.map((x) => (
						<button
							key={x.id}
							type="button"
							role="radio"
							aria-checked={selected === x.id}
							className={`${s.pill} ${selected === x.id ? s.pillOn : ''}`}
							onClick={() => pick(x.id)}
							title={x.stale_reason ?? undefined}
						>
							{x.name}
							{x.stale ? ' · stale' : ''}
						</button>
					))}
				</div>
				<div className={w.row}>
					<button
						type="button"
						className={w.ghost}
						onClick={() => setDialog('sens')}
						disabled={!canPreview}
					>
						Open sensitivity
					</button>
					<button type="button" className={w.ghost} onClick={() => setDialog('compare')}>
						Compare scenarios
					</button>
					<button
						type="button"
						className={w.ghost}
						onClick={() => setDialog('mc')}
						disabled={!canPreview}
					>
						Monte Carlo
					</button>
					<button
						type="button"
						className={w.ghost}
						onClick={() => setDialog('opt')}
						disabled={!canPreview}
					>
						Constraints
					</button>
				</div>
			</div>
			<div className={s.compare}>
				{tile('Revenue', 'revenue_fy')}
				{tile('EBITDA', 'ebitda_fy')}
				{tile('Net profit', 'net_profit_fy')}
				{tile('Closing cash', 'closing_cash_end')}
			</div>
			<div className={s.split}>
				<Card
					title={`Closing cash · ${money.currency}`}
					actions={
						pv ? (
							<Status value={pv.feasible ? 'Feasible' : 'Infeasible'} />
						) : (
							<Status value="Baseline" />
						)
					}
				>
					<LineChart
						rows={rows}
						f="money"
						order={['Baseline closing cash', 'Scenario closing cash']}
						dashed={['Baseline']}
					/>
					{pv ? (
						<>
							<div className={s.context}>
								{Object.entries(pv.constraints).map(([key, c]) => (
									<span key={key} title={c.basis ?? undefined}>
										<Status
											value={`${key.replace(/_/g, ' ')}: ${c.status}${c.worst_period ? ` (${month(c.worst_period)})` : ''}`}
										/>
									</span>
								))}
								{pv.checks.map((c) => (
									<Status
										key={c.control_id}
										value={`${c.control_id.replace(/_/g, ' ')} ${c.status}`}
									/>
								))}
							</div>
							<p className={w.small}>
								Simulated, not an official forecast. Base{' '}
								{pv.base_hash.slice(0, 10)} → result {pv.result_hash.slice(0, 10)};
								changed lines: {pv.changed_lines.slice(0, 8).join(', ')}
								{pv.changed_lines.length > 8 ? '…' : ''}.
							</p>
						</>
					) : (
						<p className={w.small}>
							The working forecast as it is. Move a driver and preview its impact.
						</p>
					)}
				</Card>
				<Card title="Business drivers">
					<div className={s.controls}>
						<label className={s.field}>
							<span>Effective from</span>
							<select
								className={w.select}
								value={start}
								onChange={(e) => setFrom(e.target.value)}
							>
								{d.periods.map((p) => (
									<option key={p} value={p}>
										{month(p)}
									</option>
								))}
							</select>
						</label>
						{SLIDERS.filter((sl) => available.has(sl.id)).map((sl) => (
							<div key={sl.id} className={s.control}>
								<div className={s.controlHead}>
									<label htmlFor={`sl-${sl.id}`}>{sl.label}</label>
									<span>
										{(move[sl.id] ?? 0) > 0 ? '+' : ''}
										{num(move[sl.id] ?? 0, sl.step < 1 ? 1 : 0)} {sl.unit}
									</span>
								</div>
								<input
									id={`sl-${sl.id}`}
									className={s.range}
									type="range"
									min={sl.min}
									max={sl.max}
									step={sl.step}
									value={move[sl.id] ?? 0}
									onChange={(e) =>
										setMove({ ...move, [sl.id]: Number(e.target.value) })
									}
								/>
							</div>
						))}
						{err ? <p className={w.error}>{err}</p> : null}
						<div className={w.row}>
							<button
								type="button"
								className={s.ink}
								disabled={busy || !canPreview || !deltas.length}
								onClick={() => preview()}
							>
								{busy ? 'Calculating…' : 'Preview impact'}
							</button>
							<button
								type="button"
								className={w.ghost}
								onClick={() => {
									setMove({});
									setPv(null);
									setSelected('base');
								}}
							>
								Reset to baseline
							</button>
							<button
								type="button"
								className={w.ghost}
								disabled={!pv || !canSave}
								onClick={() => setDialog('save')}
							>
								Save as scenario
							</button>
						</div>
						<a
							className={w.link}
							href={`/chat?ask=${encodeURIComponent('Which driver changes would keep closing cash above the minimum in the downside scenario?')}`}
						>
							Ask the agent
						</a>
					</div>
				</Card>
			</div>
			{dialog === 'save' && pv ? (
				<SaveDialog
					deltas={deltas}
					feasible={pv.feasible}
					onClose={() => setDialog(null)}
					onDone={() => {
						setDialog(null);
						v.reload();
					}}
				/>
			) : null}
			{dialog === 'sens' ? (
				<Sensitivity
					drivers={[...available]}
					periods={d.periods}
					money={money}
					onClose={() => setDialog(null)}
				/>
			) : null}
			{dialog === 'compare' ? (
				<Compare scenarios={d.scenarios} money={money} onClose={() => setDialog(null)} />
			) : null}
			{dialog === 'mc' ? (
				<MonteCarlo
					drivers={[...available]}
					periods={d.periods}
					money={money}
					onClose={() => setDialog(null)}
				/>
			) : null}
			{dialog === 'opt' ? <Optimise money={money} onClose={() => setDialog(null)} /> : null}
		</div>
	);
}

function SaveDialog({
	deltas,
	feasible,
	onClose,
	onDone,
}: {
	deltas: unknown[];
	feasible: boolean;
	onClose: () => void;
	onDone: () => void;
}) {
	const [name, setName] = useState('');
	const [kind, setKind] = useState('custom');
	const [note, setNote] = useState('');
	const [err, setErr] = useState<string | null>(null);
	return (
		<Dialog
			title="Save as scenario"
			sub="A branch on the base forecast; the approved plan does not change."
			onClose={onClose}
		>
			<div className={s.formGrid}>
				<label className={s.field}>
					<span>Name</span>
					<input
						className={w.input}
						value={name}
						onChange={(e) => setName(e.target.value)}
					/>
				</label>
				<label className={s.field}>
					<span>Kind</span>
					<select
						className={w.select}
						value={kind}
						onChange={(e) => setKind(e.target.value)}
					>
						<option value="upside">Upside</option>
						<option value="downside">Downside</option>
						<option value="custom">Custom</option>
					</select>
				</label>
			</div>
			<p className={w.small}>
				{feasible
					? 'The preview is feasible.'
					: 'The preview breaches a constraint; it is saved as infeasible.'}
			</p>
			<ReasonField value={note} onChange={setNote} min={0} label="Note (optional)" />
			{err ? <p className={w.error}>{err}</p> : null}
			<div className={w.row}>
				<button
					type="button"
					className={w.primary}
					disabled={name.trim().length < 3}
					onClick={async () => {
						try {
							await post('/fpa/scenarios', { name, kind, deltas, note });
							onDone();
						} catch (e) {
							setErr(e instanceof FpaError ? e.message : String(e));
						}
					}}
				>
					Save
				</button>
			</div>
		</Dialog>
	);
}

type Impact = {
	base: number | null;
	low: number | null;
	high: number | null;
	impact_low: number | null;
	impact_high: number | null;
	swing: number | null;
};
type OneWay = {
	rows: {
		driver_id: string;
		low_value: number | null;
		high_value: number | null;
		kpis: Record<string, Impact>;
	}[];
	base: Record<string, number | null>;
	result_hash: string;
};

function Sensitivity({
	drivers,
	periods,
	money,
	onClose,
}: {
	drivers: string[];
	periods: string[];
	money: Money;
	onClose: () => void;
}) {
	const [res, setRes] = useState<OneWay | null>(null);
	const [grid, setGrid] = useState<{
		grid: (number | null)[][];
		steps1: number[];
		steps2: number[];
		d1: string;
		d2: string;
	} | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const [pctv, setPct] = useState(10);
	const [d1, setD1] = useState(drivers.includes('price') ? 'price' : drivers[0]);
	const [d2, setD2] = useState(
		drivers.includes('volume') ? 'volume' : (drivers[1] ?? drivers[0]),
	);
	const run = async () => {
		setErr(null);
		try {
			setRes(
				await post<OneWay>('/fpa/scenarios/sensitivity', {
					driver_ids: drivers.filter(
						(x) => x !== 'revenue' || !drivers.includes('volume'),
					),
					pct: pctv,
				}),
			);
		} catch (e) {
			setErr(e instanceof FpaError ? e.message : String(e));
		}
	};
	const runGrid = async () => {
		setErr(null);
		const steps = [-10, -5, 0, 5, 10];
		try {
			const g = await post<{ grid: (number | null)[][] }>('/fpa/scenarios/two-way', {
				d1,
				d2,
				steps1: steps,
				steps2: steps,
				kpi: 'ebitda_fy',
			});
			setGrid({ grid: g.grid, steps1: steps, steps2: steps, d1, d2 });
		} catch (e) {
			setErr(e instanceof FpaError ? e.message : String(e));
		}
	};
	const base = res?.base?.ebitda_fy ?? null;
	const swings = (res?.rows ?? []).map((r) => ({
		id: r.driver_id,
		lo: r.kpis.ebitda_fy?.impact_low ?? 0,
		hi: r.kpis.ebitda_fy?.impact_high ?? 0,
	}));
	const span = Math.max(1, ...swings.flatMap((x) => [Math.abs(x.lo), Math.abs(x.hi)]));
	const flat = grid?.grid.flat().filter((x): x is number => x !== null) ?? [];
	const lo = Math.min(...flat);
	const hi = Math.max(...flat);
	return (
		<Dialog
			title="Sensitivity"
			sub={`One-way (tornado) and two-way (grid) on FY EBITDA, ${month(periods[0])}–${month(periods[periods.length - 1])}; deterministic and reproducible.`}
			onClose={onClose}
		>
			<div className={w.row}>
				<label className={s.field}>
					<span>Shock ± %</span>
					<input
						className={w.input}
						type="number"
						value={pctv}
						min={1}
						max={50}
						onChange={(e) => setPct(Number(e.target.value))}
					/>
				</label>
				<button type="button" className={w.primary} onClick={run}>
					Run one-way
				</button>
			</div>
			{err ? <p className={w.error}>{err}</p> : null}
			{res ? (
				<Section title={`Tornado · EBITDA vs baseline ${fmtMoney(base, money)}`}>
					<div className={s.bars}>
						{swings.map((x) => (
							<div key={x.id} className={s.barRow}>
								<span>{x.id.replace(/_/g, ' ')}</span>
								<div className={s.barTrack}>
									<span
										className={s.barMid}
										style={{ insetInlineStart: '50%' }}
									/>
									<span
										className={x.lo < 0 ? s.barNeg : s.barPos}
										style={{
											insetInlineStart: `${50 - (Math.max(0, -Math.min(x.lo, x.hi)) / span) * 50}%`,
											width: `${(Math.abs(Math.min(x.lo, x.hi, 0)) / span) * 50}%`,
										}}
									/>
									<span
										className={s.barPos}
										style={{
											insetInlineStart: '50%',
											width: `${(Math.max(x.lo, x.hi, 0) / span) * 50}%`,
										}}
									/>
								</div>
								<span className={s.mono}>
									{fmtMoney(x.lo, money, { sign: true })} /{' '}
									{fmtMoney(x.hi, money, { sign: true })}
								</span>
							</div>
						))}
					</div>
					{swings.some((x) => Math.abs(x.lo) < 0.5 && Math.abs(x.hi) < 0.5) ? (
						<p className={w.small}>
							No EBITDA effect:{' '}
							{swings
								.filter((x) => Math.abs(x.lo) < 0.5 && Math.abs(x.hi) < 0.5)
								.map((x) => x.id.replace(/_/g, ' '))
								.join(', ')}
							. Working-capital days and repayments move cash, not EBITDA, and a ± %
							shock of a driver whose value is 0 changes nothing — preview an absolute
							change instead.
						</p>
					) : null}
				</Section>
			) : null}
			<div className={w.row}>
				<select
					className={w.select}
					value={d1}
					onChange={(e) => setD1(e.target.value)}
					aria-label="First driver"
				>
					{drivers.map((x) => (
						<option key={x}>{x}</option>
					))}
				</select>
				<select
					className={w.select}
					value={d2}
					onChange={(e) => setD2(e.target.value)}
					aria-label="Second driver"
				>
					{drivers.map((x) => (
						<option key={x}>{x}</option>
					))}
				</select>
				<button type="button" className={w.ghost} onClick={runGrid} disabled={d1 === d2}>
					Run two-way grid
				</button>
			</div>
			{grid ? (
				<Section title={`FY EBITDA · ${grid.d1} (rows) × ${grid.d2} (columns), % change`}>
					<div
						className={s.heat}
						style={{
							gridTemplateColumns: `auto repeat(${grid.steps2.length}, minmax(0, 1fr))`,
						}}
					>
						<span />
						{grid.steps2.map((c) => (
							<span key={c} className={s.heatCell}>
								{c > 0 ? '+' : ''}
								{c}%
							</span>
						))}
						{grid.grid.map((row, i) => (
							<div key={grid.steps1[i]} style={{ display: 'contents' }}>
								<span className={s.heatCell}>
									{grid.steps1[i] > 0 ? '+' : ''}
									{grid.steps1[i]}%
								</span>
								{row.map((val, j) => (
									<span
										key={j}
										className={s.heatCell}
										style={{
											background: `color-mix(in srgb, var(--ff-accent) ${val === null || hi === lo ? 0 : Math.round(((val - lo) / (hi - lo)) * 45)}%, var(--ff-surface))`,
										}}
									>
										{fmtMoney(val, money)}
									</span>
								))}
							</div>
						))}
					</div>
				</Section>
			) : null}
		</Dialog>
	);
}

function Compare({
	scenarios,
	money,
	onClose,
}: {
	scenarios: Saved[];
	money: Money;
	onClose: () => void;
}) {
	const [res, setRes] = useState<{
		ranking: {
			scenario_id?: string;
			name: string;
			feasible: boolean;
			objective_value: number | null;
			kpis: Record<string, number | null>;
			reasons?: string[];
			infeasible_reasons?: string[];
		}[];
	} | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const [objective, setObjective] = useState('ebitda');
	const run = async () => {
		try {
			setRes(
				await post('/fpa/scenarios/compare', {
					scenario_ids: scenarios.map((x) => x.id),
					objective,
				}),
			);
		} catch (e) {
			setErr(e instanceof FpaError ? e.message : String(e));
		}
	};
	return (
		<Dialog
			title="Compare scenarios"
			sub="Ranked by the objective; infeasible scenarios are flagged and ranked after feasible ones."
			onClose={onClose}
		>
			<div className={w.row}>
				<select
					className={w.select}
					value={objective}
					onChange={(e) => setObjective(e.target.value)}
					aria-label="Objective"
				>
					<option value="ebitda">FY EBITDA</option>
					<option value="net_profit">FY net profit</option>
					<option value="closing_cash">Closing cash</option>
				</select>
				<button type="button" className={w.primary} onClick={run}>
					Compare
				</button>
			</div>
			{err ? <p className={w.error}>{err}</p> : null}
			{res ? (
				<div className={s.scroll}>
					<table className={s.table}>
						<thead>
							<tr>
								<th>Scenario</th>
								<th>Revenue</th>
								<th>EBITDA</th>
								<th>Closing cash</th>
								<th>Lowest cash</th>
								<th>Feasible</th>
							</tr>
						</thead>
						<tbody>
							{res.ranking.map((r) => (
								<tr key={r.scenario_id ?? r.name}>
									<td>{r.name}</td>
									<td>{fmtMoney(r.kpis.revenue_fy, money)}</td>
									<td>{fmtMoney(r.kpis.ebitda_fy, money)}</td>
									<td>{fmtMoney(r.kpis.closing_cash_end, money)}</td>
									<td>{fmtMoney(r.kpis.min_closing_cash, money)}</td>
									<td
										title={(r.infeasible_reasons ?? r.reasons ?? []).join('; ')}
									>
										<Status value={r.feasible ? 'Feasible' : 'Infeasible'} />
									</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
			) : null}
		</Dialog>
	);
}

type McOut = {
	kpis?: Record<string, { p5: number; p50: number; p95: number; mean: number; sem: number }>;
	prob_cash_floor_breach?: number;
	breach_count?: number;
	seed: number;
	iterations: number;
	convergence?: { sem: Record<string, number> };
	result_hash?: string;
};

function MonteCarlo({
	drivers,
	periods,
	money,
	onClose,
}: {
	drivers: string[];
	periods: string[];
	money: Money;
	onClose: () => void;
}) {
	const usable = drivers.filter((d) =>
		['volume', 'price', 'revenue', 'cogs_pct', 'dso_days'].includes(d),
	);
	const [sd, setSd] = useState<Record<string, number>>(
		Object.fromEntries(usable.map((d) => [d, d === 'dso_days' ? 3 : 5])),
	);
	const [iters, setIters] = useState(1000);
	const [seed, setSeed] = useState(20261112);
	const [res, setRes] = useState<McOut | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const run = async () => {
		setBusy(true);
		setErr(null);
		const dists = Object.fromEntries(
			Object.entries(sd)
				.filter(([, v]) => v > 0)
				.map(([d, v]) => [
					d,
					d.endsWith('_days')
						? {
								kind: 'normal',
								mean: 0,
								sd: v,
								applies: 'abs_change',
								period_from: periods[0],
							}
						: {
								kind: 'normal',
								mean: 0,
								sd: v,
								applies: 'pct_change',
								period_from: periods[0],
							},
				]),
		);
		try {
			setRes(
				await post<McOut>('/fpa/scenarios/montecarlo', { dists, iterations: iters, seed }),
			);
		} catch (e) {
			setErr(e instanceof FpaError ? e.message : String(e));
		} finally {
			setBusy(false);
		}
	};
	return (
		<Dialog
			title="Monte Carlo"
			sub="Only the distributions you set here are simulated (no correlations unless set); same seed and set-up give the same result."
			onClose={onClose}
		>
			<div className={s.formGrid}>
				{usable.map((d) => (
					<label key={d} className={s.field}>
						<span>
							{d} · standard deviation ({d.endsWith('_days') ? 'days' : '%'})
						</span>
						<input
							className={w.input}
							type="number"
							min={0}
							value={sd[d]}
							onChange={(e) => setSd({ ...sd, [d]: Number(e.target.value) })}
						/>
					</label>
				))}
				<label className={s.field}>
					<span>Iterations</span>
					<input
						className={w.input}
						type="number"
						min={100}
						max={20000}
						value={iters}
						onChange={(e) => setIters(Number(e.target.value))}
					/>
				</label>
				<label className={s.field}>
					<span>Seed</span>
					<input
						className={w.input}
						type="number"
						min={0}
						value={seed}
						onChange={(e) => setSeed(Number(e.target.value))}
					/>
				</label>
			</div>
			<button type="button" className={w.primary} onClick={run} disabled={busy}>
				{busy ? 'Simulating…' : 'Run simulation'}
			</button>
			{err ? <p className={w.error}>{err}</p> : null}
			{res?.kpis ? (
				<>
					<div className={s.scroll}>
						<table className={s.table}>
							<thead>
								<tr>
									<th>KPI</th>
									<th>P5</th>
									<th>P50</th>
									<th>P95</th>
									<th>Std. error of mean</th>
								</tr>
							</thead>
							<tbody>
								{Object.entries(res.kpis).map(([k, x]) => (
									<tr key={k}>
										<td>{k.replace(/_/g, ' ')}</td>
										<td>{fmtMoney(x.p5, money)}</td>
										<td>{fmtMoney(x.p50, money)}</td>
										<td>{fmtMoney(x.p95, money)}</td>
										<td className={s.dim}>
											{fmtMoney(
												res.convergence?.sem?.[k] ?? x.sem ?? null,
												money,
											)}
										</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
					<p className={w.muted}>
						Probability that cash falls below the minimum in some month:{' '}
						<b>{pct(res.prob_cash_floor_breach ?? null, 1, true)}</b> (
						{res.breach_count ?? 0} of {res.iterations} runs) · seed {res.seed} · result{' '}
						{String(res.result_hash ?? '').slice(0, 10)}
					</p>
				</>
			) : null}
		</Dialog>
	);
}

type OptOut = {
	solution_status: string;
	values?: Record<string, unknown>;
	objective_value?: number | null;
	explanation?: string | string[];
	solver?: string;
	run_id?: string;
};

function Optimise({ money, onClose }: { money: Money; onClose: () => void }) {
	const [res, setRes] = useState<OptOut | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const [cap, setCap] = useState<string>('');
	const run = async () => {
		setErr(null);
		try {
			setRes(
				await post<OptOut>('/fpa/scenarios/optimize', {
					problem: {
						objective: 'min_intervention',
						variables: { capex_deferral: true, opex_cut: true },
						constraints: {
							cash_floor: true,
							...(cap ? { max_facility: Number(cap) } : {}),
						},
					},
				}),
			);
		} catch (e) {
			setErr(e instanceof FpaError ? e.message : String(e));
		}
	};
	return (
		<Dialog
			title="Constraints & decision review"
			sub="Keep every entity at or above its minimum cash with the least capex deferral and discretionary opex cut; the constraint is never relaxed."
			onClose={onClose}
		>
			<label className={s.field}>
				<span>Maximum facility use (optional, currency units)</span>
				<input
					className={w.input}
					value={cap}
					onChange={(e) => setCap(e.target.value)}
					inputMode="decimal"
				/>
			</label>
			<button type="button" className={w.primary} onClick={run}>
				Solve
			</button>
			{err ? <p className={w.error}>{err}</p> : null}
			{res ? (
				<Section title="Result">
					<p>
						<Status value={res.solution_status} />{' '}
						{res.objective_value !== undefined && res.objective_value !== null
							? `· total intervention ${fmtMoney(res.objective_value, money)}`
							: ''}
					</p>
					<p className={w.muted}>
						{Array.isArray(res.explanation)
							? res.explanation.join(' ')
							: res.explanation}
					</p>
					<p className={s.mono}>
						{res.solver} · run {String(res.run_id ?? '').slice(0, 12)}
					</p>
					<p className={w.small}>
						A proposal for a decision in a workspace; nothing is changed in the ERP or
						the plan.
					</p>
				</Section>
			) : null}
		</Dialog>
	);
}
