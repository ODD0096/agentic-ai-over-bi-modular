'use client';

/* The renderers of the ECL Narrator OpenUI catalogue (lib/openui/library.tsx), in the house style. */

import { useEffect, useState, type ReactNode } from 'react';
import { useIsQueryLoading, useIsStreaming, useRenderNode, useStateField, useTriggerAction, type ComponentRenderProps } from '@openuidev/react-lang';
import type { Renderers } from '@/lib/openui/library';
import { useHoverTip, type TipContent, type TipRow } from '@/components/charts/HoverTip';
import styles from './openui.module.css';
import { deltaColor, deltaTone, isChange } from '@/lib/deltaTone';

type Fmt = 'money' | 'percent' | 'number' | 'text' | 'date' | undefined;
const PALETTE = ['var(--ff-accent)', 'var(--ff-ink-series)', '#9ee01f', '#b89cf5', '#a1a1aa', '#3d0099'];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export const num = (v: unknown): number | null =>
	typeof v === 'number' && Number.isFinite(v) ? v : typeof v === 'string' && v.trim() !== '' && !isNaN(Number(v)) ? Number(v) : null;

export function fmtValue(v: unknown, f: Fmt): string {
	if (v == null || v === '') return '—';
	if (f === 'date' || (typeof v === 'string' && /^\d{4}-\d{2}-\d{2}/.test(v))) {
		const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(v));
		return m ? `${Number(m[3])} ${MONTHS[Number(m[2]) - 1]} ${m[1]}` : String(v);
	}
	const n = num(v);
	if (n == null || f === 'text') return String(v);
	if (f === 'percent') return `${(n * 100).toFixed(1)}%`;
	if (f === 'money') {
		const a = Math.abs(n);
		const s = a >= 1e9 ? `${(a / 1e9).toFixed(2)}B` : a >= 1e6 ? `${(a / 1e6).toFixed(a >= 1e7 ? 1 : 2)}M` : a >= 1e3 ? `${(a / 1e3).toFixed(1)}K` : a.toFixed(0);
		return `${n < 0 ? '−' : ''}$${s}`;
	}
	return Number.isInteger(n) ? n.toLocaleString('en-US') : n.toLocaleString('en-US', { maximumFractionDigits: 2 });
}

const monthLabel = (v: unknown) => {
	const m = /^(\d{4})-(\d{2})/.exec(String(v ?? ''));
	return m ? `${MONTHS[Number(m[2]) - 1]} ${m[1].slice(2)}` : String(v ?? '');
};
const short = (s: string, n: number) => (s.length > n ? `${s.slice(0, n - 1)}…` : s);
type P<T> = ComponentRenderProps<T>;

/** Ask the chat a follow-up about one item (OpenUI action continue_conversation). */
function useDrill(template?: string) {
	const trigger = useTriggerAction();
	const streaming = useIsStreaming();
	if (!template || streaming) return null;
	return (label: string) => {
		const message = template.replace(/\{label\}/g, label);
		void trigger(message, undefined, { type: 'continue_conversation', params: { message } });
	};
}

const Card = ({ title, children, wide, hint }: { title: string; children: ReactNode; wide?: boolean; hint?: string }) => (
	<section className={`${styles.card} ${wide ? styles.wide : ''}`}>
		<header className={styles.cardHead}>
			<h3 className={styles.cardTitle}>{title}</h3>
			{hint && <span className={styles.drillHint}>{hint}</span>}
		</header>
		{children}
	</section>
);

const Empty = () => <div className={styles.loadingBlock} aria-label="Loading data" />;

// ---------------------------------------------------------------- layout

const Page = ({ props, renderNode }: P<{ title: string; children: unknown[] }>) => (
	<div className={styles.page}>
		<h2 className={styles.pageTitle}>{props.title}</h2>
		<div className={styles.grid}>{renderNode(props.children)}</div>
	</div>
);

const Section = ({ props, renderNode }: P<{ title: string; children: unknown[] }>) => (
	<section className={`${styles.section} ${styles.wide}`}>
		<h3 className={styles.sectionTitle}>{props.title}</h3>
		<div className={styles.grid}>{renderNode(props.children)}</div>
	</section>
);

