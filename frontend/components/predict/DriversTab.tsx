'use client';

/* The Drivers tab of a forecast: three cards on one stored explanation of this forecast run (the same run, model
   version and data snapshot), calculated once after the run (predict/explain.py) and read here — nothing is
   recalculated in the browser.

   01 What drives this forecast? — the inputs ranked by their average influence over the forecast months, with how much
      they push up and how much down; click one for its details.
   02 How drivers change over time — per month, how much each input pushed the value up or down (diverging stacked
      bars), the months the model has seen and the forecast months on one timeline; click a forecast month to explain it.
   03 Why this forecast? — a slider over the forecast months; for the chosen month the forecast, its change against the
      latest actual and its interval, and a waterfall from the baseline through each input to the forecast, which adds
      up exactly. Click an input for its details.

   Statistical models have no business drivers: their split is the series' own level, season and the model's
   adjustment, labelled as such. */

import { useEffect, useMemo, useRef, useState } from 'react';
import { fmt, monthYear } from '@/components/packs/charts';
import { api } from '@/lib/predict/api';
import s from './drivers.module.css';
import { plainError } from '@/lib/failText';

type Kind = 'business' | 'history' | 'component';
type Driver = {
	id: number;
	key: string;
	name: string;
	kind: Kind;
	source_table: string | null;
	source_column: string | null;
	ontology_reference: string | null;
	description: string | null;
	unit: string | null;
	projection: string | null;
	history: { period: string; value: number }[];
	relationship: { correlation?: number; slope?: number; n?: number; text?: string };
	mean_absolute?: number;
	mean_signed?: number;
	mean_positive?: number;
	mean_negative?: number;
	importance_rank?: number;
};
type Period = {
	period: string;
	kind: 'history' | 'forecast';
	step: number | null;
	baseline: number;
	value: number;
	actual: number | null;
	lower_80: number | null;
	upper_80: number | null;
	reconciles: boolean;
	method: string;
	contributions: Record<string, number>;
	values: Record<string, { value: number; type: 'actual' | 'projected' }>;
};
type Explanation = {
	status: 'queued' | 'running' | 'ready' | 'failed' | 'unavailable';
	error?: string | null;
	forecast_run_id: number;
	model_version?: string;
	engine?: string;
	data_version?: string;
	method?: string;
	kind?: 'shap' | 'components' | 'change';
	unit?: string | null;
	baseline_label?: string;
	note?: string;
	last_actual?: { period: string; value: number };
	drivers?: Driver[];
	periods?: Period[];
};

const COLORS = ['var(--ff-accent)', '#e0761f', '#0b6bcb', '#168a4c', '#b42318', '#8a6d00', '#7a5af8', 'var(--ff-ink-series)', '#0e7490', '#c026d3'];
const KIND: Record<Kind, string> = { business: 'Business driver', history: 'Own history', component: 'Time-series component' };

