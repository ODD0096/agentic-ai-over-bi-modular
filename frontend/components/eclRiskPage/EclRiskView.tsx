'use client';

import {
	useCallback,
	useEffect,
	useMemo,
	useState,
	type KeyboardEvent,
	type ReactNode,
} from 'react';
import { createPortal } from 'react-dom';
import { useSearchParams } from 'next/navigation';
import { useHoverTip } from '@/components/charts/HoverTip';
import { uiLang } from '@/lib/i18n/lang';
import {
	CustomDashboard,
	ComposeDialog,
	DraftDashboard,
	type CustomDash,
} from './CustomDashboards';
import styles from './eclRisk.module.css';
import { useTenant } from '@/lib/tenant/context';
import { deltaColor } from '@/lib/deltaTone';
import { ReportButton } from './ReportButton';
import { usePersonal } from '@/lib/personal/usePersonal';
import { failText, plainError } from '@/lib/failText';

// ---------------------------------------------------------------- types

type Period = 'mom' | '3m' | 'qtd' | 'ytd';
type TileId =
	| 'overview'
	| 'stages'
	| 'products'
	| 'countries'
	| 'sectors'
	| 'migrations'
	| 'exposures';
type Kpis = {
	outstanding: number;
	ecl: number;
	ecl_base: number;
	coverage: number;
	stage2_share: number;
	stage3_share: number;
	stage3_accounts: number;
	accounts: number;
	avg_pd_12m: number;
	ecl_movement: number;
	ecl_growth: number;
	migrations_to_s2: number;
	migrations_to_s3: number;
	cure_rate: number;
	risk_level: string;
	coverage_band: string;
	rules: { risk_level: string; coverage_band: string };
};
type Params = { region: string; product: string; period: Period; asof: string; base: string };
type Overview = {
	params: Params;
	kpis: Kpis;
	by_stage: {
		stage: number;
		accounts: number;
		accounts_base: number;
		outstanding: number;
		outstanding_base: number;
		ecl: number;
		ecl_base: number;
	}[];
	high_risk_products: {
		product: string;
		stage2: number;
		stage3: number;
		stage2_base: number;
		stage3_base: number;
		ecl: number;
		ecl_base: number;
	}[];
	ecl_by_country: {
		country: string;
		code: string;
		ecl: number;
		ecl_base: number;
		outstanding: number;
	}[];
	sector_distribution: { sector: string; ecl: number; ecl_base: number; share: number }[];
	migrations_by_product: {
		product: string;
		to_stage2: number;
		to_stage3: number;
		cured: number;
	}[];
	top_exposures: {
		account_id: string;
		customer: string;
		product: string;
		country: string;
		stage: number;
		stage_base: number | null;
		ead: number;
		ecl: number;
		ecl_base: number;
	}[];
};
type Filters = { regions: string[]; products: string[]; snapshots: string[] };
type Entity = {
	trend: { month: string; actual: number; baseline: number }[];
	stage_trend: { d: string; os: number; os2: number | null; os3: number | null; ecl: number }[];
};
type Graded = { text: string; grounded: boolean; ungrounded_numbers: string[] };
type Insight = {
	tile: TileId;
	headline: Graded;
	findings: (Graded & {
		title: string;
		severity: 'high' | 'medium' | 'low';
		kind?: FindingKind;
	})[];
	actions: (Graded & { owner: string })[];
	evidence: { title: string; text: string; source: string; calc: string }[];
	generated_at: string;
	seconds: number;
	stored: boolean;
	data_changed: boolean;
	refresh_result: 'unchanged' | 'regenerated' | 'new' | null;
	model: string;
};

const TILE_NAMES: Record<TileId, string> = {
	overview: 'Portfolio ECL',
	stages: 'Exposure by stage',
	products: 'High risk products',
	countries: 'ECL by country',
	sectors: 'Sector distribution',
	migrations: 'Stage migrations',
	exposures: 'Largest stage 2/3 exposures',
};

// ---------------------------------------------------------------- format

const fmtM = (v: number) => {
	const a = Math.abs(v);
	const s =
		a >= 1e9
			? `${(a / 1e9).toFixed(2)}B`
			: a >= 1e7
				? `${(a / 1e6).toFixed(1)}M`
				: `${(a / 1e6).toFixed(2)}M`;
	return `${v < 0 ? '−' : ''}$${s}`;
};
const fmtSignedM = (v: number) => `${v >= 0 ? '+' : '−'}${fmtM(Math.abs(v))}`;
const fmtPct = (v: number, d = 1) => `${(v * 100).toFixed(d)}%`;
const fmtDeltaM = (v: number) => (Math.abs(v) < 5e3 ? '±0' : fmtSignedM(v));
const fmtDeltaShort = (v: number) =>
	Math.abs(v) < 5e4 ? '±0' : `${v > 0 ? '+' : '−'}${(Math.abs(v) / 1e6).toFixed(1)}M`;
const fmtDeltaN = (v: number) => (v === 0 ? '±0' : `${v > 0 ? '+' : '−'}${Math.abs(v)}`);
const Delta = ({ v, text, invert = false }: { v: number; text: string; invert?: boolean }) => (
	<span className={text === '±0' ? styles.dFlat : v > 0 !== invert ? styles.dUp : styles.dDown}>
		{text}
	</span>
);
const fmtMonth = (iso: string) =>
	new Date(`${iso}T00:00:00Z`).toLocaleDateString('en', { month: 'short', timeZone: 'UTC' });
const fmtDate = (iso: string) =>
	new Date(`${iso}T00:00:00Z`).toLocaleDateString('en-GB', {
		day: 'numeric',
		month: 'short',
		year: 'numeric',
		timeZone: 'UTC',
	});
const PERIOD_LABEL: Record<Period, string> = { mom: 'MoM', '3m': '3M', qtd: 'QTD', ytd: 'YTD' };
const STAGE_COLOR = ['var(--ff-s1)', 'var(--ff-s2)', 'var(--ff-s3)'];
const qs = (o: Record<string, string>) => new URLSearchParams(o).toString();