const Tabs = ({ props }: P<{ tabs: { props?: { label?: string; children?: unknown[] } }[] }>) => {
	const [active, setActive] = useState(0);
	const tabs = props.tabs ?? [];
	const cur = tabs[Math.min(active, tabs.length - 1)];
	return (
		<div className={`${styles.tabs} ${styles.wide}`}>
			<div className={styles.tabBar} role="tablist">
				{tabs.map((t, i) => (
					<button
						key={i}
						type="button"
						role="tab"
						aria-selected={i === active}
						className={i === active ? styles.tabOn : styles.tab}
						onClick={() => setActive(i)}
					>
						{t?.props?.label ?? '…'}
					</button>
				))}
			</div>
			<TabBody node={cur} />
		</div>
	);
};
function TabBody({ node }: { node: unknown }) {
	// the Tab element renders itself through the library
	return <div className={styles.tabBody}>{node ? <TabSlot node={node} /> : null}</div>;
}
function TabSlot({ node }: { node: unknown }) {
	const render = useRenderNode();
	return <>{render(node)}</>;
}
const Tab = ({ props, renderNode }: P<{ label: string; children: unknown[] }>) => (
	<div className={styles.grid}>{renderNode(props.children)}</div>
);

// ---------------------------------------------------------------- filters

const Option = () => null;

const Filter = ({ props }: P<{ label: string; name: string; options: { props?: { value?: string; label?: string } }[]; value?: unknown }>) => {
	const field = useStateField<string>(props.name, props.value as string | undefined);
	const options = (props.options ?? []).map((o) => o?.props).filter(Boolean) as { value: string; label: string }[];
	return (
		<label className={styles.filter}>
			<span>{props.label}</span>
			<select className={styles.select} value={String(field.value ?? '')} onChange={(e) => field.setValue(e.target.value)}>
				{options.map((o) => (
					<option key={o.value} value={o.value}>
						{o.label}
					</option>
				))}
			</select>
		</label>
	);
};

const FilterBar = ({ props, renderNode }: P<{ filters: unknown[] }>) => (
	<div className={`${styles.filterBar} ${styles.wide}`}>{renderNode(props.filters)}</div>
);

// ---------------------------------------------------------------- figures

type KpiProps = { label: string; value: number | string | null; format?: Fmt; delta?: number | null; deltaLabel?: string; lowerIsBetter?: boolean };

const Kpi = ({ props }: P<KpiProps>) => {
	const streaming = useIsStreaming();
	const loading = useIsQueryLoading();
	const d = num(props.delta);
	// a difference reads green, red or black: by lowerIsBetter when the page says, else by its meaning
	const tone = d == null ? null : d === 0 ? 'flat' : props.lowerIsBetter == null ? deltaTone(d, props.label) : (props.lowerIsBetter ? d < 0 : d > 0) ? 'good' : 'bad';
	const v = num(props.value);
	const valueIsChange = v != null && isChange(props.label);
	return (
		<div className={styles.kpi}>
			<span className={styles.kpiLabel}>{props.label}</span>
			<span className={styles.kpiVal}>
				{props.value == null || props.value === '' ? (
					streaming || loading ? <span className={styles.kpiSkel} /> : '—'
				) : num(props.value) == null ? (
					<span className={styles.kpiText}>{String(props.value)}</span>
				) : valueIsChange ? (
					<span style={{ color: deltaColor(v, props.label) }}>
						{v > 0 ? '+' : v < 0 ? '−' : ''}
						{fmtValue(Math.abs(v), props.format)}
					</span>
				) : (
					fmtValue(props.value, props.format)
				)}
			</span>
			{d != null && tone && (
				<span className={tone === 'good' ? styles.deltaGood : tone === 'bad' ? styles.deltaBad : styles.deltaFlat}>
					{d > 0 ? '▲ +' : d < 0 ? '▼ ' : ''}
					{fmtValue(d, props.format)} {props.deltaLabel ?? ''}
				</span>
			)}
		</div>
	);
};

const Kpis = ({ props, renderNode }: P<{ items: unknown[] }>) => <div className={`${styles.kpis} ${styles.wide}`}>{renderNode(props.items)}</div>;

const Series = () => null;
type SeriesNode = { props?: { label?: string; values?: unknown[] } };
const seriesOf = (s: SeriesNode[] | undefined) =>
	(s ?? []).map((x) => ({ label: x?.props?.label ?? '', values: (x?.props?.values ?? []).map(num) })).filter((x) => x.label);