export function DriversTab({
	runId,
	month,
	onMonth,
}: {
	runId: number;
	/** the forecast month chosen (kept by the forecast card while switching tabs) */
	month: string | null;
	onMonth: (m: string) => void;
}) {
	const [x, setX] = useState<Explanation | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const [open, setOpen] = useState<number | null>(null);
	useEffect(() => {
		let live = true;
		let timer: ReturnType<typeof setTimeout> | undefined;
		const read = () =>
			api<Explanation>(`/api/predict/insights/runs/${runId}/explanation`)
				.then((d) => {
					if (!live) return;
					setX(d);
					if (d.status === 'queued' || d.status === 'running') timer = setTimeout(read, 4000);
				})
				.catch((e: Error) => live && setErr(plainError(e)));
		void read();
		return () => {
			live = false;
			if (timer) clearTimeout(timer);
		};
	}, [runId]);

	const drivers = useMemo(() => x?.drivers ?? [], [x]);
	const color = useMemo(() => {
		const order = [...drivers].sort((a, b) => (a.importance_rank ?? 99) - (b.importance_rank ?? 99));
		return Object.fromEntries(order.map((d, i) => [String(d.id), COLORS[i % COLORS.length]]));
	}, [drivers]);
	if (err) return <p className={s.state}>The explanation could not be read: {err}</p>;
	if (!x) return <p className={s.state}>Reading the explanation of this forecast…</p>;
	if (x.status === 'queued' || x.status === 'running')
		return (
			<p className={s.state} role="status">
				<span className={s.pulse} /> Calculating the explanation of this forecast run (it is stored once ready)…
			</p>
		);
	if (x.status !== 'ready')
		return (
			<p className={s.state} role="alert">
				No explanation for this forecast run{x.error ? `: ${x.error}` : '.'}
			</p>
		);
	const periods = x.periods ?? [];
	const fcs = periods.filter((p) => p.kind === 'forecast');
	const sel = fcs.find((p) => p.period === month) ?? fcs[fcs.length - 1];
	const unit = x.unit ?? '';
	const detail = drivers.find((d) => d.id === open) ?? null;
	return (
		<div className={s.stack}>
			<p className={s.meta}>
				{x.model_version} · {x.method} · data {x.data_version}
			</p>
			<Overall drivers={drivers} unit={unit} color={color} onOpen={setOpen} open={open} kind={x.kind} />
			<Months
				periods={periods}
				drivers={drivers}
				unit={unit}
				color={color}
				selected={sel?.period ?? null}
				onSelect={onMonth}
			/>
			{sel && (
				<WhyCard
					x={x}
					fcs={fcs}
					sel={sel}
					drivers={drivers}
					unit={unit}
					color={color}
					onSelect={onMonth}
					onOpen={setOpen}
				/>
			)}
			{detail && (
				<DriverDetail d={detail} sel={sel} periods={periods} unit={unit} color={color[String(detail.id)]} onClose={() => setOpen(null)} />
			)}
		</div>
	);
}

const cap = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);
const num = (v: number) => fmt(v, Math.abs(v) >= 100 ? 'number' : 'number2');
const withUnit = (v: number, unit: string) => `${num(v)}${unit ? ` ${unit}` : ''}`;
const signed = (v: number, unit: string) => `${v >= 0 ? '+' : '−'}${withUnit(Math.abs(v), unit)}`;

// ------------------------------------------------------------------------------------------------ 01

function Overall({
	drivers,
	unit,
	color,
	onOpen,
	open,
	kind,
}: {
	drivers: Driver[];
	unit: string;
	color: Record<string, string>;
	onOpen: (id: number) => void;
	open: number | null;
	kind?: string;
}) {
	const ranked = drivers.filter((d) => d.importance_rank).sort((a, b) => (a.importance_rank ?? 0) - (b.importance_rank ?? 0));
	const max = Math.max(1e-9, ...ranked.map((d) => Math.max(d.mean_positive ?? 0, -(d.mean_negative ?? 0))));
	return (
		<section className={s.card} aria-label="What drives this forecast?">
			<header className={s.head}>
				<span className={s.num}>01</span>
				<div>
					<h3>What drives this forecast?</h3>
					<p>
						{kind === 'shap'
							? 'Which inputs have the greatest influence over the forecast months, and in which direction.'
							: 'This model uses no business drivers: the forecast splits into the series’ own level, season and the model’s adjustment.'}
					</p>
				</div>
			</header>
			<ul className={s.rank} aria-label="Drivers by influence">
				{ranked.map((d) => (
					<li key={d.id}>
						<button type="button" className={open === d.id ? s.rowOn : s.row} onClick={() => onOpen(d.id)} aria-pressed={open === d.id}>
							<span className={s.rowName}>
								<i className={s.sw} style={{ background: color[String(d.id)] }} />
								<span>{cap(d.name)}</span>
								<small className={s.kind}>{KIND[d.kind]}</small>
							</span>
							<span className={s.diverge} aria-hidden>
								<span className={s.negSide}>
									<i style={{ width: `${(-(d.mean_negative ?? 0) / max) * 100}%`, background: color[String(d.id)] }} />
								</span>
								<span className={s.posSide}>
									<i style={{ width: `${((d.mean_positive ?? 0) / max) * 100}%`, background: color[String(d.id)] }} />
								</span>
							</span>
							<span className={s.rowVal}>
								{withUnit(d.mean_absolute ?? 0, unit)}
								<small>{(d.mean_signed ?? 0) >= 0 ? '▲ raises on average' : '▼ lowers on average'}</small>
							</span>
						</button>
					</li>
				))}
			</ul>
			<p className={s.foot}>
				Bar: the average push down (left) and up (right) per forecast month; figure: the average size of its effect. Click a
				driver for its details.
			</p>
		</section>
	);
}