async function getJson<T>(url: string): Promise<T> {
	const res = await fetch(url, { cache: 'no-store' });
	if (!res.ok) {
		let msg = failText(res.status);
		try {
			const body = await res.json();
			msg = body.detail ?? body.error ?? msg;
		} catch {
			/* keep default */
		}
		throw new Error(msg);
	}
	return res.json() as Promise<T>;
}

const activate = (fn: () => void) => ({
	role: 'button' as const,
	tabIndex: 0,
	onClick: fn,
	onKeyDown: (e: KeyboardEvent) => {
		if (e.key === 'Enter' || e.key === ' ') {
			e.preventDefault();
			fn();
		}
	},
});

// ---------------------------------------------------------------- small parts

const Badge = ({ tone, children }: { tone: 'violet' | 'lime' | 'ink'; children: ReactNode }) => (
	<span className={`${styles.badge} ${styles[`badge_${tone}`]}`}>{children}</span>
);

const Legend = ({ items }: { items: [string, string][] }) => (
	<div className={styles.legend}>
		{items.map(([c, l]) => (
			<span key={l}>
				<i style={{ background: c }} />
				{l}
			</span>
		))}
	</div>
);

const Tile = ({
	title,
	note,
	legend,
	onOpen,
	children,
}: {
	title: string;
	note: string;
	legend?: ReactNode;
	onOpen: () => void;
	children: ReactNode;
}) => (
	<section className={styles.card} {...activate(onOpen)} aria-label={`${title}: open analysis`}>
		<header className={styles.cardHead}>
			<div className={styles.cardHeadText}>
				<h2 className={styles.cardTitle}>{title}</h2>
				<p className={styles.cardNote}>{note}</p>
			</div>
			<span className={styles.aiHint} aria-hidden>
				✦ Analyse
			</span>
		</header>
		{legend}
		<div className={styles.cardBody}>{children}</div>
	</section>
);

// ---------------------------------------------------------------- charts

const Donut = ({
	rows,
	accounts,
	avgPd,
	big = false,
}: {
	rows: Overview['by_stage'];
	accounts: number;
	avgPd: number;
	big?: boolean;
}) => {
	const total = rows.reduce((a, r) => a + r.outstanding, 0) || 1;
	const R = 70;
	const C = 2 * Math.PI * R;
	const lens = rows.map((r) => (r.outstanding / total) * C);
	const offsets = lens.map((_, i) => lens.slice(0, i).reduce((a, b) => a + b, 0));
	const { attach, bind, node } = useHoverTip();
	const stageTip = (r: Overview['by_stage'][number], i: number) => ({
		title: `Stage ${r.stage}`,
		rows: [
			{ label: 'Outstanding', value: fmtM(r.outstanding), color: STAGE_COLOR[i] },
			{ label: 'Share', value: fmtPct(r.outstanding / total) },
			{ label: 'Change in period', value: fmtDeltaM(r.outstanding - r.outstanding_base) },
			{ label: 'ECL', value: fmtM(r.ecl) },
			{ label: 'Coverage', value: r.outstanding ? fmtPct(r.ecl / r.outstanding, 2) : '—' },
			{ label: 'Accounts', value: `${r.accounts} (was ${r.accounts_base})` },
		],
	});
	return (
		<div
			className={`${styles.donutWrap} ${big ? styles.donutBigWrap : ''}`}
			ref={attach}
			style={{ position: 'relative' }}
		>
			{node}
			<svg
				viewBox="0 0 200 200"
				className={styles.donut}
				role="img"
				aria-label="Outstanding by stage"
			>
				<circle
					cx="100"
					cy="100"
					r={R}
					fill="none"
					stroke="var(--ff-line)"
					strokeWidth="24"
				/>
				{rows.map((r, i) => {
					const len = lens[i];
					return (
						<circle
							key={r.stage}
							cx="100"
							cy="100"
							r={R}
							fill="none"
							stroke={STAGE_COLOR[i]}
							strokeWidth="24"
							strokeDasharray={`${Math.max(len - 2, 0)} ${C}`}
							strokeDashoffset={-offsets[i]}
							transform="rotate(-90 100 100)"
							{...bind(stageTip(r, i))}
						/>
					);
				})}
				<text x="100" y="98" textAnchor="middle" className={styles.donutBig}>
					{fmtM(total)}
				</text>
				<text x="100" y="117" textAnchor="middle" className={styles.donutSmall}>
					{`${accounts} ACCOUNTS`}
				</text>
				<text x="100" y="131" textAnchor="middle" className={styles.donutSmall}>
					{`AVG PD ${fmtPct(avgPd, 2)}`}
				</text>
			</svg>
			<ul className={styles.donutList}>
				{rows.map((r, i) => (
					<li key={r.stage} {...bind(stageTip(r, i))}>
						<i style={{ background: STAGE_COLOR[i] }} />
						<span>Stage {r.stage}</span>
						<b>{fmtPct(r.outstanding / total)}</b>
						<em>
							{fmtM(r.outstanding)}{' '}
							<Delta
								v={r.outstanding - r.outstanding_base}
								invert={r.stage === 1}
								text={fmtDeltaM(r.outstanding - r.outstanding_base)}
							/>
						</em>
					</li>
				))}
			</ul>
		</div>
	);
};

