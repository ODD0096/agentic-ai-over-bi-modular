// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

/* The FP&A cockpit kit (owner decision, 17 Nov 2026): widget card, KPI strip, rows of bars, a line chart with area,
   dashed series, a P10–P90 band and a "Today" marker, a ring, and the labelled empty slot. Every figure it draws is a
   row of a tile the API returned, or arithmetic on such rows stated on the widget. */

import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { fmt, ToggleLegend, useOff, type Fmt, type Row } from '@/components/packs/charts';
import type { Tile } from '@/components/packs/tiles';
import c from '@/components/fpaCockpit/cockpit.module.css';

export type CockpitDash = {
	id: string;
	title: string;
	subtitle?: string | null;
	question?: string;
	period: string;
	period_label: string;
	windows: Record<string, string>;
	filters: Record<string, string>;
	badges?: { label: string; value: string }[];
	tiles: Tile[];
	tenant?: { display_name?: string };
};

export const n = (v: unknown): number | null => {
	if (v === null || v === undefined || v === '') return null;
	const x = typeof v === 'number' ? v : Number(v);
	return Number.isFinite(x) ? x : null;
};
export const s = (v: unknown): string => (v === null || v === undefined ? '' : String(v));
/** a signed figure: "+304", "−84" */
export const signed = (v: unknown, f: Fmt = 'number'): string => {
	const x = n(v);
	if (x === null) return '—';
	return `${x > 0 ? '+' : ''}${fmt(x, f)}`;
};
/** green when the move is favourable, red when not (better: up or down) */
export const tone = (v: unknown, better: string | null | undefined = 'up'): string => {
	const x = n(v);
	if (x === null || x === 0 || !better) return '';
	return x > 0 === (better !== 'down') ? c.good : c.bad;
};
export const monthLabel = (iso: string): string => {
	const d = new Date(`${iso.slice(0, 10)}T00:00:00Z`);
	if (Number.isNaN(d.getTime())) return iso;
	return `${d.toLocaleString('en', { month: 'short', timeZone: 'UTC' })}-${String(d.getUTCFullYear()).slice(2)}`;
};
export const tileOf = (d: CockpitDash | null, id: string): Tile | undefined =>
	d?.tiles.find((t) => t.id === id);
export const rowsOf = (d: CockpitDash | null, id: string): Row[] => tileOf(d, id)?.rows ?? [];

// ---------------------------------------------------------------------------------------------------------- size hook

function useWidth<T extends HTMLElement>(): [React.RefObject<T | null>, number] {
	const ref = useRef<T | null>(null);
	const [w, setW] = useState(0);
	useLayoutEffect(() => {
		const el = ref.current;
		if (!el) return;
		setW(el.clientWidth);
		const ro = new ResizeObserver(() => setW(el.clientWidth));
		ro.observe(el);
		return () => ro.disconnect();
	}, []);
	return [ref, w];
}

// ---------------------------------------------------------------------------------------------------------- line chart

export type Series = {
	name: string;
	points: { x: string; y: number | null }[];
	color: string;
	dashed?: boolean;
	area?: boolean;
	width?: number;
};

function smooth(pts: [number, number][]): string {
	if (pts.length < 2) return pts.length ? `M${pts[0][0]},${pts[0][1]}` : '';
	let d = `M${pts[0][0]},${pts[0][1]}`;
	for (let i = 0; i < pts.length - 1; i++) {
		const p0 = pts[i - 1] ?? pts[i];
		const p1 = pts[i];
		const p2 = pts[i + 1];
		const p3 = pts[i + 2] ?? p2;
		const c1x = p1[0] + (p2[0] - p0[0]) / 6;
		const c1y = p1[1] + (p2[1] - p0[1]) / 6;
		const c2x = p2[0] - (p3[0] - p1[0]) / 6;
		const c2y = p2[1] - (p3[1] - p1[1]) / 6;
		d += ` C${c1x},${c1y} ${c2x},${c2y} ${p2[0]},${p2[1]}`;
	}
	return d;
}