// ------------------------------------------------------------------------------------------------ 02

function Months({
	periods,
	drivers,
	unit,
	color,
	selected,
	onSelect,
}: {
	periods: Period[];
	drivers: Driver[];
	unit: string;
	color: Record<string, string>;
	selected: string | null;
	onSelect: (m: string) => void;
}) {
	const [hidden, setHidden] = useState<string[]>([]);
	const [tip, setTip] = useState<number | null>(null);
	// the timeline opens at its end, where the forecast months are
	const box = useRef<HTMLDivElement>(null);
	useEffect(() => {
		if (box.current) box.current.scrollLeft = box.current.scrollWidth;
	}, [periods.length]);
	const legend = [...drivers].sort((a, b) => (a.importance_rank ?? 99) - (b.importance_rank ?? 99));
	const ids = drivers.map((d) => String(d.id)).filter((i) => !hidden.includes(i));
	const sums = periods.map((p) => {
		let pos = 0;
		let neg = 0;
		for (const i of ids) {
			const v = p.contributions[i] ?? 0;
			if (v >= 0) pos += v;
			else neg += v;
		}
		return { pos, neg };
	});
	const max = Math.max(1e-9, ...sums.map((v) => Math.max(v.pos, -v.neg)));
	const bw = 26;
	const P = { l: 54, r: 10, t: 14, b: 26 };
	const W = Math.max(720, P.l + P.r + periods.length * bw);
	const H = 230;
	const y0 = P.t + (H - P.t - P.b) / 2;
	const sc = (v: number) => (v / max) * ((H - P.t - P.b) / 2);
	const firstFc = periods.findIndex((p) => p.kind === 'forecast');
	const t = tip !== null ? periods[tip] : null;
	const name = (id: string) => cap(drivers.find((d) => String(d.id) === id)?.name ?? id);
	return (
		<section className={s.card} aria-label="How drivers change over time">
			<header className={s.head}>
				<span className={s.num}>02</span>
				<div>
					<h3>How drivers change over time</h3>
					<p>How each input pushed every month up or down, for the months the model has seen and the forecast months.</p>
				</div>
			</header>
			<div className={s.scroll} ref={box}>
				<svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img" aria-label="Drivers per month" onMouseLeave={() => setTip(null)}>
					<line x1={P.l} x2={W - P.r} y1={y0} y2={y0} stroke="var(--ff-chart-axis)" />
					<text x={P.l - 6} y={P.t + 8} fontSize="10" textAnchor="end" fill="var(--ff-chart-label)">
						+{num(max)}
					</text>
					<text x={P.l - 6} y={H - P.b} fontSize="10" textAnchor="end" fill="var(--ff-chart-label)">
						−{num(max)}
					</text>
					{firstFc >= 0 && (
						<>
							<rect x={P.l + firstFc * bw} y={P.t} width={(periods.length - firstFc) * bw} height={H - P.t - P.b} fill="var(--ff-accent)" opacity={0.06} />
							<text x={P.l + firstFc * bw + 4} y={P.t + 9} fontSize="10" fill="var(--ff-accent-text)">
								forecast
							</text>
						</>
					)}
					{periods.map((p, i) => {
						let up = y0;
						let down = y0;
						const isSel = p.period === selected;
						return (
							<g
								key={p.period}
								onMouseEnter={() => setTip(i)}
								onClick={() => p.kind === 'forecast' && onSelect(p.period)}
								style={{ cursor: p.kind === 'forecast' ? 'pointer' : 'default' }}
								role={p.kind === 'forecast' ? 'button' : undefined}
								aria-label={p.kind === 'forecast' ? `Explain ${monthYear(p.period)}` : undefined}
							>
								<rect x={P.l + i * bw} y={P.t} width={bw} height={H - P.t - P.b} fill="transparent" />
								{ids.map((id) => {
									const v = p.contributions[id] ?? 0;
									const hgt = Math.abs(sc(v));
									if (!hgt) return null;
									const yy = v >= 0 ? (up -= hgt) : down;
									if (v < 0) down += hgt;
									return (
										<rect
											key={id}
											x={P.l + i * bw + 4}
											y={yy}
											width={bw - 8}
											height={Math.max(0.5, hgt)}
											fill={color[id]}
											opacity={p.kind === 'forecast' ? 1 : 0.55}
										/>
									);
								})}
								{isSel && (
									<rect x={P.l + i * bw + 1} y={P.t} width={bw - 2} height={H - P.t - P.b} fill="none" stroke="var(--ff-fg)" strokeDasharray="3 2" />
								)}
								{(i === periods.length - 1 ||
									((i === 0 || i === firstFc || i % 4 === 0) && periods.length - 1 - i >= 3)) && (
									<text x={P.l + i * bw + bw / 2} y={H - 8} fontSize="9.5" textAnchor="middle" fill="var(--ff-chart-label)">
										{monthYear(p.period)}
									</text>
								)}
							</g>
						);
					})}
				</svg>
				{t && (
					<div className={s.tip} style={{ left: Math.min(P.l + (tip ?? 0) * bw + bw, W - 230) }} role="status">
						<b>
							{monthYear(t.period)} · {t.kind === 'forecast' ? `forecast, month ${t.step}` : 'seen by the model'}
						</b>
						{ids
							.filter((id) => Math.abs(t.contributions[id] ?? 0) > 0)
							.sort((a, b) => Math.abs(t.contributions[b] ?? 0) - Math.abs(t.contributions[a] ?? 0))
							.map((id) => (
								<span key={id}>
									<i className={s.sw} style={{ background: color[id] }} />
									{name(id)}: {signed(t.contributions[id] ?? 0, unit)}
								</span>
							))}
						<span>
							{t.kind === 'forecast' ? 'Forecast' : 'Model value'} {withUnit(t.value, unit)}
							{t.actual !== null ? ` · actual ${withUnit(t.actual, unit)}` : ''}
						</span>
					</div>
				)}
			</div>
			<div className={s.legend} role="group" aria-label="Show or hide drivers">
				{legend.map((d) => (
					<button
						key={d.id}
						type="button"
						className={s.legendBtn}
						aria-pressed={!hidden.includes(String(d.id))}
						onClick={() => setHidden((h) => (h.includes(String(d.id)) ? h.filter((v) => v !== String(d.id)) : [...h, String(d.id)]))}
						style={{ opacity: hidden.includes(String(d.id)) ? 0.4 : 1 }}
					>
						<i className={s.sw} style={{ background: color[String(d.id)] }} />
						{cap(d.name)}
					</button>
				))}
			</div>
			<p className={s.foot}>
				Faded: months the model has seen, explained by its one-month-ahead model. Solid: forecast months, each explained by its
				own model out of sample. Click a forecast month to explain it below.
			</p>
		</section>
	);
}