const PairBars = ({
	rows,
	a,
	b,
	names = ['Stage 2', 'Stage 3'],
}: {
	rows: { label: string; a: number; b: number; delta?: number; title?: string }[];
	a: string;
	b: string;
	names?: [string, string];
}) => {
	const max = Math.max(1, ...rows.map((r) => r.a + r.b));
	const { attach, bind, node } = useHoverTip();
	return (
		<div className={styles.pairBars} ref={attach} style={{ position: 'relative' }}>
			{node}
			{rows.map((r) => (
				<div
					key={r.label}
					className={styles.pairRow}
					{...bind({
						title: r.label,
						rows: [
							{ label: names[0], value: String(r.a), color: a },
							{ label: names[1], value: String(r.b), color: b },
							{ label: 'Total', value: String(r.a + r.b), strong: true },
							...(r.delta != null
								? [{ label: 'Change in period', value: fmtDeltaN(r.delta) }]
								: []),
						],
						note: r.title,
					})}
				>
					<span className={styles.pairLabel}>{r.label}</span>
					<span className={styles.pairTrack}>
						{r.a > 0 && (
							<span
								className={styles.pairSeg}
								style={{ width: `${(r.a / max) * 100}%`, background: a }}
							>
								<em className={styles.onViolet}>{r.a}</em>
							</span>
						)}
						{r.b > 0 && (
							<span
								className={styles.pairSeg}
								style={{ width: `${(r.b / max) * 100}%`, background: b }}
							>
								<em className={styles.onInk}>{r.b}</em>
							</span>
						)}
						<em className={styles.pairTotal}>{r.a + r.b}</em>
						{r.delta != null && <Delta v={r.delta} text={fmtDeltaN(r.delta)} />}
					</span>
				</div>
			))}
		</div>
	);
};

const CountryBars = ({
	rows,
	big = false,
}: {
	rows: Overview['ecl_by_country'];
	big?: boolean;
}) => {
	const max = Math.max(1, ...rows.map((r) => r.ecl));
	const total = rows.reduce((a, r) => a + r.ecl, 0) || 1;
	const { attach, bind, node } = useHoverTip();
	return (
		<div className={styles.vbars} ref={attach} style={{ position: 'relative' }}>
			{node}
			{rows.map((r, i) => (
				<div
					key={r.country}
					className={styles.vbar}
					{...bind({
						title: r.country,
						rows: [
							{
								label: 'ECL',
								value: fmtM(r.ecl),
								color: i === 0 ? 'var(--ff-accent)' : 'var(--ff-accent-pale)',
							},
							{ label: 'Share of ECL', value: fmtPct(r.ecl / total) },
							{ label: 'Change in period', value: fmtDeltaM(r.ecl - r.ecl_base) },
							{ label: 'Outstanding', value: fmtM(r.outstanding) },
							{
								label: 'Coverage',
								value: r.outstanding ? fmtPct(r.ecl / r.outstanding, 2) : '—',
							},
						],
						note: `#${i + 1} of ${rows.length} countries`,
					})}
				>
					<span className={styles.vbarTrack}>
						<span className={styles.vbarVal}>{fmtM(r.ecl)}</span>
						<span
							className={styles.vbarFill}
							style={{
								height: `${Math.max((r.ecl / max) * 100, 3)}%`,
								background: i === 0 ? 'var(--ff-violet)' : 'var(--ff-s1)',
							}}
						/>
					</span>
					<span className={styles.vbarLabel}>{big ? r.country : r.code}</span>
					<Delta
						v={r.ecl - r.ecl_base}
						text={
							big ? fmtDeltaM(r.ecl - r.ecl_base) : fmtDeltaShort(r.ecl - r.ecl_base)
						}
					/>
				</div>
			))}
		</div>
	);
};

const Radar = ({ rows }: { rows: Overview['sector_distribution'] }) => {
	const n = rows.length;
	if (n < 3)
		return <p className={styles.empty}>Too few sectors in this selection for a radar.</p>;
	const cx = 200;
	const cy = 120;
	const R = 84;
	const max = Math.max(...rows.map((r) => r.share));
	const pt = (i: number, f: number) => {
		const ang = -Math.PI / 2 + (i / n) * 2 * Math.PI;
		return [cx + Math.cos(ang) * R * f, cy + Math.sin(ang) * R * f] as const;
	};
	const ring = (f: number) => rows.map((_, i) => pt(i, f).join(',')).join(' ');
	return <RadarSvg rows={rows} pt={pt} ring={ring} max={max} cx={cx} cy={cy} />;
};

const RadarSvg = ({
	rows,
	pt,
	ring,
	max,
	cx,
	cy,
}: {
	rows: Overview['sector_distribution'];
	pt: (i: number, f: number) => readonly [number, number];
	ring: (f: number) => string;
	max: number;
	cx: number;
	cy: number;
}) => {
	const { attach, bind, node } = useHoverTip();
	return (
		<div ref={attach} style={{ position: 'relative', flex: 1, minHeight: 0, display: 'flex' }}>
			{node}
			<svg
				viewBox="0 0 400 245"
				className={styles.fitSvg}
				preserveAspectRatio="xMidYMid meet"
				role="img"
				aria-label="ECL share by sector"
			>
				{[0.33, 0.66, 1].map((f) => (
					<polygon key={f} points={ring(f)} fill="none" stroke="var(--ff-line)" />
				))}
				{rows.map((_, i) => {
					const [x, y] = pt(i, 1);
					return <line key={i} x1={cx} y1={cy} x2={x} y2={y} stroke="var(--ff-line)" />;
				})}
				<polygon
					points={rows.map((r, i) => pt(i, r.share / max).join(',')).join(' ')}
					fill="var(--ff-violet)"
					fillOpacity="0.82"
					stroke="var(--ff-violet)"
					strokeWidth="2"
					strokeLinejoin="round"
				/>
				{rows.map((r, i) => {
					const [x, y] = pt(i, 1.16);
					const anchor = Math.abs(x - cx) < 10 ? 'middle' : x > cx ? 'start' : 'end';
					const dy = y < cy - 40 ? -6 : y > cy + 40 ? 10 : 2;
					return (
						<text
							key={r.sector}
							x={x}
							y={y + dy}
							textAnchor={anchor}
							className={styles.radarLabel}
						>
							<tspan className={styles.radarPct}>{fmtPct(r.share, 0)}</tspan>{' '}
							{r.sector}
							<tspan
								x={x}
								dy="13"
								className={
									r.ecl - r.ecl_base > 0 ? styles.radarUp : styles.radarDown
								}
							>
								{fmtDeltaM(r.ecl - r.ecl_base)}
							</tspan>
						</text>
					);
				})}
				{rows.map((r, i) => {
					const [x, y] = pt(i, r.share / max);
					return (
						<circle
							key={`h${r.sector}`}
							cx={x}
							cy={y}
							r="9"
							fill="var(--ff-accent)"
							fillOpacity="0.001"
							stroke="none"
							{...bind({
								title: r.sector,
								rows: [
									{ label: 'ECL', value: fmtM(r.ecl), color: 'var(--ff-accent)' },
									{ label: 'Share of ECL', value: fmtPct(r.share) },
									{
										label: 'Change in period',
										value: fmtDeltaM(r.ecl - r.ecl_base),
									},
									{ label: 'At start', value: fmtM(r.ecl_base) },
								],
							})}
						/>
					);
				})}
			</svg>
		</div>
	);
};