export function LineChart({
	series,
	band,
	today,
	height = 180,
	f = 'number',
	unit,
	compact = false,
	zero = false,
	hline,
	legend = !compact,
}: {
	series: Series[];
	/** a shaded band between two series (e.g. the forecast's P10–P90), named "Likely range" unless it says otherwise */
	band?: {
		lo: { x: string; y: number | null }[];
		hi: { x: string; y: number | null }[];
		color: string;
		label?: string;
	};
	/** the legend with its ticks above the chart (owner decision, 19 Nov 2026): each series can be switched off */
	legend?: boolean;
	/** the "Today" marker: the last closed month */
	today?: string;
	height?: number;
	f?: Fmt;
	unit?: string;
	compact?: boolean;
	/** start the axis at zero (else around the data) */
	zero?: boolean;
	/** a horizontal reference line (e.g. budget used up at zero) */
	hline?: { y: number; color: string; label?: string };
}) {
	const [ref, w] = useWidth<HTMLDivElement>();
	const [off, toggle] = useOff();
	const bandLabel = band?.label ?? 'Likely range';
	const items = [
		...series.map((s2) => ({ label: s2.name, color: s2.color, dashed: s2.dashed })),
		...(band ? [{ label: bandLabel, color: band.color, band: true }] : []),
		...(hline?.label ? [{ label: hline.label, color: hline.color }] : []),
	];
	const xs = Array.from(
		new Set([
			...series.flatMap((s2) => s2.points.map((p) => p.x)),
			...(band ? band.lo.map((p) => p.x) : []),
		]),
	).sort();
	const ys = [
		...series.flatMap((s2) => s2.points.map((p) => p.y)),
		...(band ? [...band.lo, ...band.hi].map((p) => p.y) : []),
		...(hline ? [hline.y] : []),
	].filter((y): y is number => y !== null && Number.isFinite(y));
	if (!xs.length || !ys.length) return <p className={c.empty}>No rows for this period.</p>;
	let lo = Math.min(...ys);
	let hi = Math.max(...ys);
	if (zero) lo = Math.min(0, lo);
	const pad = (hi - lo || Math.abs(hi) || 1) * 0.08;
	lo -= pad;
	hi += pad;
	const left = compact ? 18 : 46;
	const right = compact ? 18 : 12;
	const top = compact ? 6 : 18;
	const bottom = compact ? 16 : 24;
	const W = Math.max(w, 120);
	const H = height;
	const X = (x: string) =>
		left + (xs.indexOf(x) / Math.max(1, xs.length - 1)) * (W - left - right);
	const Y = (y: number) => top + (1 - (y - lo) / (hi - lo)) * (H - top - bottom);
	const ticks = compact ? [] : [hi - pad, (hi + lo) / 2, lo + pad];
	const step = Math.max(1, Math.ceil(xs.length / (W / (compact ? 48 : 64))));
	const pathOf = (pts: { x: string; y: number | null }[]) =>
		smooth(pts.filter((p) => p.y !== null).map((p) => [X(p.x), Y(p.y as number)]));
	return (
		<div ref={ref} style={{ width: '100%', minWidth: 0 }}>
			{legend && items.length > 1 ? (
				<ToggleLegend items={items} off={off} onToggle={toggle} />
			) : null}
			{w > 0 && (
				<svg
					width={W}
					height={H}
					role="img"
					aria-label={series.map((s2) => s2.name).join(', ')}
				>
					{ticks.map((t) => (
						<g key={t}>
							<line
								x1={left}
								x2={W - right}
								y1={Y(t)}
								y2={Y(t)}
								stroke="rgba(0,0,0,0.06)"
								strokeDasharray="3 4"
							/>
							<text
								x={left - 6}
								y={Y(t) + 4}
								fontSize={10.5}
								textAnchor="end"
								fill="var(--c-muted)"
							>
								{fmt(t, f)}
							</text>
						</g>
					))}
					{unit && !compact && (
						<text
							x={left - 6}
							y={10}
							fontSize={10}
							textAnchor="end"
							fill="var(--c-muted)"
						>
							{unit}
						</text>
					)}
					{band && !off.has(bandLabel) && (
						<path
							d={`${pathOf(band.hi)} L${[...band.lo]
								.filter((p) => p.y !== null)
								.reverse()
								.map((p) => `${X(p.x)},${Y(p.y as number)}`)
								.join(' L')} Z`}
							fill={band.color}
							stroke="none"
						/>
					)}
					{hline && !(hline.label && off.has(hline.label)) && (
						<line
							x1={left}
							x2={W - right}
							y1={Y(hline.y)}
							y2={Y(hline.y)}
							stroke={hline.color}
							strokeWidth={1.5}
						/>
					)}
					{series.map((s2) => {
						if (off.has(s2.name)) return null;
						const pts = s2.points.filter((p) => p.y !== null);
						if (!pts.length) return null;
						const d = pathOf(pts);
						return (
							<g key={s2.name}>
								{s2.area && (
									<path
										d={`${d} L${X(pts[pts.length - 1].x)},${H - bottom} L${X(pts[0].x)},${H - bottom} Z`}
										fill={s2.color}
										opacity={0.22}
									/>
								)}
								<path
									d={d}
									fill="none"
									stroke={s2.color}
									strokeWidth={s2.width ?? (s2.dashed ? 1.5 : 2)}
									strokeDasharray={s2.dashed ? '6 5' : undefined}
								>
									<title>{s2.name}</title>
								</path>
							</g>
						);
					})}
					{today && xs.includes(today) && (
						<g>
							<line
								x1={X(today)}
								x2={X(today)}
								y1={top - 4}
								y2={H - bottom}
								stroke="rgba(0,0,0,0.35)"
								strokeDasharray="2 3"
							/>
							<text
								x={X(today)}
								y={top - 6 < 8 ? 9 : top - 6}
								fontSize={10.5}
								textAnchor="middle"
								fill="var(--c-ink)"
							>
								Today
							</text>
						</g>
					)}
					{xs.map((x, i) =>
						i % step === 0 || i === xs.length - 1 ? (
							<text
								key={x}
								x={X(x)}
								y={H - 6}
								fontSize={compact ? 9 : 10.5}
								textAnchor="middle"
								fill="var(--c-muted)"
							>
								{monthLabel(x)}
							</text>
						) : null,
					)}
				</svg>
			)}
		</div>
	);
}

