'use client';

/* The pack charts, drawn from the rows a tile's query returned. Nothing here invents a figure: values are rows; the
   few derived values (a change, a running share, a total) say how they were made on the chart itself. */

import {
	createContext,
	type MouseEvent,
	type ReactNode,
	useContext,
	useEffect,
	useMemo,
	useRef,
	useState,
	useId,
} from 'react';
import { EvidencePopup, asEvidence, type Evidence } from './Evidence';
import styles from './packs.module.css';
import { isOther, missingText, otherLast, rowsForComparison } from './varianceTree';
import { axisLines, isStep, labelDecimals, missingSteps, waterfallBars } from './waterfall';
import { ShapDrivers } from './ShapDrivers';
export { RankedList } from '@/components/charts/RankedList';

export type Row = Record<string, string | number | boolean | null>;
export type Fmt =
	| 'money'
	| 'money2'
	| 'pct'
	| 'pct2'
	| 'number'
	| 'number1'
	| 'number2'
	| 'date'
	| 'text';

// series colours: theme variables with the old palette as fallback (the colour logic is in CLAUDE.md: ink first,
// the accent once, then calm, distinct hues; never a whole chart in the accent)
export const PALETTE = [
	'var(--ff-series-1, var(--ff-accent))',
	'var(--ff-series-2, var(--ff-ink-series))',
	'var(--ff-series-3, #f08fb0)',
	'var(--ff-series-4, #6f9e14)',
	'var(--ff-series-5, #a1a1aa)',
	'var(--ff-series-6, #a9abb2)',
	'var(--ff-series-7, #0e7490)',
	'var(--ff-series-8, #d97706)',
];

/** A forecast engine's readable name (the store keeps its short code, e.g. gbm_lags); one list for every screen. */
const ENGINE_NAMES: Record<string, string> = {
	// plain words for a business reader (screen audit, 20 Nov 2026: no product or library names on business screens)
	gbm_drivers: 'Driver model (prices, volumes, costs)',
	gbm_lags: 'Trend model on past months',
	auto_ets: 'Smoothed trend and season',
	auto_arima: 'Time-series model (ARIMA)',
	auto_theta: 'Trend-line model (Theta)',
	autogluon: 'Combined model (several methods)',
	naive: 'Naive (last value)',
	seasonal_naive: 'Seasonal naive (same month last year)',
};
export const engineName = (e: unknown): string => ENGINE_NAMES[String(e ?? '')] ?? String(e ?? '—');

const num = (v: unknown): number | null =>
	v === null || v === undefined || v === ''
		? null
		: Number.isFinite(Number(v))
			? Number(v)
			: null;

// the money symbol of the dashboard on screen: "$" unless its organisation reports in another currency
let MONEY = '$';
export function setMoneySymbol(symbol: string | null | undefined) {
	MONEY = symbol || '$';
}