const TopExposures = ({ rows, limit }: { rows: Overview['top_exposures']; limit: number }) => {
	const list = rows.slice(0, limit);
	const max = Math.max(1, ...list.map((r) => r.ead));
	const { attach, bind, node } = useHoverTip();
	if (!list.length)
		return <p className={styles.empty}>No stage 2 or 3 accounts in this selection.</p>;
	return (
		<div className={styles.pairBars} ref={attach} style={{ position: 'relative' }}>
			{node}
			{list.map((r) => (
				<div
					key={r.account_id}
					className={styles.pairRow}
					{...bind({
						title: `${r.customer} · ${r.account_id}`,
						rows: [
							{ label: 'Product', value: r.product },
							{ label: 'Country', value: r.country },
							{
								label: 'Stage',
								value:
									r.stage_base != null && r.stage_base !== r.stage
										? `${r.stage} (was ${r.stage_base})`
										: String(r.stage),
							},
							{
								label: 'Exposure at default',
								value: fmtM(r.ead),
								color: 'var(--ff-accent-pale)',
							},
							{
								label: 'ECL',
								value: fmtM(r.ecl),
								color: 'var(--ff-lime)',
								strong: true,
							},
							{ label: 'ECL change', value: fmtDeltaM(r.ecl - r.ecl_base) },
							{ label: 'Coverage', value: r.ead ? fmtPct(r.ecl / r.ead, 1) : '—' },
						],
					})}
				>
					<span className={styles.pairLabel}>
						<span className={r.stage === 3 ? styles.stageChip3 : styles.stageChip2}>
							S{r.stage}
						</span>
						{r.customer}
					</span>
					<span className={styles.pairTrack}>
						<span
							className={styles.pairSeg}
							style={{ width: `${(r.ead / max) * 100}%`, background: 'var(--ff-s1)' }}
						>
							<em className={styles.onLight}>{fmtM(r.ead)}</em>
						</span>
						<span className={styles.eclTag}>{fmtM(r.ecl)}</span>
						{r.stage_base != null && r.stage_base < r.stage && (
							<span className={styles.newTag}>was S{r.stage_base}</span>
						)}
					</span>
				</div>
			))}
		</div>
	);
};