/** rows {x, series, value} to one series per name */
export function seriesOf(
	rows: Row[],
	name: string,
	key = 'value',
): { x: string; y: number | null }[] {
	return rows
		.filter((r) => s(r.series) === name)
		.map((r) => ({ x: s(r.x).slice(0, 10), y: n(r[key]) }))
		.sort((a, b) => a.x.localeCompare(b.x));
}

export function Legend({ items }: { items: { label: string; color: string; dashed?: boolean }[] }) {
	return (
		<div className={c.legend}>
			{items.map((i) => (
				<span key={i.label} style={{ color: i.color }}>
					<i className={i.dashed ? c.dash : undefined} />
					<em style={{ color: 'var(--c-ink-2)', fontStyle: 'normal' }}>{i.label}</em>
				</span>
			))}
		</div>
	);
}

// ---------------------------------------------------------------------------------------------------------- bars

export function BarRows({
	rows,
	f = 'number',
	colorBySign = false,
	better = 'up',
	signedValues = false,
	tick,
}: {
	rows: { label: ReactNode; value: number | null; key?: string; sub?: ReactNode }[];
	f?: Fmt;
	colorBySign?: boolean;
	better?: string;
	signedValues?: boolean;
	/** a marker on each bar at this share of the track (0–1), e.g. plan */
	tick?: (i: number) => number | null;
}) {
	if (!rows.length) return <p className={c.empty}>No rows for this period.</p>;
	const max = Math.max(1e-9, ...rows.map((r) => Math.abs(r.value ?? 0)));
	return (
		<div className={c.rows}>
			{rows.map((r, i) => {
				const v = r.value ?? 0;
				const t = tick?.(i);
				const col = colorBySign
					? v >= 0 === (better !== 'down')
						? 'var(--c-good-fill)'
						: 'var(--c-bad-fill)'
					: 'var(--c-ink)';
				return (
					<div key={r.key ?? i} className={c.barRow}>
						<span className={c.barLabel}>
							{r.label}
							{r.sub ? <div className={c.small}>{r.sub}</div> : null}
						</span>
						<span className={c.barTrack}>
							<span
								className={c.barFill}
								style={{
									left: 0,
									width: `${(Math.abs(v) / max) * 100}%`,
									background: col,
								}}
							/>
							{t !== null && t !== undefined && (
								<span
									className={c.barTick}
									style={{ left: `${Math.min(100, t * 100)}%` }}
								/>
							)}
						</span>
						<span className={`${c.barValue} ${colorBySign ? tone(v, better) : ''}`}>
							{r.value === null ? '—' : signedValues ? signed(v, f) : fmt(v, f)}
						</span>
					</div>
				);
			})}
		</div>
	);
}