export function fmt(v: unknown, f: Fmt = 'number'): string {
	if (f === 'text') return v === null || v === undefined ? '—' : String(v);
	if (f === 'date') return v ? fmtDate(String(v)) : '—';
	const x = num(v);
	if (x === null) return '—';
	const a = Math.abs(x);
	const sign = x < 0 ? '−' : '';
	switch (f) {
		case 'money': {
			if (a >= 1e9) return `${sign}${MONEY}${(a / 1e9).toFixed(2)}B`;
			if (a >= 1e6)
				return `${sign}${MONEY}${a / 1e6 >= 10 ? (a / 1e6).toFixed(1) : (a / 1e6).toFixed(2)}M`;
			if (a >= 1e3) return `${sign}${MONEY}${(a / 1e3).toFixed(1)}K`;
			return `${sign}${MONEY}${a.toFixed(2)}`;
		}
		case 'money2':
			return `${sign}${MONEY}${a.toLocaleString('en', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
		case 'pct':
			return `${sign}${(a * 100).toFixed(1)}%`;
		case 'pct2':
			return `${sign}${(a * 100).toFixed(2)}%`;
		case 'number1':
			return `${sign}${a.toLocaleString('en', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}`;
		case 'number2':
			return `${sign}${a.toLocaleString('en', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
		default:
			return `${sign}${Math.round(a).toLocaleString('en')}`;
	}
}

/** A compact axis label. */
const axis = (v: number, f: Fmt) => {
	if (f === 'money' || f === 'money2') {
		const a = Math.abs(v);
		const s =
			a >= 1e9
				? `${(a / 1e9).toFixed(1)}B`
				: a >= 1e6
					? `${(a / 1e6).toFixed(0)}M`
					: a >= 1e3
						? `${(a / 1e3).toFixed(0)}K`
						: a.toFixed(f === 'money2' ? 0 : 0);
		return `${v < 0 ? '−' : ''}${MONEY}${s}`;
	}
	if (f === 'pct' || f === 'pct2') return `${(v * 100).toFixed(0)}%`;
	const a = Math.abs(v);
	if (a >= 1e6) return `${(v / 1e6).toFixed(1)}M`;
	if (a >= 1e4) return `${(v / 1e3).toFixed(0)}K`;
	return f === 'number2' ? v.toFixed(1) : Math.round(v).toLocaleString('en');
};

/** Nice axis ticks: steps of 1, 2, 2.5 or 5 × a power of ten, covering lo..hi, so no two labels read the same. */
export function niceTicks(lo: number, hi: number, count = 4) {
	if (!(hi > lo)) {
		const d = Math.abs(hi) * 0.1 || 1;
		lo -= d;
		hi += d;
	}
	const raw = (hi - lo) / count;
	const mag = 10 ** Math.floor(Math.log10(raw));
	const n = raw / mag;
	const step = (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * mag;
	const a = Math.floor(lo / step + 1e-9) * step;
	const b = Math.ceil(hi / step - 1e-9) * step;
	const ticks: number[] = [];
	for (let i = 0; a + i * step <= b + step * 1e-6; i++) {
		const t = a + i * step;
		ticks.push(Math.abs(t) < step * 1e-9 ? 0 : t);
	}
	return { ticks, lo: a, hi: b, step };
}

/** Axis labels for a set of nice ticks: one unit for the whole axis (K, M or B, as in the figures) and just enough
 *  decimals that every label is exact and different (0.5M steps read €8.5M, €9M, €9.5M — never €9M twice). */
export function axisLabels(ticks: number[], step: number, f: Fmt): string[] {
	const pct = f === 'pct' || f === 'pct2';
	const money = f === 'money' || f === 'money2';
	const maxAbs = Math.max(...ticks.map((t) => Math.abs(t)), 0);
	const [div, unit] = pct
		? [0.01, '%']
		: maxAbs >= 1e9
			? [1e9, 'B']
			: maxAbs >= 1e6
				? [1e6, 'M']
				: maxAbs >= (money ? 1e3 : 1e4)
					? [1e3, 'K']
					: [1, ''];
	const s = step / div;
	let dec = 0;
	while (dec < 3 && Math.abs(Math.round(s * 10 ** dec) - s * 10 ** dec) > 1e-6) dec++;
	return ticks.map((t) => {
		if (t === 0) return `${money ? MONEY : ''}0${pct ? '%' : ''}`;
		const a = Math.abs(t) / div;
		const body =
			div === 1 && !pct
				? a.toLocaleString('en', { minimumFractionDigits: dec, maximumFractionDigits: dec })
				: a.toFixed(dec);
		return `${t < 0 ? '−' : ''}${money ? MONEY : ''}${body}${unit}`;
	});
}

/** The rendered width of a chart's box, so an SVG can be drawn at 1:1 and its text stays at its own size (11 px)
 *  instead of shrinking with a scaled viewBox on a narrow tile. */
function useBoxWidth(fallback: number) {
	const [el, setEl] = useState<HTMLDivElement | null>(null);
	const [w, setW] = useState(fallback);
	const [h, setH] = useState(0);
	useEffect(() => {
		if (!el || typeof ResizeObserver === 'undefined') return;
		const ro = new ResizeObserver((entries) => {
			const x = Math.round(entries[0]?.contentRect.width ?? 0);
			if (x > 0) setW(x);
			setH(Math.round(entries[0]?.contentRect.height ?? 0));
		});
		ro.observe(el);
		return () => ro.disconnect();
	}, [el]);
	return [setEl, w, h] as const;
}

/** True inside a tile on a fit grid (PackDashboard with `fit`): a chart takes its tile's height instead of a height
 *  from its width, so the dashboard fits the screen without scrolling. */
export const FitContext = createContext(false);
/** True inside a tile's pop-up: the series switches live there, never on the tile itself (owner, 20 Nov 2026). */
export const PopupContext = createContext(false);

/** Opens a dashboard's detail tile (provided by PackDashboard; re-exported by tiles.tsx). */
export const OpenDetail = createContext<((id: string, focus?: string) => void) | null>(null);

/** A month as people read it: Oct 2026. */
export const monthYear = (iso: string) =>
	new Date(`${iso.slice(0, 7)}-01T00:00:00Z`).toLocaleDateString('en-GB', {
		month: 'short',
		year: 'numeric',
		timeZone: 'UTC',
	});

export const fmtDate = (iso: string) =>
	new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString('en-GB', {
		day: 'numeric',
		month: 'short',
		year: 'numeric',
		timeZone: 'UTC',
	});
const fmtMonth = (iso: string, withYear = false) =>
	new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString('en-GB', {
		month: 'short',
		...(withYear ? { year: '2-digit' } : {}),
		timeZone: 'UTC',
	});

/** Change against the previous period, coloured by whether it is good news. */
export function Change({
	value,
	prev,
	f,
	better = 'up',
	dark = false,
}: {
	value: unknown;
	prev: unknown;
	f: Fmt;
	better?: string;
	/** On a dark or coloured background (the analysis pop-up): light colours that stay readable. */
	dark?: boolean;
}) {
	const v = num(value);
	const p = num(prev);
	if (v === null || p === null) return null;
	const pp = f === 'pct' || f === 'pct2';
	const d = v - p;
	const ratio = p !== 0 ? v / p : 0;
	// a percentage of a negative or near-zero base misleads: say the difference, or how many times larger
	const text = pp
		? `${d >= 0 ? '+' : '−'}${Math.abs(d * 100).toFixed(1)} pp`
		: p <= 0 || v < 0
			? `${d >= 0 ? '+' : '−'}${fmt(Math.abs(d), f)}`
			: ratio >= 3
				? `×${ratio.toFixed(1)}`
				: `${d >= 0 ? '+' : '−'}${Math.abs((d / p) * 100).toFixed(1)}%`;
	const flat = Math.abs(d) < 1e-9 || better === 'flat';
	const good = better === 'down' ? d < 0 : d > 0;
	const cls = dark
		? flat
			? styles.flatDark
			: good
				? styles.goodDark
				: styles.badDark
		: flat
			? styles.flat
			: good
				? styles.good
				: styles.bad;
	return <span className={cls}>{text}</span>;
}

function useTip() {
	const [tip, setTip] = useState<{ x: number; y: number; body: ReactNode } | null>(null);
	return {
		tip,
		setTip,
		el: tip ? (
			<div className={styles.tip} style={{ left: tip.x, top: tip.y }}>
				{tip.body}
			</div>
		) : null,
	};
}

export function Legend({ items }: { items: { label: string; color: string; dashed?: boolean }[] }) {
	return (
		<div className={styles.legend}>
			{items.map((i) => (
				<span key={i.label}>
					<i
						className={i.dashed ? styles.legendDash : undefined}
						style={i.dashed ? { borderColor: i.color } : { background: i.color }}
					/>
					{i.label}
				</span>
			))}
		</div>
	);
}

export type LegendItem = { label: string; color: string; dashed?: boolean; band?: boolean };

/** The legend of a chart with several series (owner decision, 19 Nov 2026): above the chart, per series a small glass
 *  box with a thin ink tick, a straight line swatch (a short bar for a range) and the name. Clicking switches the series
 *  off: the tick draws away, the name dims, the chart drops the series. */
export function ToggleLegend({
	items,
	off,
	onToggle,
}: {
	items: LegendItem[];
	off: ReadonlySet<string>;
	onToggle: (label: string) => void;
}) {
	const inPopup = useContext(PopupContext);
	if (!inPopup)
		return (
			<div className={styles.tLegend}>
				{items.map((i) => (
					<span key={i.label} className={styles.tItem}>
						<i
							className={i.band ? styles.tBand : styles.tLine}
							style={
								i.band
									? { background: i.color }
									: {
											borderTopColor: i.color,
											borderTopStyle: i.dashed ? 'dashed' : 'solid',
										}
							}
						/>
						{i.label}
					</span>
				))}
			</div>
		);
	return (
		<div className={styles.tLegend}>
			{items.map((i) => {
				const on = !off.has(i.label);
				return (
					<button
						type="button"
						key={i.label}
						className={styles.tItem}
						aria-pressed={on}
						onClick={() => onToggle(i.label)}
					>
						<span className={styles.tBox} aria-hidden="true">
							<svg viewBox="0 0 14 14">
								<path d="M3.2 7.4 L5.9 10 L10.8 4.2" />
							</svg>
						</span>
						<i
							className={i.band ? styles.tBand : styles.tLine}
							style={
								i.band
									? { background: i.color }
									: {
											borderTopColor: i.color,
											borderTopStyle: i.dashed ? 'dashed' : 'solid',
										}
							}
						/>
						{i.label}
					</button>
				);
			})}
		</div>
	);
}

/** The switched-off series of a chart, by legend label. */
export function useOff(): [ReadonlySet<string>, (label: string) => void] {
	const [off, setOff] = useState<ReadonlySet<string>>(new Set());
	const toggle = (label: string) =>
		setOff((prev) => {
			const next = new Set(prev);
			if (next.has(label)) next.delete(label);
			else next.add(label);
			return next;
		});
	return [off, toggle];
}

// ---------------------------------------------------------------- line

/** A smooth path through points (Catmull-Rom as cubic Béziers, tension 0.5), breaking at gaps: the curves of the
 *  owner's references (18 Nov 2026) instead of straight segments. The curve passes through every value exactly. */
function smoothPath(pts: ([number, number] | null)[]): string {
	let d = '';
	let run: [number, number][] = [];
	const flush = () => {
		if (!run.length) return;
		d += `M${run[0]![0].toFixed(1)},${run[0]![1].toFixed(1)}`;
		for (let i = 0; i < run.length - 1; i++) {
			const p0 = run[i - 1] ?? run[i]!;
			const p1 = run[i]!;
			const p2 = run[i + 1]!;
			const p3 = run[i + 2] ?? p2;
			const c1 = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6];
			const c2 = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6];
			d += `C${c1[0]!.toFixed(1)},${c1[1]!.toFixed(1)} ${c2[0]!.toFixed(1)},${c2[1]!.toFixed(1)} ${p2[0].toFixed(1)},${p2[1].toFixed(1)}`;
		}
		run = [];
	};
	for (const p of pts) {
		if (p === null) flush();
		else run.push(p);
	}
	flush();
	return d;
}

export function LineChart({
	rows,
	f,
	xType = 'month',
	dashed = [],
	order = [],
	target,
	better = 'up',
	colors,
	band,
	split,
	cmpSeries,
	legend = true,
	zero = false,
}: {
	rows: Row[];
	f: Fmt;
	/** the value axis starts at zero (IBCS: no truncated axis that exaggerates a small change) */
	zero?: boolean;
	/** the legend with its ticks above the chart; false where the screen has its own series switches */
	legend?: boolean;
	/** a fixed colour per series name, so a series keeps its colour when others are switched off */
	colors?: Record<string, string>;
	/** two series drawn as one shaded range (e.g. P10 and P90) instead of two lines; `edges` also draws its upper and
	 *  lower bounds as coloured lines named at their end (the up and the down scenario) */
	band?: {
		lo: string;
		hi: string;
		label: string;
		color?: string;
		opacity?: number;
		edges?: { hi: string; lo: string; hiColor: string; loColor: string };
	};
	/** the x of the current month: the plot right of it is tinted and labelled as the forecast */
	split?: string;
	/** the series the marker's gap bubble compares with (default: the first dashed one; '' for no bubble) */
	cmpSeries?: string;
	/** which way is good news for the lead series (the delta bubble's colour) */
	better?: string;
	xType?: 'month' | 'day';
	dashed?: string[];
	/** series names in the order (and colours) to draw them; others follow */
	order?: string[];
	target?: { value: number; label: string } | null;
}) {
	const { setTip, el } = useTip();
	const [boxRef, boxW, boxH] = useBoxWidth(640);
	const fit = useContext(FitContext);
	const uid = useId().replace(/:/g, '');
	const [off, toggle] = useOff();
	// the hovered month: a thin guide across the plot and a dot on each series at that x
	const [hover, setHover] = useState<number | null>(null);
	const { xs, series, bandPts } = useMemo(() => {
		const xs = [...new Set(rows.map((r) => String(r.x)))].sort();
		const seen = [...new Set(rows.map((r) => String(r.series)))].filter(
			(n) => !band || (n !== band.lo && n !== band.hi),
		);
		const names = [
			...order.filter((o) => seen.includes(o)),
			...seen.filter((n) => !order.includes(n)),
		];
		const series = names.map((name, i) => {
			const byX = new Map(
				rows
					.filter((r) => String(r.series) === name)
					.map((r) => [String(r.x), num(r.value)]),
			);
			return {
				name,
				color: colors?.[name] ?? PALETTE[i % PALETTE.length],
				dashed: dashed.some((d) => name.toLowerCase().includes(d.toLowerCase())),
				points: xs.map((x) => byX.get(x) ?? null),
			};
		});
		const pick = (n: string) =>
			new Map(
				rows.filter((r) => String(r.series) === n).map((r) => [String(r.x), num(r.value)]),
			);
		const bandPts = band
			? (() => {
					const a = pick(band.lo);
					const b = pick(band.hi);
					return xs.map((x) => [a.get(x) ?? null, b.get(x) ?? null] as const);
				})()
			: null;
		return { xs, series, bandPts };
	}, [rows, dashed, order, colors, band]);
	if (!xs.length) return <p className={styles.empty}>No rows for this period.</p>;
	// drawn at the box's own width (1 SVG unit = 1 px), so the axis text stays at 11 px on a narrow tile
	const W = Math.max(boxW, 240);
	// on a fit grid the chart fills its tile (less the legend's row); else its height follows its width
	const H =
		fit && boxH > 0
			? Math.max(80, boxH - 44)
			: Math.round(Math.min(240, Math.max(150, W * 0.36)));
	const R = 12;
	const T = 10;
	const B = 26;
	const vals = series.flatMap((s) => s.points.filter((p): p is number => p !== null));
	if (target) vals.push(target.value);
	if (bandPts)
		vals.push(...bandPts.flatMap(([a, b]) => [a, b]).filter((v): v is number => v !== null));
	let lo0 = Math.min(...vals);
	const hi0 = Math.max(...vals);
	if (lo0 > 0 && (zero || lo0 / (hi0 || 1) < 0.5)) lo0 = 0;
	const nice = niceTicks(lo0, hi0, H < 180 ? 3 : 4);
	const { lo, hi, ticks } = nice;
	const tickText = axisLabels(ticks, nice.step, f);
	const L = Math.max(36, Math.max(...tickText.map((t) => t.length)) * 6.6 + 10);
	const X = (i: number) =>
		L + (xs.length === 1 ? (W - L - R) / 2 : (i / (xs.length - 1)) * (W - L - R));
	const Y = (v: number) => T + (1 - (v - lo) / (hi - lo || 1)) * (H - T - B);
	const maxLabels = Math.max(2, Math.floor((W - L - R) / (xType === 'day' ? 56 : 48)));
	const every = Math.max(1, Math.ceil(xs.length / maxLabels));
	const label = (x: string, i: number) =>
		xType === 'day'
			? fmtDate(x).replace(/ \d{4}$/, '')
			: fmtMonth(x, i === 0 || x.slice(5, 7) === '01');
	// the lead series (the first solid one) and its latest point against the first dashed series at that month
	const lead = series.find((x) => !x.dashed) ?? null;
	const leadPts = lead
		? lead.points.flatMap((p, i) => (p === null ? [] : [[X(i), Y(p)] as [number, number]]))
		: [];
	const lastI = lead
		? lead.points
				.map((p, i) => (p === null ? -1 : i))
				.filter((i) => i >= 0)
				.pop()
		: undefined;
	const cmp = series.find(
		(x) =>
			(cmpSeries !== undefined ? x.name === cmpSeries : x.dashed) &&
			lastI !== undefined &&
			x.points[lastI] !== null,
	);
	// a forecast line starts where the actuals end: never drawn over the months that have an actual
	const cutAt = lastI ?? -1;
	const shown = series
		.filter((x) => !off.has(x.name))
		.map((x) =>
			x !== lead && x.dashed && /forecast|estimate/i.test(x.name) && cutAt > 0
				? { ...x, points: x.points.map((p, i) => (i < cutAt ? null : p)) }
				: x,
		);
	const showBand = !!band && !off.has(band.label);
	const showTarget = !!target && !off.has(target.label);
	const splitI = split ? xs.indexOf(split) : -1;
	const bandI = bandPts
		? bandPts.flatMap(([a, b], i) => (a !== null && b !== null ? [i] : []))
		: [];
	const mark =
		lead && lastI !== undefined && !off.has(lead.name)
			? (() => {
					const v = lead.points[lastI] as number;
					const c = cmp ? (cmp.points[lastI] as number) : null;
					const pct = c ? ((v - c) / Math.abs(c)) * 100 : null;
					return {
						x: X(lastI),
						y: Y(v),
						pct,
						// the bubble says what it compares with (screen audit, 20 Nov 2026: "+0.7%" was unexplained)
						vs: cmp?.name ?? '',
						good: pct !== null && (better === 'down' ? pct <= 0 : pct >= 0),
					};
				})()
			: null;
	const bubbleText = (m: { pct: number | null; vs: string }) =>
		`${(m.pct ?? 0) > 0 ? '+' : ''}${(m.pct ?? 0).toFixed(1)}%${m.vs ? ` vs ${m.vs}` : ''}`;
	const bubbleW = (m: { pct: number | null; vs: string }) =>
		Math.max(56, bubbleText(m).length * 6.3 + 14);
	return (
		<div
			className={`${styles.chartWrap} ${styles.tipDown} ${fit ? styles.chartFit : ''}`}
			ref={boxRef}
			onMouseLeave={() => {
				setTip(null);
				setHover(null);
			}}
		>
			{legend && series.length + (target ? 1 : 0) + (band && bandI.length ? 1 : 0) > 1 ? (
				<ToggleLegend
					off={off}
					onToggle={toggle}
					items={[
						...series.map((s) => ({ label: s.name, color: s.color, dashed: s.dashed })),
						...(target
							? [{ label: target.label, color: '#c4113a', dashed: true }]
							: []),
						...(band && bandI.length
							? [
									{
										label: band.label,
										color: band.color ?? 'var(--ff-series-3)',
										band: true,
									},
								]
							: []),
					]}
				/>
			) : null}
			<svg
				viewBox={`0 0 ${W} ${H}`}
				className={`${styles.svg} ${styles.liquid}`}
				role="img"
				aria-label={`Line chart: ${series.map((s) => s.name).join(', ')}`}
			>
				{/* the forecast half: right of the current month, tinted and labelled */}
				{splitI >= 0 ? (
					<g aria-hidden="true">
						<rect
							x={X(splitI)}
							y={T}
							width={Math.max(0, W - R - X(splitI))}
							height={H - T - B}
							fill="var(--ff-title)"
							fillOpacity="0.035"
						/>
						<text
							x={X(splitI) - 8}
							y={T + 12}
							fontSize="10.5"
							textAnchor="end"
							fill="var(--ff-chart-label)"
						>
							Actuals
						</text>
						<text
							x={X(splitI) + 8}
							y={T + 12}
							fontSize="10.5"
							fill="var(--ff-chart-label)"
						>
							Forecast
						</text>
					</g>
				) : null}
				{ticks.map((t, k) => (
					<g key={t}>
						<line
							x1={L}
							x2={W - R}
							y1={Y(t)}
							y2={Y(t)}
							stroke="var(--ff-chart-grid)"
							strokeDasharray="3 5"
						/>
						<text
							x={L - 6}
							y={Y(t) + 4}
							fontSize="11"
							textAnchor="end"
							fill="var(--ff-chart-label)"
						>
							{tickText[k]}
						</text>
					</g>
				))}
				{xs.map((x, i) =>
					i % every === 0 ? (
						<text
							key={x}
							x={X(i)}
							y={H - 8}
							fontSize="11"
							textAnchor="middle"
							fill="var(--ff-chart-label)"
						>
							{label(x, i)}
						</text>
					) : null,
				)}
				{target && showTarget && (
					<line
						x1={L}
						x2={W - R}
						y1={Y(target.value)}
						y2={Y(target.value)}
						stroke="#c4113a"
						strokeDasharray="5 4"
						strokeWidth="1.4"
					/>
				)}
				{/* a soft fill under the lead series, the line itself a smooth curve; the others dashed */}
				<defs>
					<linearGradient id={`lc-fill-${uid}`} x1="0" x2="0" y1="0" y2="1">
						<stop
							offset="0%"
							stopColor={lead?.color ?? 'currentColor'}
							stopOpacity="0.16"
						/>
						<stop
							offset="100%"
							stopColor={lead?.color ?? 'currentColor'}
							stopOpacity="0"
						/>
					</linearGradient>
				</defs>
				{lead && !off.has(lead.name) && leadPts.length > 1 ? (
					<path
						d={`${smoothPath(leadPts)}L${leadPts[leadPts.length - 1]![0].toFixed(1)},${(H - B).toFixed(1)}L${leadPts[0]![0].toFixed(1)},${(H - B).toFixed(1)}Z`}
						fill={`url(#lc-fill-${uid})`}
						stroke="none"
					/>
				) : null}
				{showBand && bandPts && bandI.length > 1 ? (
					<path
						// smooth like the lines (owner, 22 Nov 2026: the jagged band edges were not liked)
						d={`${smoothPath(bandI.map((i) => [X(i), Y(bandPts[i]![1]!)] as [number, number]))}${smoothPath(
							[...bandI]
								.reverse()
								.map((i) => [X(i), Y(bandPts[i]![0]!)] as [number, number]),
						).replace(/^M/, 'L')}Z`}
						fill={band?.color ?? 'var(--ff-series-3)'}
						fillOpacity={band?.opacity ?? 0.18}
						stroke="none"
					/>
				) : null}
				{showBand && band?.edges && bandPts && bandI.length > 1
					? ([1, 0] as const).map((k) => {
							const e = band.edges!;
							const color = k === 1 ? e.hiColor : e.loColor;
							const last = bandI[bandI.length - 1]!;
							const y = Y(bandPts[last]![k]!);
							return (
								<g key={k}>
									<path
										d={smoothPath(
											bandI.map(
												(i) =>
													[X(i), Y(bandPts[i]![k]!)] as [number, number],
											),
										)}
										fill="none"
										stroke={color}
										strokeWidth={1.5}
										strokeLinecap="round"
										strokeLinejoin="round"
									/>
									<text
										x={X(last) - 4}
										y={k === 1 ? y - 6 : y + 13}
										textAnchor="end"
										fontSize={10.5}
										fontWeight={650}
										fill={color}
									>
										{k === 1 ? e.hi : e.lo}
									</text>
								</g>
							);
						})
					: null}
				{shown.map((s) => (
					<path
						key={s.name}
						d={smoothPath(s.points.map((p, i) => (p === null ? null : [X(i), Y(p)])))}
						fill="none"
						stroke={s.color}
						strokeWidth={s.dashed ? 1.6 : 2.4}
						strokeDasharray={s.dashed ? '5 4' : undefined}
						strokeLinecap="round"
						strokeLinejoin="round"
					/>
				))}
				{/* the latest point of the lead series against the first comparison at that month: a drop line, a marker
				    and the gap in a bubble (green when good news) */}
				{mark ? (
					<g pointerEvents="none" aria-hidden="true">
						<line
							x1={mark.x}
							x2={mark.x}
							y1={T + 2}
							y2={mark.y}
							stroke="var(--ff-title)"
							strokeOpacity="0.5"
							strokeDasharray="2 3"
						/>
						<path
							d={`M${mark.x - 5},${T - 4}L${mark.x + 5},${T - 4}L${mark.x},${T + 3}Z`}
							fill="var(--ff-title)"
						/>
						<circle
							cx={mark.x}
							cy={mark.y}
							r="4.2"
							fill="var(--ff-surface, #fff)"
							stroke={lead!.color}
							strokeWidth="2.4"
						/>
						{mark.pct !== null ? (
							<g
								transform={`translate(${Math.min(Math.max(mark.x, L + bubbleW(mark) / 2 + 2), W - R - bubbleW(mark) / 2 - 2)},${Math.max(mark.y - 24, T + 16)})`}
							>
								<title>{`${lead!.name} against ${mark.vs} in the last month with an actual`}</title>
								<rect
									x={-bubbleW(mark) / 2}
									y={-11}
									width={bubbleW(mark)}
									height={22}
									rx={11}
									fill={
										mark.good ? 'rgba(47,179,108,0.18)' : 'rgba(226,72,77,0.16)'
									}
								/>
								<text
									textAnchor="middle"
									y={4}
									fontSize="11"
									fontWeight="650"
									fill={mark.good ? '#1f8a55' : '#c43d2f'}
								>
									{bubbleText(mark)}
								</text>
							</g>
						) : null}
					</g>
				) : null}
				{hover !== null && hover < xs.length && (
					<g pointerEvents="none" aria-hidden="true">
						<line
							x1={X(hover)}
							x2={X(hover)}
							y1={T}
							y2={H - B}
							stroke="var(--ff-ink-series)"
							strokeOpacity="0.28"
							strokeWidth="1"
						/>
						{shown.map((s) =>
							s.points[hover] === null ? null : (
								<circle
									key={s.name}
									cx={X(hover)}
									cy={Y(s.points[hover] as number)}
									r="3.6"
									fill="var(--ff-surface)"
									stroke={s.color}
									strokeWidth="2"
								/>
							),
						)}
					</g>
				)}
				{xs.map((x, i) => (
					<rect
						key={x}
						x={X(i) - (W - L - R) / Math.max(xs.length - 1, 1) / 2}
						y={T}
						width={(W - L - R) / Math.max(xs.length - 1, 1)}
						height={H - T - B}
						fill="transparent"
						onMouseEnter={(e) => {
							const box = (
								e.currentTarget.ownerSVGElement as SVGSVGElement
							).getBoundingClientRect();
							const k = box.width / W;
							setHover(i);
							setTip({
								// follows the hovered month, kept inside the chart near its edges
								x: Math.min(Math.max(X(i) * k, 72), box.width - 72),
								// just under the chart's top, opening downwards (never cut off by the tile above it)
								y: T * k + 6,
								body: (
									<>
										<b>{xType === 'day' ? fmtDate(x) : fmtMonth(x, true)}</b>
										{/* only the series with a value that month: no "Actual: —" in a forecast month */}
										{shown
											.filter(
												(s) =>
													s.points[i] !== null &&
													s.points[i] !== undefined,
											)
											.map((s) => (
												<div key={s.name}>
													{s.name}: {fmt(s.points[i], f)}
												</div>
											))}
										{band &&
										showBand &&
										bandPts?.[i]?.[0] != null &&
										bandPts[i]![1] != null ? (
											<div>
												{band.label}: {fmt(bandPts[i]![0], f)} –{' '}
												{fmt(bandPts[i]![1], f)}
											</div>
										) : null}
									</>
								),
							});
						}}
					/>
				))}
			</svg>
			{el}
		</div>
	);
}

// ---------------------------------------------------------------- horizontal bars (ranking, with the previous period)

export function Bars({
	rows,
	f,
	better = 'up',
	sort,
	prevLabel = 'the previous period',
}: {
	rows: Row[];
	f: Fmt;
	better?: string;
	sort?: string;
	/** what the black tick stands for (the previous period, or e.g. the budget) */
	prevLabel?: string;
}) {
	if (!rows.length) return <p className={styles.empty}>No rows for this period.</p>;
	const list = sort === 'none' || sort === 'asc' ? rows : rows;
	const vals = list
		.flatMap((r) => [num(r.value), num(r.prev)])
		.filter((v): v is number => v !== null);
	const lo = Math.min(0, ...vals);
	const hi = Math.max(0, ...vals);
	const span = hi - lo || 1;
	const pos = (v: number) => ((v - lo) / span) * 100;
	return (
		<div className={`${styles.rows} ${styles.rowsDiverging}`}>
			{list.map((r) => {
				const v = num(r.value) ?? 0;
				const p = num(r.prev);
				const left = pos(Math.min(0, v));
				const width = Math.max(Math.abs(pos(v) - pos(0)), 0.6);
				const good = better === 'down' ? v < 0 : v > 0;
				const tone = v === 0 ? '' : good ? styles.barGood : styles.barBad;
				return (
					<div
						key={String(r.label)}
						className={styles.row}
						title={`${r.label}: ${fmt(v, f)}${p !== null ? ` (${prevLabel.replace(/^the /, '')} ${fmt(p, f)})` : ''}`}
					>
						<span className={styles.rowLabel}>{String(r.label)}</span>
						<span className={styles.track}>
							{lo < 0 && <i className={styles.zero} style={{ left: `${pos(0)}%` }} />}
							<i
								className={`${styles.bar} ${tone}`}
								style={{ left: `${left}%`, width: `${width}%` }}
							/>
							{p !== null && (
								<i
									className={styles.barPrev}
									style={{ left: `calc(${pos(p)}% - 1px)` }}
								/>
							)}
						</span>
						<span
							className={`${styles.rowVal} ${v === 0 ? '' : good ? styles.good : styles.bad}`}
						>
							{/* a sign only where the bars diverge (variances); counts and shares are levels */}
							{v > 0 && lo < 0 ? '+' : ''}
							{fmt(v, f)}
							{p !== null && (
								<small>
									<Change value={v} prev={p} f={f} better={better} />
								</small>
							)}
						</span>
					</div>
				);
			})}
			{list.some((r) => num(r.prev) !== null) && (
				<p className={styles.check}>Black tick: {prevLabel}.</p>
			)}
		</div>
	);
}

// ---------------------------------------------------------------- stacked columns

export function Stacked({ rows, f }: { rows: Row[]; f: Fmt }) {
	const { setTip, el } = useTip();
	const [boxRef, boxW] = useBoxWidth(420);
	const xs = [...new Set(rows.map((r) => String(r.x)))].sort();
	const names = [...new Set(rows.map((r) => String(r.series)))];
	if (!xs.length) return <p className={styles.empty}>No rows for this period.</p>;
	const val = (x: string, s: string) =>
		num(rows.find((r) => String(r.x) === x && String(r.series) === s)?.value) ?? 0;
	const totals = xs.map((x) => names.reduce((a, s) => a + val(x, s), 0));
	const nice = niceTicks(0, Math.max(...totals) || 1, 3);
	const hi = nice.hi;
	const tickText = axisLabels(nice.ticks, nice.step, f);
	// drawn at the box's own width so the labels stay at 11 px
	const W = Math.max(boxW, 240);
	const H = Math.round(Math.min(230, Math.max(150, W * 0.5)));
	const L = Math.max(34, Math.max(...tickText.map((t) => t.length)) * 6.6 + 10);
	const B = 22;
	const T = 8;
	const bw = ((W - L - 8) / xs.length) * 0.66;
	const X = (i: number) => L + ((i + 0.5) * (W - L - 8)) / xs.length;
	const Y = (v: number) => T + (1 - v / hi) * (H - T - B);
	return (
		<div className={styles.chartWrap} ref={boxRef} onMouseLeave={() => setTip(null)}>
			<Legend
				items={names.map((n, i) => ({ label: n, color: PALETTE[i % PALETTE.length] }))}
			/>
			<svg
				viewBox={`0 0 ${W} ${H}`}
				className={styles.svg}
				role="img"
				aria-label="Stacked columns"
			>
				{nice.ticks.map((t, k) => (
					<g key={t}>
						<line x1={L} x2={W - 8} y1={Y(t)} y2={Y(t)} stroke="var(--ff-chart-grid)" />
						<text
							x={L - 5}
							y={Y(t) + 4}
							fontSize="11"
							textAnchor="end"
							fill="var(--ff-chart-label)"
						>
							{tickText[k]}
						</text>
					</g>
				))}
				{xs.map((x, i) => {
					let acc = 0;
					return (
						<g
							key={x}
							onMouseEnter={(e) => {
								const box = (
									e.currentTarget.ownerSVGElement as SVGSVGElement
								).getBoundingClientRect();
								const k = box.width / W;
								setTip({
									x: X(i) * k,
									y: Y(totals[i]) * k + 20,
									body: (
										<>
											<b>{fmtMonth(x, true)}</b>
											{names.map((n) => (
												<div key={n}>
													{n}: {fmt(val(x, n), f)}
												</div>
											))}
											<div>Total (sum): {fmt(totals[i], f)}</div>
										</>
									),
								});
							}}
						>
							{names.map((n, j) => {
								const v = val(x, n);
								const y0 = Y(acc + v);
								const h = Y(acc) - y0;
								acc += v;
								return (
									<rect
										key={n}
										x={X(i) - bw / 2}
										y={y0}
										width={bw}
										height={Math.max(h, 0)}
										rx="2"
										fill={PALETTE[j % PALETTE.length]}
									/>
								);
							})}
							<text
								x={X(i)}
								y={H - 6}
								fontSize="11"
								textAnchor="middle"
								fill="var(--ff-chart-label)"
							>
								{i %
									Math.max(
										1,
										Math.ceil(
											xs.length / Math.max(2, Math.floor((W - L - 8) / 44)),
										),
									) ===
								0
									? fmtMonth(x, i === 0 || x.slice(5, 7) === '01')
									: null}
							</text>
						</g>
					);
				})}
			</svg>
			{el}
		</div>
	);
}

// ---------------------------------------------------------------- waterfall (horizontal steps)

export function Waterfall({ rows, f }: { rows: Row[]; f: Fmt }) {
	if (!rows.length) return <p className={styles.empty}>No rows for this period.</p>;
	const steps: { label: string; v: number; kind: string; from: number; to: number }[] = [];
	let run = 0;
	for (const r of rows) {
		const v = num(r.value) ?? 0;
		const kind = String(r.kind);
		let from = 0;
		let to = v;
		if (kind === 'start') run = v;
		else if (kind === 'delta') {
			from = run;
			to = run + v;
			run = to;
		}
		steps.push({ label: String(r.step), v, kind, from, to });
	}
	const all = steps.flatMap((s) => (s.kind === 'delta' ? [s.from, s.to] : [s.to]));
	const minAll = Math.min(...all);
	const hi = Math.max(...all);
	// the axis starts at zero (owner, 20 Nov 2026: never cut a bar's base, no axis footnote)
	const lo = Math.min(0, minAll);
	const span = hi - lo || 1;
	const pos = (v: number) => ((v - lo) / span) * 100;
	const end = steps.find((s) => s.kind === 'end');
	const gap = end ? end.v - run : 0;
	return (
		<div className={styles.rows}>
			{steps.map((s) => {
				const a = s.kind === 'delta' ? Math.min(s.from, s.to) : lo;
				const b = s.kind === 'delta' ? Math.max(s.from, s.to) : s.to;
				const cls =
					s.kind === 'delta' ? (s.v >= 0 ? styles.wfUp : styles.wfDown) : styles.wfEnd;
				return (
					<div key={s.label} className={styles.row}>
						<span
							className={styles.rowLabel}
							style={{ fontWeight: s.kind === 'delta' ? 400 : 600 }}
						>
							{s.label}
						</span>
						<span className={styles.track}>
							<i
								className={`${styles.bar} ${cls}`}
								style={{
									left: `${pos(a)}%`,
									width: `${Math.max(pos(b) - pos(a), 0.5)}%`,
								}}
							/>
						</span>
						<span
							className={styles.rowVal}
							style={{
								color:
									s.kind === 'delta'
										? s.v >= 0
											? 'var(--ff-ok-text)'
											: 'var(--ff-bad-text)'
										: undefined,
							}}
						>
							{s.kind === 'delta' && s.v >= 0 ? '+' : ''}
							{fmt(s.v, f)}
						</span>
					</div>
				);
			})}
			{/* a note only when the steps do not tie to the figure: a tie is the normal case, not a footnote */}
			{end && Math.abs(gap) > Math.max(1, Math.abs(end.v) * 1e-6) ? (
				<p className={styles.check}>
					The steps differ from this period’s figure by {fmt(gap, f)} (not explained by
					the steps shown).
				</p>
			) : null}
		</div>
	);
}

// ---------------------------------------------------------------- heatmap

/** A heatmap cell's percentage: signed, one decimal, and never "−0.0%". */
const pctCell = (v: number) => {
	const t = (v * 100).toFixed(1);
	return Number(t) === 0 ? '0.0%' : `${v > 0 ? '+' : ''}${t}%`;
};

export function Heatmap({ rows, f, better = 'up' }: { rows: Row[]; f: Fmt; better?: string }) {
	// a cell whose row carries evidence opens it (the calculation and the exact lines it comes from)
	const [shown, setShown] = useState<Evidence | null>(null);
	const seen = [...new Set(rows.map((r) => String(r.col)))];
	const months = seen.every((c) => /^\d{4}-\d{2}/.test(c));
	// month columns in time order; named columns (Revenue, EBITDA …) in the order the rows give them
	const cols = months ? [...seen].sort() : seen;
	const names = [...new Set(rows.map((r) => String(r.row)))];
	if (!cols.length) return <p className={styles.empty}>No rows for this period.</p>;
	const vals = rows.map((r) => num(r.value)).filter((v): v is number => v !== null);
	const big = Math.max(...vals.map((v) => Math.abs(v)), 1e-9);
	// favourable in green, unfavourable in red, the deeper the larger (owner, 18 Nov 2026: premium, like the reference).
	// By meaning, not by sign (IBCS): a cell may say its own direction (`better` on the row: a cost over budget is a
	// positive value and bad news), and `flat` is neither (capex under budget may be a saving or a delay)
	const shade = (v: number | null, dir: string = better) => {
		if (v === null) return { background: 'var(--ff-surface)', color: 'var(--ff-fg-muted)' };
		if (dir === 'flat')
			return {
				background: 'var(--ff-surface)',
				color: 'var(--ff-fg)',
				boxShadow: 'inset 0 0 0 1px var(--ff-border)',
			};
		const good = dir === 'down' ? v < 0 : v > 0;
		// capped, so the figure stays readable on the deepest cell
		const k = 0.1 + 0.32 * Math.min(Math.abs(v) / big, 1);
		const c = good ? '47, 179, 108' : '226, 72, 77';
		return {
			background: `rgba(${c}, ${k.toFixed(2)})`,
			color: good ? 'var(--ff-good-text, #157347)' : 'var(--ff-bad-text, #b42318)',
			boxShadow: `inset 0 0 0 1px rgba(${c}, ${(k + 0.1).toFixed(2)})`,
		};
	};
	const head = (c: string, i: number) =>
		months ? fmtMonth(c, i === 0 || c.slice(5, 7) === '01') : c;
	return (
		<div className={styles.heatScroll}>
			<div
				className={styles.heat}
				style={{
					gridTemplateColumns: `minmax(84px, 1.2fr) repeat(${cols.length}, minmax(30px, 1fr))`,
					['--heat-cols' as string]: cols.length,
					gridTemplateRows: `auto repeat(${names.length}, minmax(0, 1fr))`,
				}}
				role="table"
				aria-label="Heatmap"
			>
				<span />
				{cols.map((c, i) => (
					<span key={c} className={styles.heatHead}>
						{head(c, i)}
					</span>
				))}
				{names.map((n) => (
					<div key={n} style={{ display: 'contents' }} role="row">
						<span className={styles.heatRow}>{n}</span>
						{cols.map((c, i) => {
							const cell = rows.find(
								(r) => String(r.row) === n && String(r.col) === c,
							);
							const v = num(cell?.value);
							const ev = asEvidence(cell?.evidence);
							const dir = cell?.better ? String(cell.better) : better;
							const label = `${n}, ${months ? fmtMonth(c, true) : head(c, i)}: ${fmt(v, f)}`;
							const body = v === null ? '—' : f === 'pct' ? pctCell(v) : axis(v, f);
							return ev ? (
								<button
									key={c}
									type="button"
									className={`${styles.heatCell} cursor-pointer transition-transform duration-200 hover:scale-[1.03]`}
									style={shade(v, dir)}
									title={`${label} · show the calculation and its lines`}
									onClick={() => setShown(ev)}
								>
									{body}
								</button>
							) : (
								<span
									key={c}
									className={styles.heatCell}
									style={shade(v, dir)}
									title={label}
								>
									{body}
								</span>
							);
						})}
					</div>
				))}
			</div>
			{shown ? <EvidencePopup evidence={shown} onClose={() => setShown(null)} /> : null}
		</div>
	);
}

// ---------------------------------------------------------------- shared by donut, pair bars and radar

/** The stage palette of the ECL dashboard, used when a part-of-whole has three slices or fewer. */
const STAGE = [
	'var(--ff-stage-1, var(--ff-accent-pale))',
	'var(--ff-stage-2, var(--ff-accent))',
	'var(--ff-stage-3, var(--ff-ink-series))',
];

/** A plain difference (value minus previous), coloured by whether it is good news. */
function Diff({ d, f, better = 'up' }: { d: number | null; f: Fmt; better?: string }) {
	if (d === null) return null;
	const pp = f === 'pct' || f === 'pct2';
	const text = pp
		? `${d >= 0 ? '+' : '−'}${Math.abs(d * 100).toFixed(1)} pp`
		: `${d >= 0 ? '+' : '−'}${fmt(Math.abs(d), f)}`;
	const flat = Math.abs(d) < 1e-9 || better === 'flat';
	const good = better === 'down' ? d < 0 : d > 0;
	return <span className={flat ? styles.flat : good ? styles.good : styles.bad}>{text}</span>;
}

/** A tooltip placed at the pointer, inside the chart's own box. */
function usePointerTip() {
	const { setTip, el } = useTip();
	const ref = useRef<HTMLDivElement>(null);
	const show = (e: MouseEvent, body: ReactNode) => {
		const box = ref.current?.getBoundingClientRect();
		if (!box) return;
		setTip({ x: e.clientX - box.left, y: e.clientY - box.top, body });
	};
	return { ref, el, show, hide: () => setTip(null) };
}

const share = (v: number, total: number) => (total ? `${((v / total) * 100).toFixed(1)}%` : '—');

// ---------------------------------------------------------------- columns (a ranking as vertical columns, the leader in the accent)

/** A change in a narrow column: money as +4.3M (the unit is in the tile's subtitle), anything else as Diff does. */
function ShortDiff({ d, f, better = 'up' }: { d: number; f: Fmt; better?: string }) {
	if (f !== 'money' && f !== 'money2') return <Diff d={d} f={f} better={better} />;
	const a = Math.abs(d);
	const body =
		a >= 1e9
			? `${(a / 1e9).toFixed(1)}B`
			: a >= 1e6
				? `${(a / 1e6).toFixed(1)}M`
				: a >= 1e3
					? `${Math.round(a / 1e3)}K`
					: a.toFixed(0);
	const flat = a < 1e-9 || better === 'flat';
	const good = better === 'down' ? d < 0 : d > 0;
	return (
		<span className={flat ? styles.flat : good ? styles.good : styles.bad}>
			{flat ? '±0' : `${d > 0 ? '+' : '−'}${body}`}
		</span>
	);
}

/** Vertical columns: the value above each column, the label under it and the change in the period below. The largest
 *  is drawn in the accent, the rest in its pale shade (the original "ECL by country"). Rows: label, value, prev, and
 *  an optional short code shown as the label. */
export function Columns({
	rows,
	f,
	better = 'up',
	prevLabel = 'previous',
}: {
	rows: Row[];
	f: Fmt;
	better?: string;
	/** what the difference under a column is against (default: the previous period) */
	prevLabel?: string;
}) {
	const { ref, el, show, hide } = usePointerTip();
	const list = rows.filter((r) => num(r.value) !== null);
	if (!list.length) return <p className={styles.empty}>No rows for this period.</p>;
	const max = Math.max(1e-9, ...list.map((r) => Math.abs(num(r.value) ?? 0)));
	const total = list.reduce((a, r) => a + (num(r.value) ?? 0), 0);
	const lead = list.reduce(
		(a, r) => ((num(r.value) ?? 0) > (num(a.value) ?? 0) ? r : a),
		list[0],
	);
	return (
		<div className={styles.cols} ref={ref} style={{ position: 'relative' }} onMouseLeave={hide}>
			{el}
			{list.map((r) => {
				const v = num(r.value) ?? 0;
				const p = num(r.prev);
				return (
					<div
						key={String(r.label)}
						className={styles.col}
						onMouseMove={(e) =>
							show(
								e,
								<>
									<b>{String(r.label)}</b>
									<br />
									{fmt(v, f)} · {share(v, total)} of the total
									{p !== null && (
										<>
											<br />
											{prevLabel} {fmt(p, f)}
										</>
									)}
								</>,
							)
						}
					>
						<span className={styles.colTrack}>
							<span className={styles.colVal}>{fmt(v, f)}</span>
							<span
								className={styles.colFill}
								style={{
									height: `${Math.max((Math.abs(v) / max) * 100, 3)}%`,
									background:
										r === lead
											? 'var(--ff-col-lead, var(--ff-accent))'
											: 'var(--ff-col, var(--ff-accent-pale))',
								}}
							/>
						</span>
						<span className={styles.colLabel}>{String(r.code ?? r.label)}</span>
						<small className={styles.colDelta}>
							{p !== null ? <ShortDiff d={v - p} f={f} better={better} /> : null}
						</small>
					</div>
				);
			})}
		</div>
	);
}

// ---------------------------------------------------------------- exposures (the largest positions: stage, size and loss)

/** The largest positions as a list: a stage badge (S2 grey, S3 ink) and the name, the exposure as a grey bar with its
 *  amount, the loss allowance in bold ink beside it, and "was S2" when the stage moved in the period (colour logic:
 *  ink carries the data, no accent on every row). Rows: customer (or label),
 *  stage, stage_at_start, ead, ecl. */
export function Exposures({ rows, f }: { rows: Row[]; f: Fmt }) {
	const { ref, el, show, hide } = usePointerTip();
	const list = rows.filter((r) => num(r.ead) !== null);
	if (!list.length) return <p className={styles.empty}>No positions in this selection.</p>;
	const max = Math.max(1e-9, ...list.map((r) => num(r.ead) ?? 0));
	const money: Fmt = !f || f === 'text' || f === 'number' ? 'money' : f;
	return (
		<div
			className={styles.pairBars}
			ref={ref}
			style={{ position: 'relative' }}
			onMouseLeave={hide}
		>
			{el}
			{list.map((r, i) => {
				const stage = String(r.stage ?? '').replace(/^S/i, '');
				const was = String(r.stage_at_start ?? '').trim();
				const ead = num(r.ead) ?? 0;
				const ecl = num(r.ecl);
				const name = String(r.customer ?? r.label ?? '');
				return (
					<div
						key={`${name}-${i}`}
						className={`${styles.pairRow} ${styles.hoverRow}`}
						onMouseMove={(e) =>
							show(
								e,
								<>
									<b>{name}</b>
									<div>
										Stage {stage}
										{was && was !== `S${stage}` ? ` (was ${was})` : ''}
									</div>
									<div>Exposure at default: {fmt(ead, money)}</div>
									{ecl !== null && (
										<div>
											ECL: {fmt(ecl, money)}
											{ead
												? ` · coverage ${((ecl / ead) * 100).toFixed(1)}%`
												: ''}
										</div>
									)}
									<div>
										{(
											(ead /
												list.reduce((a, x) => a + (num(x.ead) ?? 0), 0)) *
											100
										).toFixed(1)}
										% of the listed exposure
									</div>
								</>,
							)
						}
					>
						<span className={styles.pairLabel}>
							<span className={stage === '3' ? styles.stage3 : styles.stage2}>
								S{stage}
							</span>
							{name}
						</span>
						<span className={styles.pairTrack}>
							<span
								className={styles.pairSeg}
								style={{
									width: `${Math.max((ead / max) * 72, 4)}%`,
									background: 'var(--ff-col, var(--ff-track))',
								}}
							>
								<em className={styles.onPale}>{fmt(ead, money)}</em>
							</span>
							{ecl !== null && (
								<b className={styles.eclValue} title="ECL">
									{fmt(ecl, money)}
								</b>
							)}
							{was && was !== `S${stage}` && (
								<small className={styles.wasTag}>
									{was === 'new' ? 'new' : `was ${was}`}
								</small>
							)}
						</span>
					</div>
				);
			})}
		</div>
	);
}

// ---------------------------------------------------------------- donut (part of a whole, with the change in the period)

export function Donut({
	rows,
	f,
	better = 'up',
	centerLabel,
	caption,
}: {
	rows: Row[];
	f: Fmt;
	better?: string;
	centerLabel?: string;
	caption?: string;
}) {
	const { ref, el, show, hide } = usePointerTip();
	const list = rows.map((r) => ({
		label: String(r.label),
		v: Math.max(num(r.value) ?? 0, 0),
		p: num(r.prev),
	}));
	if (!list.length) return <p className={styles.empty}>No rows for this period.</p>;
	const total = list.reduce((a, r) => a + r.v, 0);
	const hasPrev = list.some((r) => r.p !== null);
	const prevTotal = hasPrev ? list.reduce((a, r) => a + (r.p ?? 0), 0) : null;
	const colors = list.length <= 3 ? STAGE : PALETTE;
	const color = (i: number) => colors[i % colors.length];
	const R = 70;
	const C = 2 * Math.PI * R;
	const lens = list.map((r) => (total ? (r.v / total) * C : 0));
	const offsets = lens.map((_, i) => lens.slice(0, i).reduce((a, b) => a + b, 0));
	const tip = (r: (typeof list)[number], i: number) => (
		<>
			<b>{r.label}</b>
			<div>
				<i className={styles.tipDot} style={{ background: color(i) }} />
				{fmt(r.v, f)}
			</div>
			<div>Share: {share(r.v, total)}</div>
			{r.p !== null && (
				<div>
					Previous: {fmt(r.p, f)} (<Diff d={r.v - r.p} f={f} better={better} />)
				</div>
			)}
		</>
	);
	return (
		<div className={`${styles.chartWrap} ${styles.donutWrap}`} ref={ref} onMouseLeave={hide}>
			<svg
				viewBox="0 0 200 200"
				className={styles.donut}
				role="img"
				aria-label="Part of the whole"
			>
				<circle
					cx="100"
					cy="100"
					r={R}
					fill="none"
					stroke="var(--ff-chart-grid)"
					strokeWidth="24"
				/>
				{list.map((r, i) => (
					<circle
						key={r.label}
						cx="100"
						cy="100"
						r={R}
						fill="none"
						stroke={color(i)}
						strokeWidth="24"
						strokeDasharray={`${Math.max(lens[i] - (list.length > 1 ? 2 : 0), 0)} ${C}`}
						strokeDashoffset={-offsets[i]}
						transform="rotate(-90 100 100)"
						onMouseMove={(e) => show(e, tip(r, i))}
					/>
				))}
				<text
					x="100"
					y={centerLabel ? 102 : 106}
					textAnchor="middle"
					className={styles.donutBig}
				>
					{fmt(total, f)}
				</text>
				{centerLabel && (
					<text x="100" y="121" textAnchor="middle" className={styles.donutSmall}>
						{centerLabel.toUpperCase()}
					</text>
				)}
			</svg>
			<div className={styles.donutSide}>
				<ul className={styles.donutList}>
					{list.map((r, i) => (
						<li key={r.label} onMouseMove={(e) => show(e, tip(r, i))}>
							<i style={{ background: color(i) }} />
							<span>{r.label}</span>
							<b>{share(r.v, total)}</b>
							<em>
								{fmt(r.v, f)}{' '}
								{r.p !== null && <Diff d={r.v - r.p} f={f} better={better} />}
							</em>
						</li>
					))}
				</ul>
				<p className={styles.check}>
					Centre: the sum of the slices
					{prevTotal !== null && (
						<>
							{' '}
							(<Diff d={total - prevTotal} f={f} better={better} /> on the previous
							period)
						</>
					)}
					.{caption ? ` ${caption}` : ''}
				</p>
			</div>
			{el}
		</div>
	);
}

// ---------------------------------------------------------------- pair bars (two parts per label, stacked)

export function PairBars({
	rows,
	f,
	series = [],
	better = 'up',
}: {
	rows: Row[];
	f: Fmt;
	series?: string[];
	better?: string;
}) {
	const { ref, el, show, hide } = usePointerTip();
	const [nameA, nameB] = [series[0] ?? 'A', series[1] ?? 'B'];
	const list = rows.map((r) => {
		const a = Math.max(num(r.a) ?? 0, 0);
		const b = Math.max(num(r.b) ?? 0, 0);
		const ap = num(r.a_prev);
		const bp = num(r.b_prev);
		const prev = ap === null && bp === null ? null : (ap ?? 0) + (bp ?? 0);
		return { label: String(r.label), a, b, ap, bp, total: a + b, prev };
	});
	if (!list.length) return <p className={styles.empty}>No rows for this period.</p>;
	const max = Math.max(1e-9, ...list.map((r) => r.total));
	// colour logic: ink and slate carry the two parts; the accent marks one thing, the first part of the largest row
	const INK = 'var(--ff-series-1, var(--ff-ink-series))';
	const SLATE = 'var(--ff-series-3, #7d8da3)';
	const lead = list.reduce((a, r) => (r.total > a.total ? r : a), list[0]);
	return (
		<div className={styles.chartWrap} ref={ref} onMouseLeave={hide}>
			<Legend
				items={[
					{ label: nameA, color: INK },
					{ label: nameB, color: SLATE },
				]}
			/>
			<div className={styles.pairBars}>
				{list.map((r) => (
					<div
						key={r.label}
						className={styles.pairRow}
						onMouseMove={(e) =>
							show(
								e,
								<>
									<b>{r.label}</b>
									<div>
										{nameA}: {fmt(r.a, f)}
										{r.ap !== null && ` (was ${fmt(r.ap, f)})`}
									</div>
									<div>
										{nameB}: {fmt(r.b, f)}
										{r.bp !== null && ` (was ${fmt(r.bp, f)})`}
									</div>
									<div>Total (sum): {fmt(r.total, f)}</div>
									{r.prev !== null && (
										<div>
											Change in period:{' '}
											<Diff d={r.total - r.prev} f={f} better={better} />
										</div>
									)}
								</>,
							)
						}
					>
						<span className={styles.pairLabel}>{r.label}</span>
						<span className={styles.pairTrack}>
							{r.a > 0 && (
								<span
									className={styles.pairSeg}
									style={{
										width: `${(r.a / max) * 72}%`,
										background: r === lead ? 'var(--ff-accent)' : INK,
									}}
								>
									<em className={r === lead ? styles.onViolet : styles.onInk}>
										{fmt(r.a, f)}
									</em>
								</span>
							)}
							{r.b > 0 && (
								<span
									className={styles.pairSeg}
									style={{
										width: `${(r.b / max) * 72}%`,
										background: SLATE,
									}}
								>
									<em className={styles.onSlate}>{fmt(r.b, f)}</em>
								</span>
							)}
							<em className={styles.pairTotal}>{fmt(r.total, f)}</em>
							{r.prev !== null && (
								<small className={styles.pairDelta}>
									<Diff d={r.total - r.prev} f={f} better={better} />
								</small>
							)}
						</span>
					</div>
				))}
			</div>
			<p className={styles.check}>
				Grey figure: {nameA} + {nameB}
				{list.some((r) => r.prev !== null)
					? '; coloured: its change on the previous period'
					: ''}
				{list.length > 1 ? `; yellow: the largest (${lead.label})` : ''}.
			</p>
			{el}
		</div>
	);
}

// ---------------------------------------------------------------- radar (share over 3 to 8 categories)

export function Radar({ rows, f, better = 'up' }: { rows: Row[]; f: Fmt; better?: string }) {
	const { ref, el, show, hide } = usePointerTip();
	const n = rows.length;
	if (n < 3 || n > 8) return <Bars rows={rows} f={f} better={better} />;
	const list = rows.map((r) => ({
		label: String(r.label),
		v: Math.max(num(r.value) ?? 0, 0),
		p: num(r.prev),
	}));
	const total = list.reduce((a, r) => a + r.v, 0);
	const max = Math.max(1e-9, ...list.map((r) => r.v));
	const cx = 200;
	const cy = 122;
	const R = 76;
	const pt = (i: number, k: number) => {
		const ang = -Math.PI / 2 + (i / n) * 2 * Math.PI;
		return [cx + Math.cos(ang) * R * k, cy + Math.sin(ang) * R * k] as const;
	};
	const ring = (k: number) => list.map((_, i) => pt(i, k).join(',')).join(' ');
	const short = (s: string) => (s.length > 16 ? `${s.slice(0, 15)}…` : s);
	const tip = (r: (typeof list)[number]) => (
		<>
			<b>{r.label}</b>
			<div>{fmt(r.v, f)}</div>
			<div>Share of total: {share(r.v, total)}</div>
			{r.p !== null && (
				<div>
					Previous: {fmt(r.p, f)} (<Diff d={r.v - r.p} f={f} better={better} />)
				</div>
			)}
		</>
	);
	return (
		<div className={styles.chartWrap} ref={ref} onMouseLeave={hide}>
			<svg
				viewBox="0 0 400 250"
				className={styles.svg}
				style={{ overflow: 'hidden' }}
				role="img"
				aria-label="Radar: share by category"
			>
				{[0.33, 0.66, 1].map((k) => (
					<polygon key={k} points={ring(k)} fill="none" stroke="var(--ff-chart-grid)" />
				))}
				{list.map((_, i) => {
					const [x, y] = pt(i, 1);
					return (
						<line key={i} x1={cx} y1={cy} x2={x} y2={y} stroke="var(--ff-chart-grid)" />
					);
				})}
				<polygon
					points={list.map((r, i) => pt(i, r.v / max).join(',')).join(' ')}
					fill="var(--ff-series-1, var(--ff-ink-series))"
					fillOpacity="0.1"
					stroke="var(--ff-series-1, var(--ff-ink-series))"
					strokeWidth="1.8"
					strokeLinejoin="round"
				/>
				{list.map((r, i) => {
					const [x, y] = pt(i, 1.16);
					const anchor = Math.abs(x - cx) < 10 ? 'middle' : x > cx ? 'start' : 'end';
					const dy = y < cy - 40 ? -8 : y > cy + 40 ? 8 : 0;
					const d = r.p !== null ? r.v - r.p : null;
					const good = d !== null && (better === 'down' ? d < 0 : d > 0);
					return (
						<text
							key={r.label}
							x={x}
							y={y + dy}
							textAnchor={anchor}
							className={styles.radarLabel}
							onMouseMove={(e) => show(e, tip(r))}
						>
							<tspan className={styles.radarPct}>
								{share(r.v, total).replace(/\.\d%$/, '%')}
							</tspan>{' '}
							{short(r.label)}
							{d !== null && (
								<tspan
									x={x}
									dy="12"
									className={
										Math.abs(d) < 1e-9
											? styles.radarFlat
											: good
												? styles.radarGood
												: styles.radarBad
									}
								>
									{`${d >= 0 ? '+' : '−'}${f === 'pct' || f === 'pct2' ? `${Math.abs(d * 100).toFixed(1)} pp` : fmt(Math.abs(d), f)}`}
								</tspan>
							)}
						</text>
					);
				})}
				{list.map((r, i) => {
					const [x, y] = pt(i, r.v / max);
					return (
						<circle
							key={`h${r.label}`}
							cx={x}
							cy={y}
							r="9"
							fill="var(--ff-series-1, var(--ff-ink-series))"
							fillOpacity="0.001"
							onMouseMove={(e) => show(e, tip(r))}
						/>
					);
				})}
			</svg>
			<p className={styles.check}>
				Bold %: share of the total ({fmt(total, f)}, the sum of the rows); below it, the
				change on the previous period.
			</p>
			{el}
		</div>
	);
}

// ---------------------------------------------------------------- pareto

export function Pareto({ rows, f }: { rows: Row[]; f: Fmt }) {
	if (!rows.length) return <p className={styles.empty}>No rows for this period.</p>;
	const total = rows.reduce((a, r) => a + (num(r.value) ?? 0), 0) || 1;
	const hi = Math.max(...rows.map((r) => num(r.value) ?? 0)) || 1;
	const running: number[] = [];
	for (const r of rows) running.push((running[running.length - 1] ?? 0) + (num(r.value) ?? 0));
	return (
		<div className={styles.rows}>
			{rows.map((r, i) => {
				const v = num(r.value) ?? 0;
				const cum = running[i];
				return (
					<div key={String(r.label)} className={styles.row}>
						<span className={styles.rowLabel}>{String(r.label)}</span>
						<span className={styles.track}>
							<i
								className={styles.bar}
								style={{ left: 0, width: `${(v / hi) * 100}%` }}
							/>
						</span>
						<span className={styles.rowVal}>
							{fmt(v, f)}
							<small className={styles.flat}>
								{Math.round((cum / total) * 100)}%
							</small>
						</span>
					</div>
				);
			})}
			<p className={styles.check}>
				Grey %: running share of the total ({fmt(total, f)}, the sum of the rows).
			</p>
		</div>
	);
}

// ---------------------------------------------------------------- balance (where a flow went)

export function Balance({ rows, f }: { rows: Row[]; f: Fmt }) {
	const sources = [...new Set(rows.map((r) => String(r.source)))];
	const targets = [...new Set(rows.map((r) => String(r.target)))];
	if (!sources.length) return <p className={styles.empty}>No rows for this period.</p>;
	const color = (t: string) => PALETTE[targets.indexOf(t) % PALETTE.length];
	return (
		<div className={styles.balance}>
			<Legend items={targets.map((t) => ({ label: t, color: color(t) }))} />
			{sources.map((s) => {
				const parts = rows.filter((r) => String(r.source) === s);
				const total = parts.reduce((a, r) => a + (num(r.value) ?? 0), 0) || 1;
				return (
					<div key={s}>
						<div className={styles.balanceHead}>
							<span>{s}</span>
							<span>{fmt(total, f)} in (sum of uses)</span>
						</div>
						<div className={styles.balanceBar}>
							{parts.map((r) => (
								<span
									key={String(r.target)}
									style={{
										width: `${((num(r.value) ?? 0) / total) * 100}%`,
										background: color(String(r.target)),
									}}
									title={`${r.target}: ${fmt(r.value, f)} (${(((num(r.value) ?? 0) / total) * 100).toFixed(1)}%)`}
								/>
							))}
						</div>
						<div className={styles.legend} style={{ marginTop: 5 }}>
							{parts.map((r) => (
								<span key={String(r.target)}>
									{String(r.target)}:{' '}
									<b style={{ color: 'var(--ff-fg)' }}>{fmt(r.value, f)}</b>
								</span>
							))}
						</div>
					</div>
				);
			})}
		</div>
	);
}

// ---------------------------------------------------------------- events

export function Events({ rows }: { rows: Row[] }) {
	if (!rows.length) return <p className={styles.empty}>No events in the last 12 months.</p>;
	return (
		<ol className={styles.events}>
			{rows.map((r, i) => (
				<li key={i} className={styles.event}>
					<span className={styles.eventDate}>{fmtDate(String(r.date))}</span>
					<i className={`${styles.dot} ${r.tone === 'bad' ? styles.dot_bad : ''}`} />
					<span>
						<span className={styles.eventTitle}>{String(r.title)}</span>
						<br />
						<span className={styles.eventDetail}>{String(r.detail ?? '')}</span>
					</span>
				</li>
			))}
		</ol>
	);
}

// ---------------------------------------------------------------- table

/** A status as a pill: red for returned, ahead of plan or over budget, amber for pending or in review, green for
    approved, on track or within budget. */
function Pill({ status }: { status: string }) {
	const v = status.toLowerCase();
	const tone = /return|reject|ahead|over|block/.test(v)
		? styles.statusBad
		: /pending|review|watch/.test(v)
			? styles.statusWarn
			: /approved|track|done|posted|within/.test(v)
				? styles.statusGood
				: '';
	return <span className={`${styles.statusPill} ${tone}`}>{status}</span>;
}

export function Table({
	rows,
	columns,
	total = false,
	allRows = false,
}: {
	rows: Row[];
	/** `width`: the column's share of the table (e.g. "36%"), for a fixed layout on the fit grid; `pill`: the value
	    as a status pill */
	columns: {
		key: string;
		label: string;
		format?: Fmt;
		unit?: string;
		width?: string;
		pill?: boolean;
		/** a long text that wraps instead of widening the table */
		wrap?: boolean;
		/** a secondary column: shown in the tile's pop-up, not on the fit grid */
		wide?: boolean;
	}[];
	/** a last row with the sum of each numeric column (the first column says how many rows it adds up) */
	total?: boolean;
	/** every row on the fit grid, also on a short screen (a statement is not cut to its top three) */
	allRows?: boolean;
}) {
	if (!rows.length) return <p className={styles.empty}>No rows for this period.</p>;
	const numeric = (c: { format?: Fmt }) =>
		!!c.format && c.format !== 'text' && c.format !== 'date';
	return (
		<div className={styles.tableWrap}>
			<table className={`${styles.table} ${allRows ? styles.tableAll : ''}`}>
				<thead>
					<tr>
						{columns.map((c) => (
							<th
								key={c.key}
								className={
									[numeric(c) ? styles.num : '', c.wide ? 'ff-wide' : '']
										.join(' ')
										.trim() || undefined
								}
								style={c.width ? { width: c.width } : undefined}
								title={c.label}
							>
								{c.label}
								{c.unit ? (
									<span style={{ fontWeight: 400 }}> ({c.unit})</span>
								) : null}
							</th>
						))}
					</tr>
				</thead>
				<tbody>
					{rows.map((r, i) => (
						<tr key={i}>
							{columns.map((c) => (
								<td
									key={c.key}
									className={
										[
											numeric(c) ? styles.num : '',
											c.wide ? 'ff-wide' : '',
											c.wrap ? 'ff-wrap' : '',
										]
											.join(' ')
											.trim() || undefined
									}
									style={
										c.wrap ? { whiteSpace: 'normal', minWidth: 160 } : undefined
									}
									title={c.format ? undefined : String(r[c.key] ?? '')}
								>
									{c.format ? (
										fmt(r[c.key], c.format)
									) : c.pill ? (
										<Pill status={String(r[c.key] ?? '')} />
									) : (
										<span className={styles.cellText}>
											{String(r[c.key] ?? '—')}
										</span>
									)}
								</td>
							))}
						</tr>
					))}
					{total && (
						<tr className={styles.totalRow}>
							{columns.map((c, i) => (
								<td
									key={c.key}
									className={
										[numeric(c) ? styles.num : '', c.wide ? 'ff-wide' : '']
											.join(' ')
											.trim() || undefined
									}
								>
									{i === 0
										? `All (${rows.length})`
										: numeric(c)
											? fmt(
													rows.reduce(
														(a, r) => a + (num(r[c.key]) ?? 0),
														0,
													),
													c.format,
												)
											: ''}
								</td>
							))}
						</tr>
					)}
				</tbody>
			</table>
		</div>
	);
}

// ---------------------------------------------------------------- dot charts (design system "Agentic AI over BI")

/** A switch between two drawings of the same rows (owner, 19 Nov 2026: toggles to pick another chart): a quiet text
 *  row at the top right, the chosen one in ink with an accent underline. */
export function ChartToggle({ views }: { views: { label: string; render: () => ReactNode }[] }) {
	const [i, setI] = useState(0);
	return (
		<div className={styles.ctWrap}>
			<div className={styles.ctRow} role="tablist">
				{views.map((v, k) => (
					<button
						key={v.label}
						type="button"
						role="tab"
						aria-selected={k === i}
						className={k === i ? styles.ctOn : styles.ct}
						onClick={() => setI(k)}
					>
						{v.label}
					</button>
				))}
			</div>
			{views[i]!.render()}
		</div>
	);
}

/** Actual against plan in a row of dots (design system TargetDots): 20 dots filled up to the actual, the plan a
 *  yellow ring on its dot; filled dots green when better, red when worse, ink within 1%. Rows: label, actual, plan,
 *  unit. */
export function TargetDots({ rows, f, better = 'down' }: { rows: Row[]; f: Fmt; better?: string }) {
	if (!rows.length) return <p className={styles.empty}>No rows for this period.</p>;
	const N = 20;
	const max = Math.max(...rows.flatMap((r) => [num(r.actual) ?? 0, num(r.plan) ?? 0])) * 1.2 || 1;
	return (
		<div className={styles.tdRows}>
			{rows.map((r) => {
				const a = num(r.actual) ?? 0;
				const p = num(r.plan);
				const na = Math.round((a / max) * N);
				const np = p === null ? -1 : Math.max(1, Math.round((p / max) * N)) - 1;
				const gap = p ? Math.abs(a - p) / Math.abs(p) : 0;
				const tone =
					p === null || gap < 0.01
						? styles.tdNeu
						: (better === 'down' ? a < p : a > p)
							? styles.tdOk
							: styles.tdBad;
				return (
					<div
						key={String(r.label)}
						className={styles.tdRow}
						title={`${r.label}: ${fmt(a, f)} against plan ${fmt(p, f)}`}
					>
						<span className={styles.tdLabel}>{String(r.label)}</span>
						<span className={styles.tdDots} aria-hidden="true">
							{Array.from({ length: N }, (_, k) => (
								<i
									key={k}
									className={`${k < na ? tone : styles.tdOff} ${k === np ? styles.tdTarget : ''}`}
								/>
							))}
						</span>
						<span className={styles.tdVal}>
							<b className={tone}>{fmt(a, f)}</b>
							<small>
								plan {fmt(p, f)} {String(r.unit ?? '')}
							</small>
						</span>
					</div>
				);
			})}
		</div>
	);
}

/** Causes as stacks of dots with the running share (design system ParetoDots): the causes that together make the
 *  first 80% in yellow, the rest a faint ink; the share each one brings the total to under it. Rows: label, value. */
export function ParetoDots({ rows, f }: { rows: Row[]; f: Fmt }) {
	if (!rows.length) return <p className={styles.empty}>No rows for this period.</p>;
	const total = rows.reduce((a, r) => a + (num(r.value) ?? 0), 0) || 1;
	const hi = Math.max(...rows.map((r) => num(r.value) ?? 0)) || 1;
	const STACK = 14;
	let run = 0;
	return (
		<div className={styles.pdWrap}>
			{rows.map((r) => {
				const v = num(r.value) ?? 0;
				const before = run / total;
				run += v;
				const n = Math.max(1, Math.round((v / hi) * STACK));
				return (
					<div
						key={String(r.label)}
						className={styles.pdCol}
						title={`${r.label}: ${fmt(v, f)}`}
					>
						<span className={styles.pdVal}>{fmt(v, f)}</span>
						<span className={styles.pdStack} aria-hidden="true">
							{Array.from({ length: n * 2 }, (_, k) => (
								<i key={k} className={before < 0.8 ? styles.pdHot : ''} />
							))}
						</span>
						<span className={styles.pdShare}>{Math.round((run / total) * 100)}%</span>
						<span className={styles.pdLabel}>{String(r.label)}</span>
					</div>
				);
			})}
		</div>
	);
}

// ---------------------------------------------------------------- exception list

/** Findings that need a person, sorted by risk (design system ExceptionList, owner decision 20 Nov 2026): one row
 *  each with the reference, what is wrong, the suggested fix, the amount and a risk bar; the highest risk outlined.
 *  Rows: flag_id, flag_description, suggested_action, amount_usd_m, risk_score. */
export function ExceptionList({ rows }: { rows: Row[] }) {
	if (!rows.length) return <p className={styles.empty}>No open findings.</p>;
	const sorted = [...rows].sort((a, b) => (num(b.risk_score) ?? 0) - (num(a.risk_score) ?? 0));
	return (
		<div className={styles.exList}>
			{sorted.map((r, i) => {
				const risk = num(r.risk_score) ?? 0;
				const tone = risk >= 0.8 ? styles.exHigh : risk >= 0.7 ? styles.exMid : '';
				return (
					<div key={i} className={`${styles.exRow} ${i === 0 ? styles.exTop : ''}`}>
						<span className={styles.exId}>{String(r.flag_id ?? '')}</span>
						<div className={styles.exBody}>
							<div>{String(r.flag_description ?? '')}</div>
							{r.suggested_action ? (
								<div className={styles.exFix}>
									Fix: <b>{String(r.suggested_action)}</b>
								</div>
							) : null}
						</div>
						<span className={styles.exAmt}>{fmt(r.amount_usd_m, 'number1')}</span>
						<span className={styles.exRisk} title={`Risk ${risk.toFixed(2)}`}>
							<span>
								<i
									className={tone}
									style={{ width: `${Math.min(1, risk) * 100}%` }}
								/>
							</span>
							<b>{risk.toFixed(2)}</b>
						</span>
					</div>
				);
			})}
		</div>
	);
}

// ---------------------------------------------------------------- the three statements

/** The three statements side by side (owner, 18 Nov 2026): per statement its lines with the actual for the period,
 *  the latest estimate and the budget for the year, and the gap between them as a chip coloured by whether it is good
 *  news (`better` per line). Rows: statement, o, line, actual, le, budget, better. */
export function Statements({ rows, f, opens }: { rows: Row[]; f: Fmt; opens?: string }) {
	const open = useContext(OpenDetail);
	const go = open && opens ? (g: string) => open(opens, g) : null;
	if (!rows.length) return <p className={styles.empty}>No rows for this period.</p>;
	const groups = [...new Set(rows.map((r) => String(r.statement)))];
	return (
		<div
			className={styles.stmts}
			style={{ gridTemplateColumns: `repeat(${groups.length}, minmax(0, 1fr))` }}
		>
			{groups.map((g) => {
				const lines = rows
					.filter((r) => String(r.statement) === g)
					.sort((a, b) => (num(a.o) ?? 0) - (num(b.o) ?? 0));
				return (
					<section
						key={g}
						className={`${styles.stmt} ${go ? styles.stmtOpen : ''}`}
						aria-label={g}
						{...(go
							? {
									role: 'button',
									tabIndex: 0,
									title: `Open the ${g.toLowerCase()} by month`,
									onClick: () => go(g),
									onKeyDown: (e: React.KeyboardEvent) => {
										if (e.key === 'Enter' || e.key === ' ') {
											e.preventDefault();
											go(g);
										}
									},
								}
							: {})}
					>
						<h3 className={styles.stmtTitle}>{g}</h3>
						<table className={styles.stmtTable}>
							<thead>
								<tr>
									<th />
									<th>Actual</th>
									<th>Forecast FY</th>
									<th>Budget FY</th>
									<th>Gap</th>
								</tr>
							</thead>
							<tbody>
								{lines.map((r) => {
									const le = num(r.le);
									const bud = num(r.budget);
									const gap = le !== null && bud !== null ? le - bud : null;
									const on =
										gap !== null &&
										Math.abs(gap) <= Math.max(Math.abs(bud ?? 0) * 0.005, 0.5);
									const good =
										gap !== null && (r.better === 'down' ? gap < 0 : gap > 0);
									return (
										<tr key={String(r.line)}>
											<th scope="row" title={String(r.line)}>
												{String(r.line)}
											</th>
											<td className={styles.stmtActual}>
												{fmt(r.actual, f)}
											</td>
											<td>{fmt(le, f)}</td>
											<td>{fmt(bud, f)}</td>
											<td>
												{gap === null ? (
													'—'
												) : (
													<span
														className={`${styles.gapChip} ${on ? styles.gapOn : good ? styles.gapGood : styles.gapBad}`}
														title={`Latest estimate minus budget: ${fmt(gap, f)}`}
													>
														{on
															? 'On budget'
															: `${gap > 0 ? '+' : '−'}${fmt(Math.abs(gap), f)}`}
													</span>
												)}
											</td>
										</tr>
									);
								})}
							</tbody>
						</table>
					</section>
				);
			})}
		</div>
	);
}

// ---------------------------------------------------------------- D2 Performance & Variance: tree, column waterfall, bullets, commentary

/** A variance tree (owner, 18 Nov 2026, D2 reference): nodes that open to their children (entity → cost centre → GL
 *  account), each with a diverging bar and its signed value coloured by meaning. Rows: id, parent, level, label, value.
 *  The largest top-level node starts open. */
export function VarianceTree({
	rows: allRows,
	f,
	better = 'up',
	compare = [],
	metricsShown = 3,
}: {
	rows: Row[];
	f: Fmt;
	better?: string;
	/** the comparisons to switch between (row keys and labels); the first is the default */
	compare?: { key: string; label: string }[];
	/** rows with a `metric` (and its order `mo`): how many metrics show as switches; the rest are added */
	metricsShown?: number;
}) {
	let rows = allRows;
	const [cmp, setCmp] = useState(compare[0]?.key ?? 'value');
	// the metrics in the rows, in their order; one is drawn at a time
	const metrics = [
		...new Map(
			rows.filter((r) => r.metric != null).map((r) => [String(r.metric), num(r.mo) ?? 0]),
		).entries(),
	]
		.sort((a, b) => a[1] - b[1])
		.map(([m]) => m);
	const [metric, setMetric] = useState(metrics[0] ?? '');
	const [shown, setShown] = useState<string[]>(() => metrics.slice(0, metricsShown));
	const [adding, setAdding] = useState(false);
	if (metrics.length) rows = rows.filter((r) => String(r.metric) === metric);
	// the row's value is the chosen comparison and nothing else: a missing comparison stays missing, and each comparison
	// lists its own largest accounts (varianceTree.ts; VE-P0-03, VE-P0-04, VE-P0-07)
	rows = rowsForComparison(rows, cmp);
	const cmpLabel = compare.find((c) => c.key === cmp)?.label ?? 'comparison';
	const top = rows.filter((r) => num(r.level) === 0);
	const biggestOf = (list: Row[]) =>
		[...list].sort((a, b) => Math.abs(num(b.value) ?? 0) - Math.abs(num(a.value) ?? 0))[0];
	const biggest = biggestOf(top);
	const [open, setOpen] = useState<Set<string>>(
		() => new Set(biggest ? [String(biggest.id)] : []),
	);
	const pick = (m: string) => {
		setMetric(m);
		// the new metric opens on its largest gap, as the first one did
		const b = biggestOf(
			rowsForComparison(
				allRows.filter((r) => String(r.metric) === m && num(r.level) === 0),
				cmp,
			),
		);
		if (b) setOpen((o) => new Set([...o, String(b.id)]));
	};
	if (!rows.length) return <p className={styles.empty}>No rows for this period.</p>;
	// a row may carry its own format (a volume or a margin has decimals, USD m none)
	const rf = (r: Row): Fmt => (r.fmt ? (String(r.fmt) as Fmt) : f);
	const kids = (id: string) => otherLast(rows.filter((r) => String(r.parent ?? '') === id));
	const big = Math.max(...rows.map((r) => Math.abs(num(r.value) ?? 0)), 1e-9);
	const out: Row[] = [];
	const walk = (list: Row[]) =>
		list.forEach((r) => {
			out.push(r);
			if (open.has(String(r.id))) walk(kids(String(r.id)));
		});
	walk(top);
	const toggle = (id: string) =>
		setOpen((s) => {
			const n = new Set(s);
			if (n.has(id)) n.delete(id);
			else n.add(id);
			return n;
		});
	return (
		<div className={styles.treeWrap}>
			{metrics.length > 1 ? (
				<div className={styles.treeMetrics}>
					<div className={styles.treeSeg} role="radiogroup" aria-label="Metric">
						{shown.map((m) => (
							<span key={m} className={styles.treeMetric}>
								<button
									type="button"
									role="radio"
									aria-checked={m === metric}
									className={m === metric ? styles.treeSegOn : undefined}
									onClick={() => pick(m)}
								>
									{m}
								</button>
								{shown.length > 1 ? (
									<button
										type="button"
										className={styles.treeMetricX}
										aria-label={`Remove ${m}`}
										onClick={() => {
											const rest = shown.filter((x) => x !== m);
											setShown(rest);
											if (m === metric) pick(rest[0]!);
										}}
									>
										✕
									</button>
								) : null}
							</span>
						))}
					</div>
					{metrics.some((m) => !shown.includes(m)) ? (
						<div className={styles.mxAdd}>
							<button
								type="button"
								className={styles.mxChip}
								aria-expanded={adding}
								onClick={() => setAdding((a) => !a)}
							>
								+ Add metric
							</button>
							{adding ? (
								<div
									className={styles.mxAddPop}
									role="dialog"
									aria-label="Add a metric"
								>
									{metrics
										.filter((m) => !shown.includes(m))
										.map((m) => (
											<button
												key={m}
												type="button"
												className={styles.mxAddItem}
												onClick={() => {
													setShown([...shown, m]);
													pick(m);
													setAdding(false);
												}}
											>
												{m}
											</button>
										))}
								</div>
							) : null}
						</div>
					) : null}
				</div>
			) : null}
			{compare.length > 1 ? (
				<div className={styles.treeSeg} role="radiogroup" aria-label="Compare actuals with">
					{compare.map((c) => (
						<button
							key={c.key}
							type="button"
							role="radio"
							aria-checked={c.key === cmp}
							className={c.key === cmp ? styles.treeSegOn : undefined}
							onClick={() => setCmp(c.key)}
						>
							{c.label}
						</button>
					))}
				</div>
			) : null}
			<div className={`${styles.rows} ${styles.rowsDiverging} ${styles.tree}`} role="tree">
				{out.map((r) => {
					const id = String(r.id);
					const missing = num(r.value) === null;
					const v = num(r.value) ?? 0;
					const lvl = num(r.level) ?? 0;
					const has = kids(id).length > 0;
					const good = better === 'down' ? v < 0 : v > 0;
					const w = Math.max((Math.abs(v) / big) * 50, 0.8);
					return (
						<div
							key={id}
							role="treeitem"
							aria-level={lvl + 1}
							aria-expanded={has ? open.has(id) : undefined}
							className={`${styles.row} ${lvl === 0 ? styles.treeTop : ''} ${isOther(r) ? styles.treeOther : ''}`}
							onClick={has ? () => toggle(id) : undefined}
							style={{ cursor: has ? 'pointer' : undefined }}
							title={
								missing
									? `${r.label}: ${missingText(r, cmp, cmpLabel)}`
									: `${r.label}: ${fmt(v, rf(r))}${r.unit ? ` ${String(r.unit)}` : ''}`
							}
						>
							<span className={styles.rowLabel} style={{ paddingLeft: lvl * 14 }}>
								<span className={styles.treeCaret} aria-hidden="true">
									{has ? (open.has(id) ? '▾' : '▸') : '·'}
								</span>
								{String(r.label)}
							</span>
							<span className={styles.track}>
								<i className={styles.zero} style={{ left: '50%' }} />
								{missing ? null : (
									<i
										className={`${styles.bar} ${v === 0 ? '' : good ? styles.barGood : styles.barBad}`}
										style={{
											left: v < 0 ? `${50 - w}%` : '50%',
											width: `${w}%`,
										}}
									/>
								)}
							</span>
							<span
								className={`${styles.rowVal} ${missing || v === 0 ? '' : good ? styles.good : styles.bad}`}
							>
								{missing
									? missingText(r, cmp, cmpLabel)
									: `${v > 0 ? '+' : ''}${fmt(v, rf(r))}`}
								{/* the measurement on the row of the value (owner, 19 Nov 2026): USD m, kboe/d, ML, pp … */}
								{r.unit ? (
									<small className={styles.treeUnit}>{String(r.unit)}</small>
								) : null}
							</span>
						</div>
					);
				})}
			</div>
		</div>
	);
}

/** A waterfall as columns (the D2 reference): the start and end in a pale ink, rises in green and falls in red, each
 *  value above its column and its step below. The axis starts below the lowest level, not at zero, so the steps are
 *  visible; the chart says where it starts. Rows: step, value, kind (start | delta | end), o. */
export function WaterfallColumns({ rows, f }: { rows: Row[]; f: Fmt }) {
	const [boxRef, boxW, boxH] = useBoxWidth(420);
	const fit = useContext(FitContext);
	if (!rows.length) return <p className={styles.empty}>No rows for this period.</p>;
	// every label is the step's own figure (no rounding rest moved into the largest step) and a missing step is "n/a",
	// never 0 (FF-V-04: VE-P1-02, VE-P1-11; waterfall.ts)
	const bars = waterfallBars(rows);
	const missing = missingSteps(bars);
	const lf: Fmt = f === 'number' && labelDecimals(bars) === 1 ? 'number1' : f;
	const levels = bars.flatMap((b) => (isStep(b.kind) ? [b.from, b.to] : [b.to]));
	const hi = Math.max(...levels);
	const loData = Math.min(...levels);
	const lo = loData - (hi - loData) * 0.9 - Math.abs(hi) * 0.01;
	const W = Math.max(boxW, 260);
	const H = fit && boxH > 0 ? Math.max(120, boxH - 18) : 220;
	const T = 18;
	const B = bars.some((b) => axisLines(b.label).length > 1) ? 41 : 30; // room for a two-line axis label
	const y = (v: number) => T + (H - T - B) * (1 - (v - lo) / (hi - lo || 1));
	const step = W / bars.length;
	const bw = Math.min(step * 0.56, 46);
	return (
		<div className={`${styles.chartWrap} ${fit ? styles.chartFit : ''}`} ref={boxRef}>
			<svg viewBox={`0 0 ${W} ${H}`} className={styles.svg} role="img" aria-label="Waterfall">
				{bars.map((b, i) => {
					const x = i * step + (step - bw) / 2;
					const top = y(Math.max(b.from, b.to));
					const h = Math.max(Math.abs(y(b.from) - y(b.to)), 2);
					const end = !isStep(b.kind);
					const rest = b.kind === 'residual';
					const v = b.v ?? 0;
					const fill = end
						? 'var(--ff-wf-end, #e8e2d4)'
						: rest
							? 'var(--ff-wf-rest, #b9b6ae)'
							: v >= 0
								? '#34c27a'
								: '#ef6b5b';
					return (
						<g key={b.label} className={styles.wfCol}>
							<title>{`${b.label}: ${b.v === null ? 'not available' : fmt(b.v, f)}`}</title>
							{b.v === null ? null : (
								<rect
									x={x}
									y={end ? y(b.to) : top}
									width={bw}
									height={end ? y(lo) - y(b.to) : h}
									rx={5}
									fill={fill}
									stroke={end ? 'rgba(20,20,30,0.18)' : 'none'}
								/>
							)}
							{i < bars.length - 1 ? (
								<line
									x1={x + bw}
									x2={(i + 1) * step + (step - bw) / 2}
									y1={y(b.to)}
									y2={y(b.to)}
									stroke="var(--ff-fg-muted)"
									strokeDasharray="2 3"
									strokeWidth={1}
								/>
							) : null}
							<text
								x={x + bw / 2}
								y={(end ? y(b.to) : top) - 5}
								textAnchor="middle"
								fontSize={11}
								fontWeight={650}
								fill={
									b.v === null || rest
										? 'var(--ff-fg-muted)'
										: end
											? 'var(--ff-title)'
											: v >= 0
												? '#1f8a55'
												: '#c43d2f'
								}
							>
								{b.v === null
									? 'n/a'
									: end
										? fmt(v, lf)
										: `${v >= 0 ? '+' : '−'}${fmt(Math.abs(v), lf)}`}
							</text>
							<text
								x={x + bw / 2}
								y={H - 10 - (axisLines(b.label).length - 1) * 11}
								textAnchor="middle"
								fontSize={10.5}
								fill={end ? 'var(--ff-title)' : 'var(--ff-fg-muted)'}
								fontWeight={end ? 650 : 400}
							>
								{axisLines(b.label).map((t, k) => (
									<tspan key={t} x={x + bw / 2} dy={k ? 11 : 0}>
										{t}
									</tspan>
								))}
							</text>
						</g>
					);
				})}
			</svg>
			{bars.some((b) => b.kind === 'residual') ? (
				<p className={styles.daNote}>
					Grey = unexplained: the gap left after the measured drivers.
				</p>
			) : null}
			{missing.length ? (
				<p className={styles.daNote}>
					Incomplete bridge: {missing.join(', ').toLowerCase()} not available.
				</p>
			) : null}
		</div>
	);
}

/** Model health (owner, 19 Nov 2026: "easier to understand, I want to see the accuracy"): per metric the promoted
 *  model's back-test accuracy (100 − WAPE) as a bar on a zoomed axis (stated under it), and whether another candidate
 *  of the same run scored better. Rows: label, engine, accuracy, wape, n, best_engine, best_accuracy. */
export function ModelHealth({ rows }: { rows: Row[] }) {
	if (!rows.length) return <p className={styles.empty}>No model run yet.</p>;
	const accs = rows.map((r) => num(r.accuracy) ?? 0);
	const lo = Math.max(0, Math.floor(Math.min(...accs)) - 1);
	return (
		<div className={styles.mh}>
			{rows.map((r) => {
				const a = num(r.accuracy) ?? 0;
				const b = num(r.best_accuracy);
				const better = b !== null && b > a;
				return (
					<div
						key={String(r.label)}
						className={styles.mhRow}
						title={`${r.label}: ${engineName(r.engine)} ${a.toFixed(2)}% accuracy (WAPE ${(num(r.wape) ?? 0).toFixed(2)}%) over ${String(r.n)} back-tests${b !== null ? `; best other: ${engineName(r.best_engine)} ${b.toFixed(2)}%` : ''}`}
					>
						<span className={styles.rowLabel}>{String(r.label)}</span>
						<span className={styles.mhTrack}>
							<i style={{ width: `${((a - lo) / (100 - lo || 1)) * 100}%` }} />
						</span>
						<b className={styles.mhVal}>{a.toFixed(1)}%</b>
						<span className={better ? styles.mhWarn : styles.mhOk}>
							{better
								? `another model scores +${(b - a).toFixed(2)} pt`
								: 'Most accurate of its run'}
						</span>
					</div>
				);
			})}
			<p className={styles.daNote}>
				Back-test accuracy = 100 − the average % error over the back-test months; the bars
				start at {lo}%. The chip: whether another candidate of the same run scored higher.
			</p>
		</div>
	);
}

/** Actual against plan as a bar with the plan as a marker (the D2 unit costs): green when the actual is on the good
 *  side of the plan. Rows: label, actual, plan, unit; `better` says which side is good. */
export function Bullet({ rows, f, better = 'down' }: { rows: Row[]; f: Fmt; better?: string }) {
	if (!rows.length) return <p className={styles.empty}>No rows for this period.</p>;
	const max =
		Math.max(...rows.flatMap((r) => [num(r.actual) ?? 0, num(r.plan) ?? 0])) * 1.15 || 1;
	return (
		<div className={`${styles.rows} ${styles.bullets}`}>
			{rows.map((r) => {
				const a = num(r.actual);
				const p = num(r.plan);
				const good = a !== null && p !== null && (better === 'down' ? a <= p : a >= p);
				return (
					<div
						key={String(r.label)}
						className={styles.bulletRow}
						title={`${r.label}: ${fmt(a, f)} vs plan ${fmt(p, f)}`}
					>
						<span className={styles.rowLabel}>{String(r.label)}</span>
						<span className={styles.bulletTrack}>
							<i
								className={good ? styles.barGood : styles.barBad}
								style={{ width: `${((a ?? 0) / max) * 100}%` }}
							/>
							{p !== null ? <b style={{ left: `${(p / max) * 100}%` }} /> : null}
						</span>
						<span className={styles.bulletVal}>
							<strong>
								{fmt(a, f)} <small>vs plan</small>
							</strong>
							<small>
								{fmt(p, f)} {String(r.unit ?? '')}
							</small>
						</span>
					</div>
				);
			})}
		</div>
	);
}

/** Dumbbell (design system, batch 2): per row the actual (a filled dot) against its reference (a ring: budget, last
 *  year, the peer median), joined by a thick line; dot, line and percentage are green when better, red when worse
 *  and ink within 1% (`better` per measure). The scale is the gap in % of each row's reference (the ring at 0%), so
 *  rows of any size compare. Rows: label, prev (the reference) and the actual in `current` or `value`. */
export function Dumbbell({
	rows,
	f,
	better = 'up',
	prevLabel = 'budget',
}: {
	rows: Row[];
	f: Fmt;
	better?: string;
	prevLabel?: string;
}) {
	const pts = rows
		.map((r) => ({ label: String(r.label), a: num(r.current ?? r.value), b: num(r.prev) }))
		.filter((r) => r.a !== null && r.b !== null) as { label: string; a: number; b: number }[];
	if (!pts.length) return <p className={styles.empty}>No rows for this period.</p>;
	// the scale is the gap in % of each row's own reference, the reference at 0%: entities of very different size
	// show their gaps side by side (on one money scale a 3% gap on 884 is a dot on its ring)
	const gap = (r: { a: number; b: number }) => (r.a - r.b) / Math.abs(r.b || 1);
	const m = Math.max(0.02, ...pts.map((r) => Math.abs(gap(r)))) * 1.25;
	const x = (d: number) => ((d + m) / (2 * m)) * 100;
	const ticks = [-m, -m / 2, 0, m / 2, m];
	return (
		<div className={styles.dbWrap}>
			<div className={styles.dbLegend}>
				<span>
					<i className={styles.dbDot} /> Actual
				</span>
				<span>
					<i className={styles.dbRing} />{' '}
					{prevLabel.charAt(0).toUpperCase() + prevLabel.slice(1)}
				</span>
			</div>
			{pts.map((r) => {
				const d = (r.a - r.b) / Math.abs(r.b || 1);
				const good = better === 'down' ? d <= 0 : d >= 0;
				const tone =
					Math.abs(d) < 0.01
						? 'var(--ff-title)'
						: good
							? 'var(--ff-ok-text)'
							: 'var(--ff-bad-text)';
				return (
					<div
						key={r.label}
						className={styles.dbRow}
						title={`${r.label}: ${fmt(r.a, f)} against ${prevLabel} ${fmt(r.b, f)}`}
					>
						<span className={styles.rowLabel}>{r.label}</span>
						<span className={styles.dbTrack}>
							{ticks.map((t) => (
								<em key={t} style={{ left: `${x(t)}%` }} />
							))}
							<b
								style={{
									left: `${Math.min(x(d), x(0))}%`,
									width: `${Math.abs(x(d) - x(0))}%`,
									background: tone,
								}}
							/>
							<i className={styles.dbRing} style={{ left: `${x(0)}%` }} />
							<i
								className={styles.dbDot}
								style={{ left: `${x(d)}%`, background: tone }}
							/>
						</span>
						<span className={styles.dbVal}>
							<strong>{fmt(r.a, f)}</strong>{' '}
							<small style={{ color: tone }}>
								{d > 0 ? '+' : d < 0 ? '−' : ''}
								{Math.abs(d * 100).toFixed(1)}%
							</small>
						</span>
					</div>
				);
			})}
			<div className={styles.dbScale}>
				{ticks.map((t) => (
					<small key={t} style={{ left: `${x(t)}%` }}>
						{t > 0 ? '+' : t < 0 ? '−' : ''}
						{Math.abs(t * 100).toFixed(1)}%
					</small>
				))}
			</div>
		</div>
	);
}

/** Commentary on material variances (the D2 reference): the variance and its amount, the accepted text or what is
 *  awaited, and the status as a chip. Rows: line, amount, status, text. */
export function Commentary({ rows, f }: { rows: Row[]; f: Fmt }) {
	if (!rows.length) return <p className={styles.empty}>No material variances in this period.</p>;
	// "Certified" (the Company Brain's WS4 fact, B-05) reads as accepted; "Certification pending" as awaited
	const tone = (s: string) =>
		s === 'Accepted' || s === 'Certified'
			? styles.chipAccepted
			: s === 'Owner input' || s === 'Certification pending'
				? styles.chipOwner
				: styles.chipDraft;
	return (
		<ul className={styles.comments}>
			{rows.map((r) => {
				const v = num(r.amount);
				return (
					<li key={`${String(r.line)}·${String(r.status)}`}>
						<b>
							{String(r.line)}{' '}
							{/* no value for a variance that is not current or in conflict: nothing is claimed */}
							{v === null ? null : (
								<span className={v >= 0 ? styles.good : styles.bad}>
									{v > 0 ? '+' : '−'}
									{fmt(Math.abs(v), f)}
								</span>
							)}
						</b>
						<span className={styles.commentText}>{String(r.text ?? '')}</span>
						<span className={`${styles.statusChip} ${tone(String(r.status))}`}>
							{String(r.status)}
						</span>
					</li>
				);
			})}
		</ul>
	);
}

// ---------------------------------------------------------------- driver analysis

/** The two-sided 5% critical t for n observations (n − 2 degrees of freedom), from the table. */
const tCrit = (n: number) =>
	n <= 4
		? 4.3
		: n <= 5
			? 3.18
			: n <= 6
				? 2.78
				: n <= 8
					? 2.45
					: n <= 12
						? 2.23
						: n <= 24
							? 2.07
							: 2.03;

/** Driver analysis (owner, 19 Nov 2026: "driver analysis on correlation tests, SHAP etc., per period and overall"):
 *  per driver its strongest correlation with the metric in the chosen window (Pearson r at the best lag of 0–2
 *  months, with a 5% t-test), the driver model's sensitivity (±1 sd) and the SHAP explanation of an approved
 *  forecast model (ShapDrivers). Correlation says what moves together, not
 *  what causes. Rows: kind (corr | sens), window, o, driver, lag, value, n, t. */
export function DriverAnalysis({
	rows,
	f,
	metric = 'EBITDA',
	shapFor,
}: {
	rows: Row[];
	f: Fmt;
	/** the metric the drivers are correlated with (the notes name it) */
	metric?: string;
	/** one metric's SHAP: the approved run of that prediction only */
	shapFor?: string;
}) {
	const corr = rows.filter((r) => r.kind === 'corr');
	const sens = rows.filter((r) => r.kind === 'sens');
	const windows = [...new Map(corr.map((r) => [String(r.window), num(r.o) ?? 0])).entries()].sort(
		(a, b) => a[1] - b[1],
	);
	const [tab, setTab] = useState<'corr' | 'sens' | 'shap'>(corr.length ? 'corr' : 'sens');
	const [win, setWin] = useState(
		windows.find(([w]) => w === '12 months')?.[0] ?? windows[0]?.[0] ?? '',
	);
	if (!rows.length) return <p className={styles.empty}>No driver data for this period.</p>;
	const shown = corr
		.filter((r) => String(r.window) === win)
		.sort((a, b) => Math.abs(num(b.value) ?? 0) - Math.abs(num(a.value) ?? 0));
	const bigS = Math.max(...sens.map((r) => Math.abs(num(r.value) ?? 0)), 1e-9);
	return (
		<div className={styles.treeWrap}>
			<div className={styles.daHead}>
				<div className={styles.treeSeg} role="tablist" aria-label="Analysis">
					<button
						type="button"
						role="tab"
						aria-selected={tab === 'corr'}
						className={tab === 'corr' ? styles.treeSegOn : undefined}
						onClick={() => setTab('corr')}
					>
						Correlation
					</button>
					<button
						type="button"
						role="tab"
						aria-selected={tab === 'sens'}
						className={tab === 'sens' ? styles.treeSegOn : undefined}
						onClick={() => setTab('sens')}
					>
						Sensitivity
					</button>
					<button
						type="button"
						role="tab"
						aria-selected={tab === 'shap'}
						className={tab === 'shap' ? styles.treeSegOn : undefined}
						onClick={() => setTab('shap')}
					>
						SHAP
					</button>
				</div>
				{tab === 'corr' ? (
					<div className={styles.treeSeg} role="radiogroup" aria-label="Period">
						{windows.map(([w]) => (
							<button
								key={w}
								type="button"
								role="radio"
								aria-checked={w === win}
								className={w === win ? styles.treeSegOn : undefined}
								onClick={() => setWin(w)}
							>
								{w === 'All months' ? 'All' : w}
							</button>
						))}
					</div>
				) : null}
			</div>
			{tab === 'shap' ? (
				<ShapDrivers prediction={shapFor} />
			) : tab === 'corr' ? (
				<div className={`${styles.rows} ${styles.rowsDiverging}`}>
					{shown.map((r) => {
						const v = num(r.value) ?? 0;
						const n = num(r.n) ?? 0;
						const sig = Math.abs(num(r.t) ?? 0) >= tCrit(n);
						const w = Math.max(Math.abs(v) * 50, 0.8);
						return (
							<div
								key={String(r.driver)}
								className={styles.row}
								title={`${r.driver}: r ${v.toFixed(2)} at lag ${r.lag} month(s), n ${n}, t ${(num(r.t) ?? 0).toFixed(2)} — ${sig ? 'significant at 5%' : 'not significant'}`}
							>
								<span className={styles.rowLabel}>
									{String(r.driver)}
									<small className={styles.daMeta}>
										{num(r.lag)
											? `${String(r.lag)} month${num(r.lag) === 1 ? '' : 's'} ahead`
											: 'same month'}
									</small>
								</span>
								<span className={styles.track}>
									<i className={styles.zero} style={{ left: '50%' }} />
									<i
										className={`${styles.bar} ${v >= 0 ? styles.daPos : styles.daNeg}`}
										style={{
											left: v < 0 ? `${50 - w}%` : '50%',
											width: `${w}%`,
											opacity: sig ? 1 : 0.45,
										}}
									/>
								</span>
								<span className={styles.rowVal}>
									{v > 0 ? '+' : ''}
									{v.toFixed(2)}
									{/* every row keeps the tick's room, so all bars share one zero line */}
									{sig ? (
										<small
											className={styles.daSig}
											title="Statistically significant (5% test)"
										>
											✓
										</small>
									) : (
										<small
											className={`${styles.daSig} ${styles.daSigOff}`}
											aria-hidden="true"
										>
											✓
										</small>
									)}
								</span>
							</div>
						);
					})}
					<p className={styles.daNote}>
						How strongly each driver moves with {metric} (correlation, −1 to +1), with
						the driver up to 2 months ahead; ✓ = statistically significant, faded = not.
						Moving together is not a cause.
					</p>
				</div>
			) : (
				<div className={`${styles.rows} ${styles.rowsDiverging}`}>
					{sens.map((r) => {
						const v = num(r.value) ?? 0;
						const w = Math.max((Math.abs(v) / bigS) * 50, 0.8);
						return (
							<div
								key={String(r.driver)}
								className={styles.row}
								title={`${r.driver}: ${fmt(v, f)} for +1 sd`}
							>
								<span className={styles.rowLabel}>{String(r.driver)}</span>
								<span className={styles.track}>
									<i className={styles.zero} style={{ left: '50%' }} />
									<i
										className={`${styles.bar} ${v >= 0 ? styles.barGood : styles.barBad}`}
										style={{
											left: v < 0 ? `${50 - w}%` : '50%',
											width: `${w}%`,
										}}
									/>
								</span>
								<span
									className={`${styles.rowVal} ${v >= 0 ? styles.good : styles.bad}`}
								>
									{v > 0 ? '+' : ''}
									{fmt(v, f)}
								</span>
							</div>
						);
					})}
					<p className={styles.daNote}>
						{sens.length
							? `FY ${metric} for +1 standard deviation of each driver, the driver model (in the metric's unit).`
							: `No driver model for ${metric}: no sensitivity.`}
					</p>
				</div>
			)}
		</div>
	);
}

/** A Sankey of the income statement (owner, 19 Nov 2026): flows from each revenue account into revenue, then out to
 *  the costs and on to EBITDA and net income. Rows: source, target, value (positive), kind (`in` a revenue account,
 *  `cost` money leaving, `profit` what is left). Ink carries what is left, red marks costs, slate the revenue
 *  streams; the last profit node (net income) is the one thing in the accent. */
export function Sankey({ rows, f }: { rows: Row[]; f: Fmt }) {
	const [boxRef, boxW, boxH] = useBoxWidth(520);
	const fit = useContext(FitContext);
	const links = rows
		.map((r) => ({
			s: String(r.source),
			t: String(r.target),
			v: num(r.value) ?? 0,
			kind: String(r.kind ?? 'profit'),
		}))
		.filter((l) => l.v > 0)
		// on a narrow tile (a phone) the flow starts at revenue: the revenue accounts need room for their names
		.filter((l) => boxW >= 520 || l.kind !== 'in');
	if (!links.length) return <p className={styles.empty}>No rows for this period.</p>;
	// the columns: a node sits one column right of the node that feeds it
	const depth = new Map<string, number>();
	for (const l of links) {
		if (!depth.has(l.s)) depth.set(l.s, 0);
		depth.set(l.t, Math.max(depth.get(l.t) ?? 0, (depth.get(l.s) ?? 0) + 1));
	}
	const names = [...depth.keys()];
	const inV = (n: string) => links.filter((l) => l.t === n).reduce((a, l) => a + l.v, 0);
	const outV = (n: string) => links.filter((l) => l.s === n).reduce((a, l) => a + l.v, 0);
	const value = new Map(names.map((n) => [n, Math.max(inV(n), outV(n))]));
	const kindOf = new Map<string, string>();
	for (const l of links) {
		if (!kindOf.has(l.t)) kindOf.set(l.t, l.kind);
		if (!kindOf.has(l.s)) kindOf.set(l.s, l.kind === 'in' ? 'in' : 'profit');
	}
	const cols = Math.max(...depth.values()) + 1;
	const W = Math.max(boxW, 300);
	const H = fit && boxH > 0 ? Math.max(160, boxH - 6) : 300;
	const nodeW = 8;
	const gap = 10;
	const labelRoom = Math.min(118, W * 0.24);
	const left = labelRoom;
	const right = labelRoom;
	const colX = (d: number) => left + ((W - left - right - nodeW) * d) / Math.max(1, cols - 1);
	const byCol = Array.from({ length: cols }, (_, d) => names.filter((n) => depth.get(n) === d));
	const k = Math.min(
		...byCol.map((list) => {
			const total = list.reduce((a, n) => a + (value.get(n) ?? 0), 0);
			return (H - 16 - gap * Math.max(0, list.length - 1)) / (total || 1);
		}),
	);
	const pos = new Map<string, { x: number; y: number; h: number }>();
	byCol.forEach((list, d) => {
		const used =
			list.reduce((a, n) => a + (value.get(n) ?? 0) * k, 0) + gap * (list.length - 1);
		let y = (H - used) / 2;
		for (const n of list) {
			const h = Math.max(2, (value.get(n) ?? 0) * k);
			pos.set(n, { x: colX(d), y, h });
			y += h + gap;
		}
	});
	const outAt = new Map<string, number>();
	const inAt = new Map<string, number>();
	const last = names
		.filter((n) => kindOf.get(n) === 'profit' && !links.some((l) => l.s === n))
		.pop();
	const fill = (n: string) =>
		n === last
			? 'var(--ff-accent, #F2DC3B)'
			: kindOf.get(n) === 'cost'
				? '#ef6b5b'
				: kindOf.get(n) === 'in'
					? 'var(--ff-series-3, #7d8da3)'
					: 'var(--ff-series-1, #1c1c1f)';
	return (
		<div className={`${styles.chartWrap} ${fit ? styles.chartFit : ''}`} ref={boxRef}>
			<svg
				viewBox={`0 0 ${W} ${H}`}
				className={styles.svg}
				role="img"
				aria-label="Income statement flow"
			>
				{links.map((l) => {
					const a = pos.get(l.s)!;
					const b = pos.get(l.t)!;
					const t = l.v * k;
					const y0 = a.y + (outAt.get(l.s) ?? 0);
					const y1 = b.y + (inAt.get(l.t) ?? 0);
					outAt.set(l.s, (outAt.get(l.s) ?? 0) + t);
					inAt.set(l.t, (inAt.get(l.t) ?? 0) + t);
					const x0 = a.x + nodeW;
					const x1 = b.x;
					const mx = (x0 + x1) / 2;
					const color =
						l.kind === 'cost'
							? '#ef6b5b'
							: l.kind === 'in'
								? 'var(--ff-series-3, #7d8da3)'
								: 'var(--ff-series-1, #1c1c1f)';
					return (
						<path
							key={`${l.s}>${l.t}`}
							d={`M${x0},${y0} C${mx},${y0} ${mx},${y1} ${x1},${y1} L${x1},${y1 + t} C${mx},${y1 + t} ${mx},${y0 + t} ${x0},${y0 + t} Z`}
							fill={color}
							fillOpacity={l.kind === 'profit' ? 0.16 : 0.26}
						>
							<title>{`${l.s} → ${l.t}: ${fmt(l.v, f)}`}</title>
						</path>
					);
				})}
				{names.map((n) => {
					const p = pos.get(n)!;
					const d = depth.get(n) ?? 0;
					// labels outside the outer columns, to the right of the nodes in between
					const atLeft = d === 0;
					const tx = atLeft ? p.x - 6 : p.x + nodeW + 6;
					const short = n.length > 22 ? `${n.slice(0, 21)}…` : n;
					// on a phone the costs between the outer columns keep their label in the tooltip and the statement
					if (boxW < 520 && kindOf.get(n) === 'cost' && d < cols - 1)
						return (
							<rect
								key={n}
								x={p.x}
								y={p.y}
								width={nodeW}
								height={p.h}
								rx={2}
								fill={fill(n)}
							>
								<title>{`${n}: ${fmt(value.get(n) ?? 0, f)}`}</title>
							</rect>
						);
					return (
						<g key={n}>
							<rect
								x={p.x}
								y={p.y}
								width={nodeW}
								height={p.h}
								rx={2}
								fill={fill(n)}
							/>
							<text
								x={tx}
								y={p.y + p.h / 2 - (p.h > 18 ? 2 : -3)}
								textAnchor={atLeft ? 'end' : 'start'}
								fontSize={10.5}
								fontWeight={kindOf.get(n) === 'profit' ? 650 : 450}
								fill="var(--ff-title)"
								// a halo in the card's colour keeps a label readable over the flows
								stroke="var(--ff-surface-2, #f4f4f6)"
								strokeWidth={3}
								paintOrder="stroke"
							>
								<title>{`${n}: ${fmt(value.get(n) ?? 0, f)}`}</title>
								{short}
							</text>
							{p.h > 18 ? (
								<text
									x={tx}
									y={p.y + p.h / 2 + 10}
									textAnchor={atLeft ? 'end' : 'start'}
									fontSize={10}
									fill="var(--ff-fg-muted)"
									stroke="var(--ff-surface-2, #f4f4f6)"
									strokeWidth={3}
									paintOrder="stroke"
								>
									{fmt(value.get(n) ?? 0, f)}
								</text>
							) : null}
						</g>
					);
				})}
			</svg>
		</div>
	);
}

/** Box plots, one row per metric (owner, 19 Nov 2026: "box plots with an indicator of our company"): whiskers P10–P90,
 *  the box P25–P75 with the median, and the company as a marker in the accent with its value, in green when it is on
 *  the favourable side of the median and red when not. Each row has its own scale (the metrics differ in range); the
 *  favourable direction is shown at the row's end. Rows: label, p10, p25, median, p75, p90, value, better (up|down). */
export function BoxPlot({ rows, f }: { rows: Row[]; f: Fmt }) {
	const [shown, setShown] = useState<Evidence | null>(null);
	if (!rows.length) return <p className={styles.empty}>No rows for this period.</p>;
	return (
		<div className="flex h-full flex-col justify-around gap-1" role="list">
			{shown ? <EvidencePopup evidence={shown} onClose={() => setShown(null)} /> : null}
			{rows.map((r) => {
				const q = ['p10', 'p25', 'median', 'p75', 'p90'].map((k) => num(r[k]));
				const v = num(r.value);
				if (q.some((x) => x === null)) return null;
				const [p10, p25, med, p75, p90] = q as number[];
				// where lower is better P90 sits below P10: the scale runs over all five and the company, whatever order
				const lo0 = Math.min(p10, p90, v ?? p10);
				const hi0 = Math.max(p10, p90, v ?? p90);
				const pad = (hi0 - lo0) * 0.08 || 1;
				const lo = lo0 - pad;
				const hi = hi0 + pad;
				const x = (n: number) => `${((n - lo) / (hi - lo)) * 100}%`;
				const up = String(r.better ?? 'up') !== 'down';
				const good = v !== null && (up ? v >= med : v <= med);
				return (
					<div
						key={String(r.label)}
						role="listitem"
						onClick={
							asEvidence(r.evidence)
								? () => setShown(asEvidence(r.evidence))
								: undefined
						}
						className={`grid grid-cols-[minmax(96px,34%)_1fr_auto] items-center gap-3 rounded-[8px] ${r.evidence ? 'cursor-pointer hover:bg-[rgba(28,28,31,0.04)]' : ''}`}
						title={`${r.label}: P10 ${fmt(p10, f)} · P25 ${fmt(p25, f)} · median ${fmt(med, f)} · P75 ${fmt(p75, f)} · P90 ${fmt(p90, f)}${v !== null ? ` · Corvane ${fmt(v, f)}` : ''}`}
					>
						<span className="line-clamp-2 text-[12px] leading-tight text-[var(--ff-title)]">
							{String(r.label)}
						</span>
						<span className="relative h-5">
							<i
								className="absolute top-1/2 h-px -translate-y-1/2 bg-[var(--ff-fg-muted,#8a8c92)]"
								style={{
									left: x(Math.min(p10, p90)),
									width: `calc(${x(Math.max(p10, p90))} - ${x(Math.min(p10, p90))})`,
								}}
							/>
							<i
								className="absolute top-1/2 h-2 w-px -translate-y-1/2 bg-[var(--ff-fg-muted,#8a8c92)]"
								style={{ left: x(p10) }}
							/>
							<i
								className="absolute top-1/2 h-2 w-px -translate-y-1/2 bg-[var(--ff-fg-muted,#8a8c92)]"
								style={{ left: x(p90) }}
							/>
							<i
								className="absolute top-[3px] bottom-[3px] rounded-[4px] border border-[rgba(28,28,31,0.25)] bg-[rgba(125,141,163,0.28)]"
								style={{
									left: x(Math.min(p25, p75)),
									width: `calc(${x(Math.max(p25, p75))} - ${x(Math.min(p25, p75))})`,
								}}
							/>
							<i
								className="absolute top-[3px] bottom-[3px] w-[2px] bg-[var(--ff-series-1,#1c1c1f)]"
								style={{ left: x(med) }}
							/>
							{v !== null ? (
								<i
									className="absolute -top-[2px] -bottom-[2px] w-[3px] -translate-x-1/2 rounded-full bg-[var(--ff-accent,#F2DC3B)] shadow-[0_0_0_1.5px_rgba(28,28,31,0.55)]"
									style={{ left: x(v) }}
								/>
							) : null}
						</span>
						<span className="flex min-w-[64px] items-center justify-end gap-1 text-[12px] font-semibold tabular-nums">
							<span
								className={
									v === null
										? 'text-[var(--ff-fg-muted)]'
										: good
											? 'text-[#157347]'
											: 'text-[#b42318]'
								}
							>
								{v === null ? '—' : fmt(v, f)}
							</span>
							<span
								className="text-[10px] font-normal text-[var(--ff-fg-muted)]"
								title={up ? 'Higher is better' : 'Lower is better'}
							>
								{up ? '↑' : '↓'}
							</span>
						</span>
					</div>
				);
			})}
		</div>
	);
}

// ---------------------------------------------------------------- design system batch 2 (owner, 22 Nov 2026)

/** PairedBars: two values on one row, overlaid: the larger hatched behind, the smaller solid in front (owner,
 *  20 Nov 2026); both values beside them, the first in ink. Rows: label, value (the first, e.g. open) and second (e.g.
 *  overdue); `names` says what they are. */
export function PairedBars({ rows, f, names }: { rows: Row[]; f: Fmt; names: [string, string] }) {
	const pts = rows.map((r) => ({
		label: String(r.label),
		a: num(r.value) ?? 0,
		b: num(r.second) ?? 0,
	}));
	if (!pts.length) return <p className={styles.empty}>No rows for this period.</p>;
	const max = Math.max(...pts.flatMap((p) => [p.a, p.b])) || 1;
	return (
		<div className={styles.pbWrap}>
			<div className={styles.dbLegend}>
				<span>
					<i className={styles.pbKeyA} /> {names[0]}
				</span>
				<span>
					<i className={styles.pbKeyB} /> {names[1]}
				</span>
			</div>
			{pts.map((p) => {
				const big = p.a >= p.b ? 'a' : 'b';
				const bar = (k: 'a' | 'b', front: boolean) => (
					<i
						className={`${k === 'a' ? styles.pbA : styles.pbB} ${front ? styles.pbFront : styles.pbBack}`}
						style={{ width: `${((k === 'a' ? p.a : p.b) / max) * 100}%` }}
					/>
				);
				return (
					<div
						key={p.label}
						className={styles.pbRow}
						title={`${p.label}: ${names[0]} ${fmt(p.a, f)}, ${names[1]} ${fmt(p.b, f)}`}
					>
						<span className={styles.rowLabel}>{p.label}</span>
						<span className={styles.pbTrack}>
							{bar(big, false)}
							{bar(big === 'a' ? 'b' : 'a', true)}
						</span>
						<span className={styles.dbVal}>
							<strong>{fmt(p.a, f)}</strong> <small>{fmt(p.b, f)}</small>
						</span>
					</div>
				);
			})}
		</div>
	);
}

/** DotWaterfall: the bridge in dots. One dot is a stated unit; the start and end columns stand on a stated base (not
 *  zero), each step goes up in green or down in red from where the last one ended, its value above. Rows: step, value,
 *  kind (start, delta, end). */
export function DotWaterfall({ rows, f }: { rows: Row[]; f: Fmt }) {
	if (!rows.length) return <p className={styles.empty}>No rows for this period.</p>;
	const steps: { label: string; v: number; kind: string; from: number; to: number }[] = [];
	let run = 0;
	for (const r of rows) {
		const v = num(r.value) ?? 0;
		const kind = String(r.kind);
		if (kind === 'start') {
			run = v;
			steps.push({ label: String(r.step), v, kind, from: 0, to: v });
		} else if (kind === 'delta') {
			steps.push({ label: String(r.step), v, kind, from: run, to: run + v });
			run += v;
		} else steps.push({ label: String(r.step), v, kind, from: 0, to: v });
	}
	const deltas = steps.filter((s) => s.kind === 'delta').map((s) => Math.abs(s.v));
	const raw = Math.max(...deltas, 1) / 8;
	const mag = 10 ** Math.floor(Math.log10(raw));
	const unit = [1, 2, 2.5, 5, 10].map((k) => k * mag).find((u) => u >= raw) ?? raw;
	const lo = Math.min(...steps.flatMap((s) => (s.kind === 'delta' ? [s.from, s.to] : [s.to])));
	const base = Math.floor(lo / unit - 2) * unit;
	// a step of zero has no dot; a step smaller than half a dot draws one hollow dot (it exists, but is under a unit)
	const dots = (a: number, b: number) => Math.round(Math.abs(b - a) / unit);
	const top = Math.max(...steps.map((s) => (s.kind === 'delta' ? Math.max(s.from, s.to) : s.to)));
	const rowsN = Math.round((top - base) / unit) + 1;
	return (
		<div className={styles.dwWrap}>
			<p className={styles.dwNote}>
				One dot = {fmt(unit, f)} · the totals stand on {fmt(base, f)}, not zero
			</p>
			<div
				className={styles.dwGrid}
				style={{ gridTemplateRows: `repeat(${rowsN}, 1fr) auto auto` }}
			>
				{steps.map((s, i) => {
					const lowV = s.kind === 'delta' ? Math.min(s.from, s.to) : base;
					const highV = s.kind === 'delta' ? Math.max(s.from, s.to) : s.to;
					const n = s.kind === 'delta' ? dots(s.from, s.to) : dots(base, s.to);
					const rowEnd = rowsN - Math.round((lowV - base) / unit) + 1;
					const tone =
						s.kind !== 'delta'
							? 'var(--ff-title)'
							: s.v >= 0
								? 'var(--ff-ok-text)'
								: 'var(--ff-bad-text)';
					return (
						<div key={s.label} style={{ display: 'contents' }}>
							<span
								className={styles.dwVal}
								style={{
									gridColumn: i + 1,
									gridRow: Math.max(1, rowEnd - Math.max(n, 1) - 1),
									color: tone,
								}}
							>
								{s.kind === 'delta' && s.v >= 0 ? '+' : ''}
								{fmt(s.v, f)}
							</span>
							<span
								className={styles.dwCol}
								style={{
									gridColumn: i + 1,
									gridRow: `${rowEnd - Math.max(n, 1)} / ${rowEnd}`,
								}}
								title={`${s.label}: ${fmt(s.v, f)} (${fmt(highV - (s.kind === 'delta' ? lowV : 0), f)})`}
							>
								{n === 0 && s.v !== 0 ? (
									<i
										style={{
											background: 'transparent',
											boxShadow: `inset 0 0 0 1.5px ${tone}`,
										}}
									/>
								) : (
									Array.from({ length: n }, (_, k) => (
										<i key={k} style={{ background: tone }} />
									))
								)}
							</span>
							<span
								className={styles.dwLabel}
								style={{ gridColumn: i + 1, gridRow: rowsN + 2 }}
							>
								{s.label}
							</span>
						</div>
					);
				})}
			</div>
		</div>
	);
}

/** PeerSlope: us against the peers between the first and the latest period of one measure: a line per peer, green
 *  when it improved and red when it worsened, us thick in yellow; names and values at the ends, spread so they never
 *  overlap; the measure picked above (the heat map's facets). Rows: the heat map's rows with `evidence.sides` (us
 *  first, the peer second, each with its value). */
export function PeerSlope({ rows, f, better = 'up' }: { rows: Row[]; f: Fmt; better?: string }) {
	const facets = [...new Set(rows.map((r) => String(r.facet ?? '')))];
	const [facet, setFacet] = useState(facets[0] ?? '');
	const own = rows.filter((r) => String(r.facet ?? '') === facet);
	const cols = [...new Set(own.map((r) => String(r.col)))];
	if (cols.length < 2) return <p className={styles.empty}>Needs two periods to draw.</p>;
	const [c0, c1] = [cols[0]!, cols[cols.length - 1]!];
	type Side = { who: string; value: number };
	const sides = (r: Row) =>
		((r.evidence as { sides?: Side[] } | undefined)?.sides ?? []) as Side[];
	const at = (who: string, col: string, i: 0 | 1) => {
		const r = own.find((x) => String(x.col) === col && (i === 0 || String(x.row) === who));
		const s = r ? sides(r)[i] : undefined;
		return s && typeof s.value === 'number' ? s.value : null;
	};
	const us = String(sides(own[0]!)[0]?.who ?? 'Us');
	const lines = [
		...[...new Set(own.map((r) => String(r.row)))].map((who) => ({
			who,
			a: at(who, c0, 1),
			b: at(who, c1, 1),
			us: false,
		})),
		{ who: us, a: at(us, c0, 0), b: at(us, c1, 0), us: true },
	].filter((l) => l.a !== null && l.b !== null) as {
		who: string;
		a: number;
		b: number;
		us: boolean;
	}[];
	const vals = lines.flatMap((l) => [l.a, l.b]);
	const lo = Math.min(0, ...vals);
	const hi = Math.max(0, ...vals);
	// wide and low: the peers tile is a short card on the fit grid
	const W = 620;
	const H = 150;
	const y = (v: number) => 10 + (1 - (v - lo) / (hi - lo || 1)) * (H - 20);
	const spread = (side: 'a' | 'b') => {
		const ys = lines.map((l, i) => ({ i, y: y(l[side]) })).sort((p, q) => p.y - q.y);
		for (let k = 1; k < ys.length; k++) ys[k]!.y = Math.max(ys[k]!.y, ys[k - 1]!.y + 11);
		const out: number[] = [];
		for (const p of ys) out[p.i] = p.y;
		return out;
	};
	const la = spread('a');
	const lb = spread('b');
	return (
		<div className={styles.psWrap}>
			<div className={styles.psFacets} role="tablist">
				{facets.map((x) => (
					<button
						key={x}
						type="button"
						role="tab"
						aria-selected={x === facet}
						className={x === facet ? styles.psOn : styles.ps}
						onClick={() => setFacet(x)}
					>
						{x}
					</button>
				))}
			</div>
			<svg
				viewBox={`0 0 ${W} ${H + 18}`}
				className={styles.psSvg}
				role="img"
				aria-label={`${facet}: ${c0} to ${c1}`}
			>
				<line
					x1={190}
					x2={W - 190}
					y1={y(0)}
					y2={y(0)}
					stroke="var(--ff-chart-grid)"
					strokeDasharray="4 4"
				/>
				<text
					x={190}
					y={H + 14}
					textAnchor="middle"
					fontSize="11"
					fill="var(--ff-chart-label)"
				>
					{c0}
				</text>
				<text
					x={W - 190}
					y={H + 14}
					textAnchor="middle"
					fontSize="11"
					fill="var(--ff-chart-label)"
				>
					{c1}
				</text>
				{lines.map((l, i) => {
					const good = better === 'down' ? l.b <= l.a : l.b >= l.a;
					const c = l.us
						? 'var(--ff-series-2)'
						: good
							? 'var(--ff-ok-text)'
							: 'var(--ff-bad-text)';
					return (
						<g key={l.who} opacity={l.us ? 1 : 0.85}>
							<line
								x1={190}
								x2={W - 190}
								y1={y(l.a)}
								y2={y(l.b)}
								stroke={c}
								strokeWidth={l.us ? 4 : 1.6}
							/>
							<circle cx={190} cy={y(l.a)} r={l.us ? 5 : 3} fill={c} />
							<circle cx={W - 190} cy={y(l.b)} r={l.us ? 5 : 3} fill={c} />
							<text
								x={182}
								y={la[i]! + 4}
								textAnchor="end"
								fontSize="10"
								fontWeight={l.us ? 700 : 400}
								fill="var(--ff-title)"
							>
								{l.who} {fmt(l.a, f)}
							</text>
							<text
								x={W - 182}
								y={lb[i]! + 4}
								fontSize="10"
								fontWeight={l.us ? 700 : 400}
								fill="var(--ff-title)"
							>
								{fmt(l.b, f)} {l.who}
							</text>
						</g>
					);
				})}
			</svg>
		</div>
	);
}

/** CycleTimeline: cycles over the months, each a glass pill from start to end filled with its progress (green when
 *  done, red when late or blocked), the month names above and a dashed Today line. Rows: process, start, finish,
 *  done, n, state, today. */
export function CycleTimeline({ rows }: { rows: Row[] }) {
	const items = rows
		.map((r) => ({
			name: String(r.process),
			s: Date.parse(String(r.start)),
			e: Date.parse(String(r.finish)),
			p: (num(r.done) ?? 0) / Math.max(1, num(r.n) ?? 1),
			state: String(r.state ?? ''),
			label: String(r.progress ?? ''),
		}))
		.filter((x) => !Number.isNaN(x.s) && !Number.isNaN(x.e));
	if (!items.length) return <p className={styles.empty}>No cycles yet.</p>;
	const today = Date.parse(String(rows[0]?.today ?? ''));
	const lo = Math.min(...items.map((x) => x.s), Number.isNaN(today) ? Infinity : today);
	const hi = Math.max(...items.map((x) => x.e), Number.isNaN(today) ? -Infinity : today);
	const pos = (t: number) => ((t - lo) / (hi - lo || 1)) * 100;
	const months: number[] = [];
	const d = new Date(lo);
	d.setUTCDate(1);
	while (d.getTime() <= hi) {
		if (d.getTime() >= lo) months.push(d.getTime());
		d.setUTCMonth(d.getUTCMonth() + 1);
	}
	return (
		<div className={styles.tlWrap}>
			<div className={styles.tlHead}>
				<span />
				<span className={styles.tlAxis}>
					{months.map((m) => (
						<small key={m} style={{ left: `${pos(m)}%` }}>
							{fmtMonth(new Date(m).toISOString().slice(0, 10))}
						</small>
					))}
				</span>
			</div>
			{items.map((x) => {
				const tone =
					x.state === 'Done'
						? 'var(--ff-ok-text)'
						: /late|blocked/i.test(x.state)
							? 'var(--ff-bad-text)'
							: 'var(--ff-series-3)';
				return (
					<div
						key={x.name}
						className={styles.tlRow}
						title={`${x.name}: ${x.label} · ${x.state}`}
					>
						<span className={styles.rowLabel}>{x.name}</span>
						<span className={styles.tlTrack}>
							{!Number.isNaN(today) && <em style={{ left: `${pos(today)}%` }} />}
							<b
								style={{
									left: `${pos(x.s)}%`,
									width: `${Math.max(2, pos(x.e) - pos(x.s))}%`,
								}}
							>
								<i style={{ width: `${x.p * 100}%`, background: tone }} />
							</b>
						</span>
					</div>
				);
			})}
			{!Number.isNaN(today) && <p className={styles.dwNote}>Dashed line: today</p>}
		</div>
	);
}