// ------------------------------------------------------------------------------------------------ 03

function WhyCard({
	x,
	fcs,
	sel,
	drivers,
	unit,
	color,
	onSelect,
	onOpen,
}: {
	x: Explanation;
	fcs: Period[];
	sel: Period;
	drivers: Driver[];
	unit: string;
	color: Record<string, string>;
	onSelect: (m: string) => void;
	onOpen: (id: number) => void;
}) {
	const idx = fcs.findIndex((p) => p.period === sel.period);
	const steps = Object.entries(sel.contributions)
		.map(([id, v]) => ({ id, v, d: drivers.find((d) => String(d.id) === id)! }))
		.filter((r) => r.d)
		.sort((a, b) => Math.abs(b.v) - Math.abs(a.v));
	const total = steps.reduce((a, r) => a + r.v, 0);
	const last = x.last_actual?.value ?? null;
	// each step's start and end on the way from the baseline to the forecast
	const placed = steps.reduce<{ id: string; v: number; d: Driver; from: number; to: number }[]>((out, r) => {
		const from = out.length ? out[out.length - 1].to : sel.baseline;
		return [...out, { ...r, from, to: from + r.v }];
	}, []);
	const marks = [sel.baseline, ...placed.map((r) => r.to)];
	const lo = Math.min(...marks, sel.value);
	const hi = Math.max(...marks, sel.value);
	const span = hi - lo || 1;
	const pos = (v: number) => ((v - lo) / span) * 100;
	const baselineIsLast = x.baseline_label === 'Last actual';
	return (
		<section className={s.card} aria-label="Why this forecast?">
			<header className={s.head}>
				<span className={s.num}>03</span>
				<div>
					<h3>Why this forecast?</h3>
					<p>What made the forecast for one month. Move the slider to another forecast month.</p>
				</div>
			</header>
			<div className={s.slider}>
				<input
					type="range"
					min={0}
					max={Math.max(0, fcs.length - 1)}
					step={1}
					value={Math.max(0, idx)}
					onChange={(e) => onSelect(fcs[Number(e.target.value)].period)}
					aria-label="Forecast month"
					aria-valuetext={monthYear(sel.period)}
				/>
				<div className={s.ticks}>
					{fcs.map((p) => (
						<button key={p.period} type="button" className={p.period === sel.period ? s.tickOn : s.tick} onClick={() => onSelect(p.period)}>
							{monthYear(p.period)}
						</button>
					))}
				</div>
			</div>
			<div className={s.figures}>
				<div>
					<small>Forecast · {monthYear(sel.period)}</small>
					<b>{withUnit(sel.value, unit)}</b>
				</div>
				{last !== null && (
					<div>
						<small>Against the latest actual ({monthYear(x.last_actual!.period)})</small>
						<b>{signed(sel.value - last, unit)}</b>
						<span>{last ? `${(((sel.value - last) / Math.abs(last)) * 100).toFixed(1)}%` : ''}</span>
					</div>
				)}
				{sel.lower_80 !== null && sel.upper_80 !== null && (
					<div>
						<small>80% interval</small>
						<b>
							{num(sel.lower_80)} – {num(sel.upper_80)}
						</b>
					</div>
				)}
			</div>
			<ol className={s.fall} aria-label={`From the baseline to the forecast for ${monthYear(sel.period)}`}>
				<li className={s.fallRow}>
					<span className={s.fallName}>
						{x.baseline_label}
						{!baselineIsLast && last !== null && <small>the latest actual was {withUnit(last, unit)}</small>}
					</span>
					<span className={s.fallTrack}>
						<i className={s.fallMark} style={{ left: `calc(${pos(sel.baseline)}% - 2px)` }} />
					</span>
					<span className={s.fallVal}>{withUnit(sel.baseline, unit)}</span>
				</li>
				{placed.map((r) => {
					const a = Math.min(r.from, r.to);
					return (
						<li key={r.id} className={s.fallRow}>
							<button type="button" className={s.fallName} onClick={() => onOpen(r.d.id)}>
								<i className={s.sw} style={{ background: color[r.id] }} />
								{cap(r.d.name)}
								<small>{KIND[r.d.kind]}</small>
							</button>
							<span className={s.fallTrack}>
								<i
									style={{
										left: `${pos(a)}%`,
										width: `${Math.max(0.6, (Math.abs(r.v) / span) * 100)}%`,
										background: r.v >= 0 ? 'var(--ff-ok-fill)' : 'var(--ff-bad-fill)',
									}}
								/>
							</span>
							<span className={s.fallVal} style={{ color: r.v >= 0 ? 'var(--ff-ok-text)' : 'var(--ff-bad-text)' }}>
								{signed(r.v, unit)}
							</span>
						</li>
					);
				})}
				<li className={s.fallRow}>
					<span className={s.fallName}>
						<b>Forecast</b>
					</span>
					<span className={s.fallTrack}>
						<i className={s.fallMark} style={{ left: `calc(${pos(sel.value)}% - 2px)`, background: 'var(--ff-accent)' }} />
					</span>
					<span className={s.fallVal}>
						<b>{withUnit(sel.value, unit)}</b>
					</span>
				</li>
			</ol>
			<p className={s.axis} aria-hidden>
				<span>{withUnit(lo, unit)}</span>
				<span>{withUnit(hi, unit)}</span>
			</p>
			<p className={s.check} role="note">
				{withUnit(sel.baseline, unit)} {total >= 0 ? '+' : '−'} {withUnit(Math.abs(total), unit)} = {withUnit(sel.value, unit)}
				{sel.reconciles ? ' · adds up' : ' · does not add up'} · {sel.method}
			</p>
			{x.note && <p className={s.foot}>{x.note}</p>}
		</section>
	);
}