export function Ring({ share, label }: { share: number; label: string }) {
	const r = 34;
	const C = 2 * Math.PI * r;
	return (
		<svg width={86} height={86} role="img" aria-label={label}>
			<circle cx={43} cy={43} r={r} fill="none" stroke="var(--c-track)" strokeWidth={7} />
			<circle
				cx={43}
				cy={43}
				r={r}
				fill="none"
				stroke="var(--c-good-fill)"
				strokeWidth={7}
				strokeDasharray={`${C * Math.max(0, Math.min(1, share))} ${C}`}
				transform="rotate(-90 43 43)"
				strokeLinecap="round"
			/>
			<text x={43} y={47} textAnchor="middle" fontSize={13} fill="var(--c-ink)">
				{label}
			</text>
		</svg>
	);
}

// ---------------------------------------------------------------------------------------------------------- slots

export function EmptySlot({ what, why }: { what: string; why: string }) {
	return (
		<div className={c.slot} role="status">
			<b>Not connected yet</b>
			<span>{what}</span>
			<span>{why}</span>
		</div>
	);
}

export function Table({
	rows,
	cols,
}: {
	rows: Row[];
	cols: { key: string; label: string; f?: Fmt; num?: boolean; render?: (r: Row) => ReactNode }[];
}) {
	if (!rows.length) return <p className={c.empty}>No rows for this period.</p>;
	return (
		<table className={c.table}>
			<thead>
				<tr>
					{cols.map((k) => (
						<th key={k.key} className={k.num || k.f ? c.num : undefined}>
							{k.label}
						</th>
					))}
				</tr>
			</thead>
			<tbody>
				{rows.map((r, i) => (
					<tr key={i}>
						{cols.map((k) => (
							<td key={k.key} className={k.num || k.f ? c.num : undefined}>
								{k.render
									? k.render(r)
									: k.f
										? fmt(r[k.key], k.f)
										: s(r[k.key]) || '—'}
							</td>
						))}
					</tr>
				))}
			</tbody>
		</table>
	);
}

export function StatusPill({ status }: { status: string }) {
	const v = status.toLowerCase();
	const cls =
		v.includes('block') ||
		v.includes('return') ||
		v.includes('ahead') ||
		v.includes('late') ||
		v.startsWith('out')
			? c.pillBad
			: v.includes('pending') ||
				  v.includes('owner') ||
				  v.includes('review') ||
				  v.includes('draft') ||
				  v.includes('working')
				? c.pillWarn
				: v.includes('succeed') ||
					  v.includes('accepted') ||
					  v.includes('approved') ||
					  v.includes('track') ||
					  v.includes('done') ||
					  v.includes('published')
					? c.pillGood
					: '';
	return <span className={`${c.pill} ${cls}`}>{status}</span>;
}

// ---------------------------------------------------------------------------------------------------------- card