const Bars = ({ props }: P<{ title: string; labels: string[]; series: SeriesNode[]; format?: Fmt; orientation?: 'horizontal' | 'vertical'; drill?: string }>) => {
	const drill = useDrill(props.drill);
	const { attach: tipAttach, bind: tipBind, node: tipNode } = useHoverTip();
	const rawLabels = catLabels(props.labels);
	const rawSeries = seriesOf(props.series);
	// a horizontal chart reads as a ranking: largest first on the first series
	const order = rawLabels.map((_, i) => i);
	if (props.orientation !== 'vertical' && rawSeries[0])
		order.sort((a, b) => Math.abs(rawSeries[0].values[b] ?? 0) - Math.abs(rawSeries[0].values[a] ?? 0));
	const labels = order.map((i) => rawLabels[i]);
	const series = rawSeries.map((s) => ({ ...s, values: order.map((i) => s.values[i] ?? null) }));
	if (!labels.length || !series.length)
		return (
			<Card title={props.title}>
				<Empty />
			</Card>
		);
	const n = Math.min(labels.length, 14);
	const max = Math.max(1, ...series.flatMap((s) => s.values.slice(0, n).map((v) => Math.abs(v ?? 0))));
	const total0 = series[0].values.reduce<number>((a, v) => a + Math.abs(v ?? 0), 0) || 1;
	const tipFor = (ri: number): TipContent => {
		const rows: TipRow[] = series.map((s, i) => ({ label: s.label, value: fmtValue(s.values[ri], props.format), color: PALETTE[i] }));
		const v0 = series[0].values[ri] ?? 0;
		rows.push({ label: 'Share of total', value: `${((Math.abs(v0) / total0) * 100).toFixed(1)}%` });
		if (series.length > 1 && series[1].values[ri] != null) {
			const d = v0 - (series[1].values[ri] ?? 0);
			rows.push({ label: `vs ${series[1].label}`, value: `${d >= 0 ? '+' : ''}${fmtValue(d, props.format)}` });
		}
		return { title: labels[ri], rows, note: drill ? `Click to ask in the chat: ${props.drill?.replace('{label}', labels[ri])}` : `#${ri + 1} of ${labels.length}` };
	};
	const legend = series.length > 1 && (
		<div className={styles.legend}>
			{series.map((s, i) => (
				<span key={s.label}>
					<i style={{ background: PALETTE[i] }} />
					{s.label}
				</span>
			))}
		</div>
	);
	if (props.orientation === 'vertical')
		return (
			<Card title={props.title} hint={drill ? 'Click to explore' : undefined}>
				{legend}
				<div className={styles.vbars} ref={tipAttach} style={{ position: 'relative' }}>
					{tipNode}
					{labels.slice(0, n).map((l, ri) => (
						<button key={ri} type="button" className={styles.vcol} disabled={!drill} onClick={() => drill?.(l)} {...tipBind(tipFor(ri))}>
							<div className={styles.vtrack}>
								{series.map((s, i) => {
									const v = s.values[ri] ?? 0;
									return (
										<div key={s.label} className={styles.vbarWrap}>
											<span className={styles.vval}>{fmtValue(v, props.format)}</span>
											<span className={styles.vbar} style={{ height: `${Math.max((Math.abs(v) / max) * 100, 2)}%`, background: PALETTE[i], animationDelay: `${ri * 40}ms` }} />
										</div>
									);
								})}
							</div>
							<span className={styles.vlabel}>{short(l, 14)}</span>
						</button>
					))}
				</div>
			</Card>
		);
	return (
		<Card title={props.title} hint={drill ? 'Click a bar to explore' : undefined}>
			{legend}
			<div className={styles.hbars} ref={tipAttach} style={{ position: 'relative' }}>
				{tipNode}
				{labels.slice(0, n).map((l, ri) => (
					<button key={ri} type="button" className={styles.hrow} disabled={!drill} onClick={() => drill?.(l)} {...tipBind(tipFor(ri))}>
						<span className={styles.hlabel}>{short(l, 26)}</span>
						<span className={styles.hstack}>
							{series.map((s, i) => {
								const v = s.values[ri] ?? 0;
								return (
									<span key={s.label} className={styles.hline}>
										<span
											className={styles.hbar}
											style={{ width: `${Math.max((Math.abs(v) / max) * 100, 1)}%`, background: PALETTE[i], animationDelay: `${ri * 35}ms` }}
										/>
										<span className={styles.hval}>{fmtValue(v, props.format)}</span>
									</span>
								);
							})}
						</span>
					</button>
				))}
			</div>
			{labels.length > n && <p className={styles.note}>Showing the first {n} of {labels.length}.</p>}
		</Card>
	);
};