type Line = { name: string; color: string; values: number[]; dashed?: boolean };
const LineChart = ({
	months,
	lines,
	fmt,
}: {
	months: string[];
	lines: Line[];
	fmt: (v: number) => string;
}) => {
	const { attach, bind, node } = useHoverTip();
	const [hover, setHover] = useState<number | null>(null);
	const W = 480;
	const H = 200;
	const m = { t: 12, r: 52, b: 24, l: 50 };
	if (months.length < 2) return null;
	const vals = lines.flatMap((l) => l.values);
	const lo0 = Math.min(...vals);
	const hi0 = Math.max(...vals);
	const pad = (hi0 - lo0) * 0.12 || hi0 * 0.1 || 1;
	const lo = Math.max(0, lo0 - pad);
	const hi = hi0 + pad;
	const x = (i: number) => m.l + (i / (months.length - 1)) * (W - m.l - m.r);
	const y = (v: number) => m.t + (1 - (v - lo) / (hi - lo)) * (H - m.t - m.b);
	const ticks = [0, 1, 2, 3].map((i) => lo + ((hi - lo) * i) / 3);
	const half = (W - m.l - m.r) / (months.length - 1) / 2;
	return (
		<div ref={attach} style={{ position: 'relative' }}>
			{node}
			<svg
				viewBox={`0 0 ${W} ${H}`}
				className={styles.fitSvg}
				preserveAspectRatio="xMidYMid meet"
				role="img"
			>
				{ticks.map((t) => (
					<g key={t}>
						<line x1={m.l} x2={W - m.r} y1={y(t)} y2={y(t)} stroke="var(--ff-line)" />
						<text
							x={m.l - 8}
							y={y(t)}
							dy="0.35em"
							textAnchor="end"
							className={styles.tick}
						>
							{fmt(t)}
						</text>
					</g>
				))}
				{months.map((mo, i) => (
					<text key={mo} x={x(i)} y={H - 8} textAnchor="middle" className={styles.tick}>
						{fmtMonth(mo)}
					</text>
				))}
				{lines.map((l) => (
					<g key={l.name}>
						<path
							d={l.values.map((v, i) => `${i ? 'L' : 'M'}${x(i)},${y(v)}`).join('')}
							fill="none"
							stroke={l.color}
							strokeWidth="2.5"
							strokeDasharray={l.dashed ? '5 6' : undefined}
							strokeLinecap="round"
							strokeLinejoin="round"
						/>
						{l.values.map((v, i) => (
							<circle
								key={i}
								cx={x(i)}
								cy={y(v)}
								r={i === l.values.length - 1 || i === hover ? 5 : 3.5}
								fill={l.color}
							/>
						))}
						<text
							x={x(l.values.length - 1) + 9}
							y={y(l.values[l.values.length - 1])}
							dy="0.35em"
							className={styles.endLabel}
							fill={l.color}
						>
							{fmt(l.values[l.values.length - 1])}
						</text>
					</g>
				))}
				{hover != null && (
					<line
						x1={x(hover)}
						x2={x(hover)}
						y1={m.t}
						y2={H - m.b}
						stroke="var(--ff-accent)"
						strokeDasharray="3 4"
						opacity="0.6"
					/>
				)}
				{months.map((mo, i) => {
					const b = bind({
						title: fmtDate(mo),
						rows: lines.map((l) => ({
							label: l.name,
							value: fmt(l.values[i]),
							color: l.color,
						})),
						note:
							lines.length > 1
								? `Gap ${lines[lines.length - 1].name} vs ${lines[0].name}: ${fmt(lines[lines.length - 1].values[i] - lines[0].values[i])}`
								: undefined,
					});
					return (
						<rect
							key={`h${mo}`}
							x={x(i) - half}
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
	);
};

// ---------------------------------------------------------------- popup per tile

const TileChart = ({
	tile,
	data,
	entity,
}: {
	tile: TileId;
	data: Overview;
	entity: Entity | null;
}) => {
	if (tile === 'overview')
		return entity ? (
			<>
				<Legend
					items={[
						['var(--ff-violet)', 'Actual ECL'],
						['var(--ff-muted)', 'Baseline ECL (first month’s coverage)'],
					]}
				/>
				<LineChart
					months={entity.trend.map((t) => t.month)}
					fmt={fmtM}
					lines={[
						{
							name: 'Baseline',
							color: 'var(--ff-muted)',
							values: entity.trend.map((t) => t.baseline),
							dashed: true,
						},
						{
							name: 'Actual',
							color: 'var(--ff-violet)',
							values: entity.trend.map((t) => t.actual),
						},
					]}
				/>
			</>
		) : (
			<div className={styles.skeleton} />
		);
	if (tile === 'stages')
		return (
			<div className={styles.stageModal}>
				<Donut
					rows={data.by_stage}
					accounts={data.kpis.accounts}
					avgPd={data.kpis.avg_pd_12m}
					big
				/>
				{entity && (
					<div className={styles.stageModalLine}>
						<Legend
							items={[
								['var(--ff-s2)', 'Stage 2 share of outstanding'],
								['var(--ff-s3)', 'Stage 3 share of outstanding'],
							]}
						/>
						<LineChart
							months={entity.stage_trend.map((t) => t.d)}
							fmt={(v) => fmtPct(v)}
							lines={[
								{
									name: 'Stage 2',
									color: 'var(--ff-s2)',
									values: entity.stage_trend.map((t) => (t.os2 ?? 0) / t.os),
								},
								{
									name: 'Stage 3',
									color: 'var(--ff-s3)',
									values: entity.stage_trend.map((t) => (t.os3 ?? 0) / t.os),
								},
							]}
						/>
					</div>
				)}
			</div>
		);
	if (tile === 'products')
		return (
			<>
				<Legend
					items={[
						['var(--ff-s2)', 'Stage 2 accounts'],
						['var(--ff-s3)', 'Stage 3 accounts'],
					]}
				/>
				<PairBars
					rows={data.high_risk_products.map((r) => ({
						label: r.product,
						a: r.stage2,
						b: r.stage3,
						delta: r.stage2 + r.stage3 - r.stage2_base - r.stage3_base,
						title: `ECL ${fmtM(r.ecl)} (${fmtDeltaM(r.ecl - r.ecl_base)})`,
					}))}
					a="var(--ff-s2)"
					b="var(--ff-s3)"
				/>
			</>
		);
	if (tile === 'countries') return <CountryBars rows={data.ecl_by_country} big />;
	if (tile === 'sectors') return <Radar rows={data.sector_distribution} />;
	if (tile === 'migrations')
		return (
			<>
				<Legend
					items={[
						['var(--ff-s2)', 'Into stage 2+'],
						['var(--ff-s3)', 'Into stage 3'],
					]}
				/>
				<PairBars
					rows={data.migrations_by_product.map((r) => ({
						label: r.product,
						a: r.to_stage2,
						b: r.to_stage3,
						title: `${r.cured} improved`,
					}))}
					names={['Into stage 2+', 'Into stage 3']}
					a="var(--ff-s2)"
					b="var(--ff-s3)"
				/>
			</>
		);
	return <TopExposures rows={data.top_exposures} limit={10} />;
};

const SEV_LABEL = { high: 'High', medium: 'Medium', low: 'Low' };
type FindingKind = 'change' | 'driver' | 'concentration' | 'outlier' | 'threshold' | 'no_change';
/** what kind of fact a finding is, so the reader sees at once whether it explains, compares or warns */
const KIND_LABEL: Record<FindingKind, string> = {
	change: 'Change',
	driver: 'Driver',
	concentration: 'Concentration',
	outlier: 'Unusual',
	threshold: 'Against a limit',
	no_change: 'No material change',
};

const TileModal = ({
	tile,
	data,
	region,
	product,
	period,
	onClose,
}: {
	tile: TileId;
	data: Overview;
	region: string;
	product: string;
	period: Period;
	onClose: () => void;
}) => {
	const [entity, setEntity] = useState<Entity | null>(null);
	const [insight, setInsight] = useState<Insight | null>(null);
	const [loading, setLoading] = useState(true);
	const [error, setError] = useState<string | null>(null);
	const [showEvidence, setShowEvidence] = useState(false);
	const tenant = useTenant();
	const query = useMemo(() => qs({ region, product, period }), [region, product, period]);

	const load = useCallback(
		async (refresh: boolean) => {
			setLoading(true);
			setError(null);
			try {
				setInsight(
					await getJson<Insight>(
						`/api/ecl-dashboard/insights?${query}&tile=${tile}&lang=${uiLang()}${refresh ? '&refresh=true' : ''}`,
					),
				);
			} catch (e) {
				setError(plainError(e));
			} finally {
				setLoading(false);
			}
		},
		[query, tile],
	);

	useEffect(() => {
		let live = true;
		getJson<Entity>(`/api/ecl-dashboard/entity?${query}`)
			.then((d) => live && setEntity(d))
			.catch(() => undefined);
		void load(false);
		return () => {
			live = false;
		};
	}, [query, load]);

	useEffect(() => {
		const onKey = (e: globalThis.KeyboardEvent) => e.key === 'Escape' && onClose();
		window.addEventListener('keydown', onKey);
		return () => window.removeEventListener('keydown', onKey);
	}, [onClose]);

	const k = data.kpis;
	const scope = `${product === 'all' ? 'All products' : product} · ${region === 'all' ? 'All regions' : region}`;

	return (
		<div
			className={styles.overlay}
			role="dialog"
			aria-modal="true"
			aria-label={TILE_NAMES[tile]}
			onClick={onClose}
		>
			<div className={styles.modal} onClick={(e) => e.stopPropagation()}>
				<button type="button" className={styles.close} onClick={onClose} aria-label="Close">
					×
				</button>
				<p className={styles.modalEyebrow}>
					{tenant?.display_name ? `${tenant.display_name} · ` : ''}
					{scope} · {fmtDate(data.params.asof)} vs {fmtDate(data.params.base)} (
					{PERIOD_LABEL[period]})
				</p>
				<h2 className={styles.modalTitle}>{TILE_NAMES[tile]}</h2>
				<div className={styles.modalBadges}>
					<span>Coverage band</span>
					<Badge tone="lime">{k.coverage_band}</Badge>
					<span>Risk level</span>
					<Badge tone="ink">{k.risk_level}</Badge>
				</div>

				<div className={styles.headline}>
					{insight ? (
						<p className={loading ? styles.dim : ''}>{insight.headline.text}</p>
					) : (
						<span className={styles.skelLine} style={{ width: '70%', height: 22 }} />
					)}
				</div>

				<div className={styles.modalGrid}>
					<div className={styles.modalLeft}>
						<div className={styles.modalChart}>
							<TileChart tile={tile} data={data} entity={entity} />
						</div>
						<div className={styles.modalKpis}>
							<div>
								<span>ECL</span>
								<b>{fmtM(k.ecl)}</b>
							</div>
							<div>
								<span>Movement</span>
								<b style={{ color: deltaColor(k.ecl_movement, 'ECL movement') }}>
									{fmtSignedM(k.ecl_movement)}
								</b>
							</div>
							<div>
								<span>Stage 3 share</span>
								<b>{fmtPct(k.stage3_share)}</b>
							</div>
							<div>
								<span>Coverage</span>
								<b>{fmtPct(k.coverage, 2)}</b>
							</div>
						</div>
					</div>

					<div className={styles.modalCol}>
						<h3 className={styles.modalH}>AI Insights</h3>
						{error && <p className={styles.modalError}>{error}</p>}
						{!insight && loading && <AnalysisSkeleton lines={6} />}
						{insight && (
							<ol className={`${styles.findings} ${loading ? styles.dim : ''}`}>
								{insight.findings.map((f, i) => (
									<li key={i}>
										<span className={styles.findNo}>
											{String(i + 1).padStart(2, '0')}
										</span>
										<div>
											<div className={styles.findHead}>
												<b>{f.title}</b>
												{f.kind && (
													<span className={styles.findKind}>
														{KIND_LABEL[f.kind]}
													</span>
												)}
												<span className={styles[`sev_${f.severity}`]}>
													{SEV_LABEL[f.severity]}
												</span>
											</div>
											<p>{f.text}</p>
											{!f.grounded && (
												<small className={styles.ungrounded}>
													Not in the data:{' '}
													{f.ungrounded_numbers.join(', ')}
												</small>
											)}
										</div>
									</li>
								))}
							</ol>
						)}
					</div>

					<div className={styles.modalCol}>
						<h3 className={styles.modalH}>Recommended actions</h3>
						{!insight && loading && <AnalysisSkeleton lines={4} />}
						{insight && (
							<ul className={`${styles.actions} ${loading ? styles.dim : ''}`}>
								{insight.actions.map((a, i) => (
									<li key={i}>
										<span className={styles.owner}>{a.owner}</span>
										<p>{a.text}</p>
										{!a.grounded && (
											<small className={styles.ungrounded}>
												Not in the data: {a.ungrounded_numbers.join(', ')}
											</small>
										)}
									</li>
								))}
							</ul>
						)}
						<div className={styles.modalActions}>
							<button
								type="button"
								className={styles.limeBtn}
								onClick={() => load(true)}
								disabled={loading}
							>
								{loading ? (
									<span className={styles.spin} />
								) : (
									<span aria-hidden>↻</span>
								)}
								{loading ? 'Checking for new data…' : 'Refresh analysis'}
							</button>
							<button
								type="button"
								className={styles.ghostBtn}
								onClick={() => setShowEvidence((v) => !v)}
								disabled={!insight}
							>
								{showEvidence ? 'Hide evidence' : 'View evidence'}
							</button>
						</div>
						{insight?.refresh_result === 'unchanged' && !loading && (
							<p className={styles.refreshNote}>
								No new data since this analysis was made, so it was kept.
							</p>
						)}
						{insight?.refresh_result === 'regenerated' && !loading && (
							<p className={styles.refreshNote}>
								New data found. The analysis was written again and saved.
							</p>
						)}
						{insight?.data_changed && !loading && (
							<p className={styles.refreshNote}>
								The data has changed since this analysis. Refresh to update it.
							</p>
						)}
						{insight && (
							<p className={styles.genMeta}>
								Saved analysis · {insight.model} ·{' '}
								{new Date(insight.generated_at).toLocaleString('en-GB', {
									day: 'numeric',
									month: 'short',
									hour: '2-digit',
									minute: '2-digit',
								})}{' '}
								· every figure checked against the data
							</p>
						)}
					</div>
				</div>
				{showEvidence && insight && (
					<section className={styles.evidence} aria-label="Evidence">
						<h3 className={styles.modalH}>Evidence</h3>
						<div className={styles.evGrid}>
							{insight.evidence.map((e) => (
								<article key={e.title} className={styles.evItem}>
									<h4>{e.title}</h4>
									<p>{e.text}</p>
									{e.calc && (
										<p className={styles.evCalc}>
											<span>How it is calculated</span>
											{e.calc}
										</p>
									)}
									<p className={styles.evSource}>
										<span>Source</span>
										{e.source}
									</p>
								</article>
							))}
						</div>
					</section>
				)}
			</div>
		</div>
	);
};

const AnalysisSkeleton = ({ lines = 5 }: { lines?: number }) => (
	<div className={styles.skelList}>
		<p className={styles.genMeta}>Claude is reading the data…</p>
		{Array.from({ length: lines }, (_, i) => (
			<span key={i} className={styles.skelLine} style={{ width: `${92 - (i % 3) * 14}%` }} />
		))}
	</div>
);

// ---------------------------------------------------------------- page

export const EclRiskView = () => {
	const [filters, setFilters] = useState<Filters | null>(null);
	const [region, setRegion] = useState('all');
	const [product, setProduct] = useState('all');
	// the reader's default period (Personalization) is where the dashboard starts, until they pick one
	const personal = usePersonal();
	const [picked, setPeriod] = useState<Period | null>(null);
	const period: Period = picked ?? personal?.dashboard_period ?? 'qtd';
	const [data, setData] = useState<Overview | null>(null);
	const [error, setError] = useState<string | null>(null);
	const search = useSearchParams();
	// a link such as /ecl-risk?tile=countries (from the chat's proactive insights) opens that tile's analysis
	const [tile, setTile] = useState<TileId | null>(() => {
		const t = search.get('tile');
		return t && t in TILE_NAMES ? (t as TileId) : null;
	});
	const [view, setView] = useState<'main' | 'draft' | number>('main');
	const [customs, setCustoms] = useState<CustomDash[]>([]);
	const [composing, setComposing] = useState(false);
	const [draft, setDraft] = useState<string | null>(null);
	const [draftError, setDraftError] = useState<string | null>(null);

	useEffect(() => {
		getJson<CustomDash[]>('/api/ecl-dashboard/custom')
			.then(setCustoms)
			.catch(() => setCustoms([]));
	}, []);
	const current = typeof view === 'number' ? customs.find((c) => c.id === view) : undefined;
	const scope = useMemo(() => ({ region, product, period }), [region, product, period]);
	const onDraftCreated = useCallback((d: CustomDash) => {
		setCustoms((cs) => [...cs, d]);
		setView(d.id);
		setDraft(null);
	}, []);
	const onDraftFailed = useCallback((m: string) => {
		setDraft(null);
		setDraftError(m);
		setView('main');
	}, []);

	useEffect(() => {
		getJson<Filters>('/api/ecl-dashboard/filters')
			.then(setFilters)
			.catch((e) => setError(String(e.message ?? e)));
	}, []);

	useEffect(() => {
		let live = true;
		getJson<Overview>(`/api/ecl-dashboard/overview?${qs({ region, product, period })}`)
			.then((d) => {
				if (live) {
					setData(d);
					setError(null);
				}
			})
			.catch((e) => live && setError(String(e.message ?? e)));
		return () => {
			live = false;
		};
	}, [region, product, period]);

	const k = data?.kpis;
	const open = (t: TileId) => () => data && setTile(t);

	// a difference reads green, red or black (lib/deltaTone.ts): the fourth item is its colour
	const kpis: [string, string | undefined, string | undefined, string?][] = [
		['ECL', k && fmtM(k.ecl), k && `coverage ${fmtPct(k.coverage, 2)}`],
		[
			'ECL movement',
			k && fmtSignedM(k.ecl_movement),
			k && `${fmtPct(k.ecl_growth)} ${PERIOD_LABEL[period]}`,
			k ? deltaColor(k.ecl_movement, 'ECL movement') : undefined,
		],
		['Stage 2 share', k && fmtPct(k.stage2_share), 'of outstanding'],
		[
			'Stage 3 share',
			k && fmtPct(k.stage3_share),
			k && `${k.stage3_accounts} of ${k.accounts} accounts`,
		],
		[
			'New stage 2/3',
			k && String(k.migrations_to_s2),
			k && `${k.migrations_to_s3} into stage 3`,
		],
		['Cure rate', k && fmtPct(k.cure_rate), 'stage 2 → 1'],
	];

	return (
		<div className={styles.page}>
			<div className={styles.inner}>
				<nav className={styles.switcher} aria-label="Dashboards">
					<button
						type="button"
						className={view === 'main' ? styles.swOn : styles.sw}
						onClick={() => setView('main')}
					>
						ECL overview
					</button>
					{customs.map((c) => (
						<button
							key={c.id}
							type="button"
							className={view === c.id ? styles.swOn : styles.sw}
							onClick={() => setView(c.id)}
							title={c.prompt}
						>
							{c.name}
						</button>
					))}
					{draft && (
						<button
							type="button"
							className={view === 'draft' ? styles.swOn : styles.sw}
							onClick={() => setView('draft')}
						>
							<span className={styles.liveDotInline} /> Composing…
						</button>
					)}
					<button
						type="button"
						className={styles.swAdd}
						onClick={() => setComposing(true)}
						aria-label="New custom dashboard"
						title="New custom dashboard"
					>
						+
					</button>
				</nav>
				<header className={styles.top}>
					<div className={styles.titleBlock}>
						<h1
							className={
								current || view === 'draft'
									? `${styles.h1} ${styles.h1Custom}`
									: styles.h1
							}
							title={current?.name}
						>
							{current
								? current.name
								: view === 'draft'
									? 'New dashboard'
									: 'ECL Narrator'}
						</h1>
						<div className={styles.subline}>
							{data && (
								<span className={styles.muted}>
									{fmtDate(data.params.asof)} vs {fmtDate(data.params.base)}
								</span>
							)}
						</div>
					</div>
					<div className={styles.controls}>
						<select
							aria-label="Region"
							className={styles.select}
							value={region}
							onChange={(e) => setRegion(e.target.value)}
						>
							<option value="all">All regions</option>
							{filters?.regions.map((r) => (
								<option key={r}>{r}</option>
							))}
						</select>
						<select
							aria-label="Product"
							className={styles.select}
							value={product}
							onChange={(e) => setProduct(e.target.value)}
						>
							<option value="all">All products</option>
							{filters?.products.map((p) => (
								<option key={p}>{p}</option>
							))}
						</select>
						<div className={styles.pills} role="group" aria-label="Comparison period">
							{(Object.keys(PERIOD_LABEL) as Period[]).map((p) => (
								<button
									type="button"
									key={p}
									aria-pressed={period === p}
									className={period === p ? styles.pillOn : styles.pill}
									onClick={() => setPeriod(p)}
								>
									{PERIOD_LABEL[p]}
								</button>
							))}
						</div>
						<ReportButton region={region} product={product} period={period} />
					</div>
				</header>

				{error && <p className={styles.error}>{error}</p>}
				{draftError && view === 'main' && (
					<p className={styles.error}>
						The dashboard could not be composed: {draftError}
					</p>
				)}

				{view === 'draft' && draft ? (
					<DraftDashboard
						prompt={draft}
						filters={scope}
						onCreated={onDraftCreated}
						onFailed={onDraftFailed}
					/>
				) : current ? (
					<CustomDashboard
						key={current.id}
						dash={current}
						filters={scope}
						onChange={(d) => setCustoms((cs) => cs.map((c) => (c.id === d.id ? d : c)))}
						onDelete={() => {
							setCustoms((cs) => cs.filter((c) => c.id !== current.id));
							setView('main');
						}}
					/>
				) : (
					<>
						<div className={styles.kpis}>
							{kpis.map(([label, val, sub, color]) => (
								<div key={label} className={styles.kpi}>
									<span className={styles.kpiLabel}>{label}</span>
									<span
										className={styles.kpiVal}
										style={color ? { color } : undefined}
									>
										{val ?? '—'}
									</span>
									<span className={styles.kpiSub}>{sub ?? ''}</span>
								</div>
							))}
						</div>

						<div className={styles.grid}>
							<Tile
								title="Exposure by stage"
								note="Outstanding per IFRS 9 stage · change in the period"
								onOpen={open('stages')}
							>
								{data ? (
									<Donut
										rows={data.by_stage}
										accounts={data.kpis.accounts}
										avgPd={data.kpis.avg_pd_12m}
									/>
								) : (
									<div className={styles.skeleton} />
								)}
							</Tile>
							<Tile
								title="High risk products"
								note="Accounts in stage 2 and 3 · change in the period"
								legend={
									<Legend
										items={[
											['var(--ff-s2)', 'Stage 2'],
											['var(--ff-s3)', 'Stage 3'],
										]}
									/>
								}
								onOpen={open('products')}
							>
								{data ? (
									<PairBars
										rows={data.high_risk_products.map((r) => ({
											label: r.product,
											a: r.stage2,
											b: r.stage3,
											delta:
												r.stage2 + r.stage3 - r.stage2_base - r.stage3_base,
											title: `ECL ${fmtM(r.ecl)} (${fmtDeltaM(r.ecl - r.ecl_base)})`,
										}))}
										a="var(--ff-s2)"
										b="var(--ff-s3)"
									/>
								) : (
									<div className={styles.skeleton} />
								)}
							</Tile>
							<Tile
								title="ECL by country"
								note="ECL allowance · change in the period"
								onOpen={open('countries')}
							>
								{data ? (
									<CountryBars rows={data.ecl_by_country} />
								) : (
									<div className={styles.skeleton} />
								)}
							</Tile>
							<Tile
								title="Sector distribution"
								note="Share of ECL · change in the period"
								onOpen={open('sectors')}
							>
								{data ? (
									<Radar rows={data.sector_distribution} />
								) : (
									<div className={styles.skeleton} />
								)}
							</Tile>
							<Tile
								title="Stage migrations"
								note={`Moved since ${data ? fmtDate(data.params.base) : 'base date'}`}
								legend={
									<Legend
										items={[
											['var(--ff-s2)', 'Into stage 2+'],
											['var(--ff-s3)', 'Into stage 3'],
										]}
									/>
								}
								onOpen={open('migrations')}
							>
								{data ? (
									<PairBars
										names={['Into stage 2+', 'Into stage 3']}
										rows={data.migrations_by_product
											.filter((r) => r.to_stage2 + r.to_stage3 > 0)
											.map((r) => ({
												label: r.product,
												a: r.to_stage2,
												b: r.to_stage3,
												title: `${r.cured} improved`,
											}))}
										a="var(--ff-s2)"
										b="var(--ff-s3)"
									/>
								) : (
									<div className={styles.skeleton} />
								)}
							</Tile>
							<Tile
								title="Largest stage 2/3 exposures"
								note="Exposure at default · ECL in bold · stage moves in the period"
								onOpen={open('exposures')}
							>
								{data ? (
									<TopExposures rows={data.top_exposures} limit={6} />
								) : (
									<div className={styles.skeleton} />
								)}
							</Tile>
						</div>
					</>
				)}
			</div>
			{composing && (
				<ComposeDialog
					onClose={() => setComposing(false)}
					onSubmit={(p) => {
						setComposing(false);
						setDraftError(null);
						setDraft(p);
						setView('draft');
					}}
				/>
			)}

			{tile &&
				data &&
				createPortal(
					<div className={styles.portalRoot}>
						<TileModal
							tile={tile}
							data={data}
							region={region}
							product={product}
							period={period}
							onClose={() => setTile(null)}
						/>
					</div>,
					document.body,
				)}
		</div>
	);
};