// ------------------------------------------------------------------------------------------------ detail

function DriverDetail({
	d,
	sel,
	periods,
	unit,
	color,
	onClose,
}: {
	d: Driver;
	sel: Period | undefined;
	periods: Period[];
	unit: string;
	color: string;
	onClose: () => void;
}) {
	const id = String(d.id);
	const c = sel?.contributions[id] ?? 0;
	const val = sel?.values[id];
	const series = periods.map((p) => ({ period: p.period, v: p.contributions[id] ?? 0, kind: p.kind }));
	const mx = Math.max(1e-9, ...series.map((p) => Math.abs(p.v)));
	const hist = d.history.slice(-24);
	const hmin = Math.min(...hist.map((h) => h.value));
	const hmax = Math.max(...hist.map((h) => h.value));
	const now = d.history[d.history.length - 1];
	return (
		<section className={s.detail} aria-label={`Driver: ${d.name}`}>
			<header className={s.detailHead}>
				<h4>
					<i className={s.sw} style={{ background: color }} />
					{cap(d.name)} <small className={s.kind}>{KIND[d.kind]}</small>
				</h4>
				<button type="button" className={s.close} onClick={onClose} aria-label="Close the driver details">
					×
				</button>
			</header>
			{d.description && <p>{d.description}</p>}
			<dl className={s.kv}>
				{d.source_table && (
					<>
						<dt>Source</dt>
						<dd>
							{d.source_table}
							{d.source_column ? `.${d.source_column}` : ''}
							{d.ontology_reference ? ` · ${d.ontology_reference}` : ''}
						</dd>
					</>
				)}
				{sel && (
					<>
						<dt>In {monthYear(sel.period)}</dt>
						<dd>
							{c >= 0 ? 'Raised' : 'Lowered'} the forecast by {withUnit(Math.abs(c), unit)}
							{val ? ` · value used ${num(val.value)} (${val.type === 'projected' ? 'projected' : 'known'})` : ''}
						</dd>
					</>
				)}
				{d.kind === 'business' && now && (
					<>
						<dt>Current value</dt>
						<dd>
							{num(now.value)} ({monthYear(now.period)}){d.projection ? ` · projected: ${d.projection}` : ''}
						</dd>
					</>
				)}
				{d.mean_absolute !== undefined && (
					<>
						<dt>Average effect</dt>
						<dd>
							{withUnit(d.mean_absolute, unit)} per forecast month, {(d.mean_signed ?? 0) >= 0 ? 'mostly upward' : 'mostly downward'}
						</dd>
					</>
				)}
				{d.relationship?.text && (
					<>
						<dt>Relationship</dt>
						<dd>{d.relationship.text}</dd>
					</>
				)}
			</dl>
			<div className={s.minis}>
				{hist.length > 1 && (
					<figure>
						<figcaption>Its values, last {hist.length} months</figcaption>
						<svg viewBox="0 0 240 60" width="100%" role="img" aria-label={`${d.name} over time`}>
							<polyline
								fill="none"
								stroke={color}
								strokeWidth="2"
								points={hist
									.map((h, i) => `${(i / (hist.length - 1)) * 236 + 2},${58 - ((h.value - hmin) / (hmax - hmin || 1)) * 54}`)
									.join(' ')}
							/>
						</svg>
					</figure>
				)}
				<figure>
					<figcaption>Its effect per month ({unit || 'forecast units'})</figcaption>
					<svg viewBox={`0 0 ${series.length * 8} 60`} width="100%" role="img" aria-label={`${d.name}: effect per month`}>
						<line x1="0" x2={series.length * 8} y1="30" y2="30" stroke="var(--ff-chart-axis)" />
						{series.map((p, i) => (
							<rect
								key={p.period}
								x={i * 8 + 1}
								y={p.v >= 0 ? 30 - (p.v / mx) * 28 : 30}
								width={6}
								height={Math.max(0.5, (Math.abs(p.v) / mx) * 28)}
								fill={color}
								opacity={p.kind === 'forecast' ? 1 : 0.5}
							/>
						))}
					</svg>
				</figure>
			</div>
		</section>
	);
}