/** The rendered width of an element, so a chart draws in real pixels and its text keeps its size. */
function useWidth<T extends HTMLElement>(fallback: number) {
	const [el, setEl] = useState<T | null>(null);
	const [w, setW] = useState(fallback);
	useEffect(() => {
		if (!el) return;
		const ro = new ResizeObserver(([e]) => setW(Math.round(e.contentRect.width) || fallback));
		ro.observe(el);
		return () => ro.disconnect();
	}, [el, fallback]);
	return [setEl, w] as const;
}

const Line = ({ props }: P<{ title: string; x: string[]; series: SeriesNode[]; format?: Fmt }>) => {
	const [box, width] = useWidth<HTMLDivElement>(520);
	const { attach: tipAttach, bind: tipBind, node: tipNode } = useHoverTip();
	const [hover, setHover] = useState<number | null>(null);
	const x = props.x ?? [];
	const series = seriesOf(props.series);
	const vals = series.flatMap((s) => s.values).filter((v): v is number => v != null);
	if (x.length < 2 || !vals.length)
		return (
			<Card title={props.title}>
				<Empty />
			</Card>
		);
	const W = Math.max(300, width);
	const H = 230;
	const m = { t: 14, r: 70, b: 26, l: 62 };
	const lo0 = Math.min(...vals);
	const hi0 = Math.max(...vals);
	const pad = (hi0 - lo0) * 0.12 || Math.abs(hi0) * 0.1 || 1;
	const lo = lo0 >= 0 ? Math.max(0, lo0 - pad) : lo0 - pad;
	const hi = hi0 + pad;
	const px = (i: number) => m.l + (i / (x.length - 1)) * (W - m.l - m.r);
	const py = (v: number) => m.t + (1 - (v - lo) / (hi - lo)) * (H - m.t - m.b);
	const ticks = [0, 1, 2, 3].map((i) => lo + ((hi - lo) * i) / 3);
	const step = Math.ceil(x.length / 8);
	return (
		<Card title={props.title} wide>
			{series.length > 1 && (
				<div className={styles.legend}>
					{series.map((s, i) => (
						<span key={s.label}>
							<i style={{ background: PALETTE[i] }} />
							{s.label}
						</span>
					))}
				</div>
			)}
			<div ref={box} className={styles.svgBox}>
			<div ref={tipAttach} style={{ position: 'relative' }}>
			{tipNode}
			<svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} className={styles.svg} role="img" aria-label={props.title}>
				{ticks.map((t) => (
					<g key={t}>
						<line x1={m.l} x2={W - m.r} y1={py(t)} y2={py(t)} stroke="var(--ff-chart-grid)" />
						<text x={m.l - 8} y={py(t)} dy="0.35em" textAnchor="end" className={styles.tick}>
							{fmtValue(t, props.format)}
						</text>
					</g>
				))}
				{x.map((v, i) =>
					i % step === 0 || i === x.length - 1 ? (
						<text key={i} x={px(i)} y={H - 6} textAnchor="middle" className={styles.tick}>
							{monthLabel(v)}
						</text>
					) : null,
				)}
				{series.map((s, si) => {
					const pts = s.values.map((v, i) => [px(i), v] as const).filter(([, v]) => v != null) as [number, number][];
					if (!pts.length) return null;
					const last = pts[pts.length - 1];
					return (
						<g key={s.label}>
							<path
								className={styles.linePath}
								d={pts.map(([a, v], i) => `${i ? 'L' : 'M'}${a},${py(v)}`).join('')}
								fill="none"
								stroke={PALETTE[si]}
								strokeWidth="2.5"
								strokeLinecap="round"
								strokeLinejoin="round"
								pathLength={1}
							/>
							{pts.map(([a, v], i) => (
								<circle key={i} cx={a} cy={py(v)} r={i === pts.length - 1 ? 4.5 : 3} fill={PALETTE[si]}>
									<title>{`${s.label} ${monthLabel(x[i])}: ${fmtValue(v, props.format)}`}</title>
								</circle>
							))}
							<text x={last[0] + 8} y={py(last[1])} dy="0.35em" className={styles.endLabel} fill={PALETTE[si]}>
								{fmtValue(last[1], props.format)}
							</text>
						</g>
					);
				})}
				{hover != null && <line x1={px(hover)} x2={px(hover)} y1={m.t} y2={H - m.b} stroke="var(--ff-accent)" strokeDasharray="3 4" opacity="0.6" />}
				{x.map((v, i) => {
					const half = (W - m.l - m.r) / Math.max(x.length - 1, 1) / 2;
					const content: TipContent = {
						title: fmtValue(v, 'date'),
						rows: series.map((s, si) => ({ label: s.label, value: fmtValue(s.values[i], props.format), color: PALETTE[si] })),
						note:
							i > 0 && series[0].values[i] != null && series[0].values[i - 1] != null
								? `${series[0].label}: ${(series[0].values[i]! - series[0].values[i - 1]!) >= 0 ? '+' : ''}${fmtValue(series[0].values[i]! - series[0].values[i - 1]!, props.format)} on the month before`
								: undefined,
					};
					const b = tipBind(content);
					return (
						<rect
							key={`h${i}`}
							x={px(i) - half}
							y={m.t}
							width={half * 2}
							height={H - m.t - m.b}
							fill="transparent"
							onMouseEnter={(e) => {
								setHover(i);
								b.onMouseEnter(e);
							}}
							onMouseMove={b.onMouseMove}
							onMouseLeave={() => {
								setHover(null);
								b.onMouseLeave();
							}}
						/>
					);
				})}
			</svg>
			</div>
			</div>
		</Card>
	);
};