export function Card({
	title,
	subtitle,
	scope,
	span,
	onExpand,
	error,
	children,
	foot,
	tall,
}: {
	title: string;
	subtitle?: string | null;
	scope?: string;
	span?: number;
	onExpand?: () => void;
	error?: string;
	children: ReactNode;
	foot?: ReactNode;
	tall?: boolean;
}) {
	return (
		<section
			className={`${c.card} ${span === 2 ? c.span2 : ''}`}
			style={tall ? { height: 'auto', minHeight: 300 } : undefined}
			aria-label={title}
		>
			<div className={c.cardHead}>
				<div style={{ minWidth: 0 }}>
					<h2 className={c.cardTitle}>{title}</h2>
					{subtitle ? <p className={c.cardSub}>{subtitle}</p> : null}
				</div>
				<div style={{ display: 'flex', gap: 6, alignItems: 'flex-start' }}>
					{scope ? <span className={c.scopeTag}>{scope}</span> : null}
					{onExpand ? (
						<button
							type="button"
							className={c.expand}
							onClick={onExpand}
							aria-label={`Open ${title}`}
							title="Open"
						>
							↗
						</button>
					) : null}
				</div>
			</div>
			<div className={c.cardBody}>
				{error ? <p className={c.error}>{error}</p> : children}
			</div>
			{foot ? <div className={c.cardFoot}>{foot}</div> : null}
		</section>
	);
}

// ---------------------------------------------------------------------------------------------------------- KPI strip

export type KpiItem = {
	label: string;
	row?: Row;
	/** the value shown when the row's value is empty (else the row's own sub line carries it) */
	onOpen?: () => void;
};

export function KpiStrip({ items }: { items: KpiItem[] }) {
	return (
		<div className={c.kpis} style={{ ['--n' as string]: Math.max(1, items.length) }}>
			{items.map((k) => {
				const r = k.row;
				const v = r ? n(r.value) : null;
				const f = (r && (s(r.format) as Fmt)) || 'number';
				const sub = r ? s(r.sub) : '';
				const notConnected =
					!r || (v === null && (sub === '' || sub.startsWith('Not connected')));
				// a value held in the sub line (e.g. the time of the last load, "13-Nov 01:40 · 6 sources"): its first part
				const [lead, ...rest] = v === null && !notConnected ? sub.split(' · ') : [];
				const deltaLike = /vs|minus|actual vs/i.test(k.label) && f.startsWith('number');
				const cls = notConnected
					? c.muted
					: deltaLike
						? tone(v, s(r?.better) || 'up')
						: s(r?.better) === 'down' &&
							  v !== null &&
							  v > 0 &&
							  /over|overdue|without|anomal|flag|failed|unmapped|returned|blocked/i.test(
									k.label,
							  )
							? c.bad
							: '';
				const Tag = k.onOpen ? 'button' : 'div';
				return (
					<Tag
						key={k.label}
						className={c.kpi}
						{...(k.onOpen
							? {
									type: 'button' as const,
									onClick: k.onOpen,
									title: `Open ${k.label}`,
								}
							: {})}
						title={r ? s(r.how) : undefined}
					>
						<div className={c.kpiLabel}>{k.label}</div>
						<div className={`${c.kpiValue} ${cls}`}>
							{notConnected
								? '—'
								: v === null
									? lead
									: deltaLike
										? signed(v, f)
										: fmt(v, f)}
							{!notConnected &&
							v !== null &&
							r?.unit &&
							!['USD m', '%', '% WAPE'].includes(s(r.unit)) ? (
								<span className={c.kpiUnit}>{s(r.unit)}</span>
							) : null}
						</div>
						<div className={c.kpiSub}>
							{notConnected
								? 'Not connected yet'
								: v === null
									? rest.join(' · ')
									: sub || s(r?.how)}
						</div>
					</Tag>
				);
			})}
		</div>
	);
}

export function useEscape(onClose: () => void) {
	useEffect(() => {
		const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
		window.addEventListener('keydown', onKey);
		return () => window.removeEventListener('keydown', onKey);
	}, [onClose]);
}