/** Category names as people read them: a bare 1, 2 or 3 in this IFRS 9 data is a stage ("Stage 2"). */
function catLabels(labels: unknown[] | undefined): string[] {
	const ls = (labels ?? []).map((l) => String(l ?? '').trim());
	const stages = ls.length > 0 && ls.every((l) => /^[123]$/.test(l));
	return stages ? ls.map((l) => `Stage ${l}`) : ls;
}

const DONUT = ['var(--ff-accent)', 'var(--ff-ink-series)', '#b89cf5', '#9ee01f', 'var(--ff-accent-pale)', '#8a8f98', '#7a3de3', '#3a3b42'];
const Donut = ({ props }: P<{ title: string; labels: string[]; values: unknown[]; format?: Fmt; drill?: string }>) => {
	const drill = useDrill(props.drill);
	const { attach: tipAttach, bind: tipBind, node: tipNode } = useHoverTip();
	// at most eight slices: the seven largest and the rest together as Other, so the total and every share
	// are of the whole (they used to be of the first eight only)
	const all = catLabels(props.labels).map((l, i) => ({ label: l, v: Math.max(num(props.values?.[i]) ?? 0, 0), other: false }));
	const ranked = [...all].sort((a, b) => b.v - a.v);
	const parts =
		all.length <= 8 ? all : [...ranked.slice(0, 7), { label: 'Other', v: ranked.slice(7).reduce((a, p) => a + p.v, 0), other: true }];
	const total = all.reduce((a, p) => a + p.v, 0);
	if (!parts.length || !total)
		return (
			<Card title={props.title}>
				<Empty />
			</Card>
		);
	const R = 70;
	const C = 2 * Math.PI * R;
	const lens = parts.map((p) => (p.v / total) * C);
	const offsets = lens.map((_, i) => lens.slice(0, i).reduce((a, b) => a + b, 0));
	const sliceTip = (i: number): TipContent => ({
		title: parts[i].label,
		rows: [
			{ label: 'Value', value: fmtValue(parts[i].v, props.format), color: DONUT[i] },
			{ label: 'Share', value: `${((parts[i].v / total) * 100).toFixed(1)}%` },
			{ label: 'Rank', value: `#${[...parts].sort((a, b) => b.v - a.v).findIndex((q) => q.label === parts[i].label) + 1} of ${parts.length}` },
		],
		note: parts[i].other ? `${all.length - 7} smaller items together` : drill ? `Click to ask in the chat: ${props.drill?.replace('{label}', parts[i].label)}` : undefined,
	});
	return (
		<Card title={props.title} hint={drill ? 'Click a slice to explore' : undefined}>
			<div className={styles.donutWrap} ref={tipAttach} style={{ position: 'relative' }}>
				{tipNode}
				<svg viewBox="0 0 200 200" className={styles.donut} role="img" aria-label={props.title}>
					{parts.map((p, i) => {
						const len = lens[i];
						return (
							<circle
								key={i}
								className={drill && !p.other ? styles.slice : undefined}
								cx="100"
								cy="100"
								r={R}
								fill="none"
								stroke={DONUT[i]}
								strokeWidth="26"
								strokeDasharray={`${Math.max(len - 1.5, 0)} ${C}`}
								strokeDashoffset={-offsets[i]}
								transform="rotate(-90 100 100)"
								onClick={() => !p.other && drill?.(p.label)}
								{...tipBind(sliceTip(i))}
							/>
						);
					})}
					<text x="100" y="100" textAnchor="middle" className={styles.donutTotal}>
						{fmtValue(total, props.format)}
					</text>
					<text x="100" y="120" textAnchor="middle" className={styles.donutCaption}>
						Total
					</text>
				</svg>
				<ul className={styles.donutList}>
					{parts.map((p, i) => (
						<li key={i}>
							<button type="button" disabled={!drill || p.other} onClick={() => drill?.(p.label)} {...tipBind(sliceTip(i))}>
								<i style={{ background: DONUT[i] }} />
								<span>{short(p.label, 20)}</span>
								<b>{((p.v / total) * 100).toFixed(1)}%</b>
							</button>
						</li>
					))}
				</ul>
			</div>
		</Card>
	);
};

const Column = () => null;
type ColNode = { props?: { field?: string; label?: string; format?: Fmt } };
const Table = ({ props }: P<{ title: string; rows: Record<string, unknown>[]; columns: ColNode[]; drill?: string }>) => {
	const drill = useDrill(props.drill);
	const cols = (props.columns ?? []).map((c) => c?.props).filter((c): c is { field: string; label: string; format?: Fmt } => !!c?.field);
	const rows = Array.isArray(props.rows) ? props.rows : [];
	const isNum = (f?: Fmt) => !!f && f !== 'text' && f !== 'date';
	return (
		<Card title={props.title} wide hint={drill ? 'Click a row to explore' : undefined}>
			{!rows.length || !cols.length ? (
				<Empty />
			) : (
				<div className={styles.tableWrap}>
					<table className={styles.table}>
						<thead>
							<tr>
								{cols.map((c) => (
									<th key={c.field} className={isNum(c.format) ? styles.num : ''}>
										{c.label}
									</th>
								))}
							</tr>
						</thead>
						<tbody>
							{rows.slice(0, 50).map((r, i) => (
								<tr
									key={i}
									className={drill ? styles.clickRow : undefined}
									onClick={() => drill?.(String(r[cols[0].field] ?? ''))}
								>
									{cols.map((c) => {
										const n = num(r[c.field]);
										// a difference column reads green, red or black, with its sign
										const change = n != null && isNum(c.format) && isChange(`${c.label} ${c.field}`);
										return (
											<td
												key={c.field}
												className={isNum(c.format) ? styles.num : ''}
												style={change ? { color: deltaColor(n, `${c.label} ${c.field}`), fontWeight: 600 } : undefined}
											>
												{change
													? `${n > 0 ? '+' : n < 0 ? '−' : ''}${fmtValue(Math.abs(n), c.format)}`
													: /stage/i.test(c.field) && /^[123]$/.test(String(r[c.field] ?? '').trim())
														? `Stage ${String(r[c.field]).trim()}`
														: fmtValue(r[c.field], c.format)}
											</td>
										);
									})}
								</tr>
							))}
						</tbody>
					</table>
				</div>
			)}
		</Card>
	);
};

const Callout = ({ props }: P<{ title: string; text: string; tone?: 'info' | 'warning' | 'critical' }>) => (
	<div className={`${styles.callout} ${styles[`tone_${props.tone ?? 'info'}`]} ${styles.wide}`}>
		<b>{props.title}</b>
		<span>{props.text}</span>
	</div>
);

export const renderers: Renderers = {
	Page,
	Section,
	Tabs,
	Tab,
	FilterBar,
	Filter,
	Option,
	Kpis,
	Kpi,
	Series,
	Bars,
	Line,
	Donut,
	Column,
	Table,
	Callout,
} as unknown as Renderers;
