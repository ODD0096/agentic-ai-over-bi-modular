'use client';

/* Dashboard 04 — Peer Benchmarking (spec v2.0 D5, K, W07; ADR-FPA-008): the own company's reported KPIs against a
   peer basket. Two separate sets, never pooled: the real one from SEC EDGAR XBRL filings and a SYNTHETIC fixture of
   fictional companies, labelled as such on every view of it. Percentiles appear only with enough valid peers (the
   API's statistics.status); otherwise the raw values and the count are shown. "Reviewed only" is the official basis,
   the other an unreviewed preview, with the API's own basis label. A person confirms facts and basket membership;
   any benchmark-based change in Scenarios is a hypothetical what-if, never applied automatically. */

import Link from 'next/link';
import { useEffect, useState } from 'react';
import w from '@/components/work/work.module.css';
import { DashboardFrame } from './DashboardFrame';
import { PageShell } from './embed';
import { FpaError, fpa, post } from './api';
import s from './fpa.module.css';
import { num, pct, type Money } from './format';
import p from './peers.module.css';
import type { Context, Tile } from './types';
import {
	Card,
	Dialog,
	KpiStrip,
	Loading,
	Problem,
	ReasonField,
	Section,
	Status,
	useFpa,
} from './ui';

type Stats = {
	status: string;
	n_valid: number;
	min_valid_peers: number;
	median?: number;
	p25?: number;
	p75?: number;
	min?: number;
	max?: number;
	interpolation?: string;
	coverage_label: string;
};

type Kpi = {
	metric_id: string;
	name: string;
	unit: string;
	formula: string;
	non_gaap: boolean;
	non_gaap_label: string | null;
	favourable_direction: 'higher' | 'lower' | 'neutral' | string;
	status: string;
	statistics: Stats;
	included: {
		company_id: string;
		company_name: string | null;
		value: number;
		review_status?: string | null;
	}[];
	excluded: {
		company_id: string;
		company_name: string | null;
		value: number | null;
		exclusion_reasons: string[];
	}[];
	not_available: { company_id: string; company_name: string | null; na_reasons: string[] }[];
	own_value: number | null;
	own_status: string | null;
	own_reason: string | null;
	delta_to_median: number | null;
	rank: number | null;
	rank_of: number | null;
	rank_label: string | null;
};

type Company = {
	company_id: string;
	name: string | null;
	issuer_name: string | null;
	ticker: string | null;
	cik: string | null;
	sector: string | null;
	fiscal_year_end: string | null;
	synthetic: boolean;
	review_status: string;
	source: Record<string, unknown> | null;
};

type Bench = {
	basket: {
		id: string;
		name: string;
		sector: string;
		synthetic: boolean;
		status: string;
		version: number;
	};
	fiscal_year: number | null;
	min_peers: number;
	basis: string;
	synthetic: boolean;
	companies: Company[];
	reviewed_companies: number;
	kpis: Kpi[];
	years: number[];
};

type Basket = {
	id: string;
	name: string;
	sector: string;
	synthetic: boolean;
	status: string;
	version: number;
	members: { company_id: string; included: boolean; note?: string | null }[];
	included: number;
	reviewed_companies: number;
	snapshot: { id: string; hash: string; published_at: string; state: string } | null;
};

const SYNTHETIC = 'SYNTHETIC fixture — fictional companies, not for decisions';

const str = (x: unknown): string | null =>
	typeof x === 'string' && x ? x : typeof x === 'number' ? String(x) : null;
const human = (v: string | null | undefined) => (v ? v.replace(/_/g, ' ') : '—');
const errText = (e: unknown) => (e instanceof FpaError ? e.message : String(e));

// SEC filers are registered in capitals ("C.H. ROBINSON WORLDWIDE, INC."): shown in title case, the stored name kept
const SMALL = new Set(['of', 'and', 'the', 'for', 'in', 'on', 'at', 'de', 'du']);
const SUFFIX: Record<string, string> = {
	INC: 'Inc',
	CORP: 'Corp',
	CO: 'Co',
	LTD: 'Ltd',
	LLC: 'LLC',
	LP: 'LP',
	PLC: 'PLC',
	NV: 'NV',
	SA: 'SA',
	AG: 'AG',
	USA: 'USA',
	US: 'US',
	II: 'II',
	III: 'III',
};
/** A company name for reading: all-caps filer names in title case ("Ryder System Inc"); mixed case is kept. */
export function issuerName(n: string | null | undefined, fallback = '—'): string {
	if (!n) return fallback;
	if (/[a-z]/.test(n)) return n;
	return n
		.toLowerCase()
		.split(/(\s+)/)
		.map((word, i) => {
			if (/^\s+$/.test(word)) return word;
			const bare = word.replace(/[^a-z]/g, '').toUpperCase();
			if (SUFFIX[bare]) return word.toUpperCase().replace(bare, SUFFIX[bare]);
			if (i > 0 && SMALL.has(word)) return word;
			// initials ("c.h." → "C.H."), otherwise the first letter up
			if (/^([a-z]\.)+,?$/.test(word)) return word.toUpperCase();
			return word.replace(/[a-z]/, (c) => c.toUpperCase());
		})
		.join('');
}

function fmtKpi(v: number | null | undefined, unit: string): string {
	if (v === null || v === undefined || !Number.isFinite(v)) return '—';
	if (unit === 'ratio') return pct(v, 1, true);
	if (unit === 'days') return `${num(v, 0)} d`;
	if (unit === 'multiple') return `${num(v, 2)}×`;
	return num(v, 2);
}

function fmtDelta(v: number | null | undefined, unit: string): string {
	if (v === null || v === undefined || !Number.isFinite(v)) return '—';
	const sign = v > 0 ? '+' : v < 0 ? '−' : '';
	const a = Math.abs(v);
	if (unit === 'ratio') return `${sign}${num(a * 100, 1)} pp`;
	if (unit === 'days') return `${sign}${num(a, 0)} d`;
	if (unit === 'multiple') return `${sign}${num(a, 2)}×`;
	return `${sign}${num(a, 2)}`;
}

/** Better or worse than the peer median by the KPI's own favourable direction; null when not comparable. */
function side(k: Kpi): 'better' | 'worse' | 'level' | null {
	if (k.delta_to_median === null || k.statistics.status !== 'ok') return null;
	if (k.favourable_direction !== 'higher' && k.favourable_direction !== 'lower') return null;
	if (k.delta_to_median === 0) return 'level';
	return (k.favourable_direction === 'higher') === k.delta_to_median > 0 ? 'better' : 'worse';
}

const direction = (d: string) =>
	d === 'higher'
		? 'higher is favourable'
		: d === 'lower'
			? 'lower is favourable'
			: 'no favourable direction';

export function PeerBenchmarkingDashboard() {
	const ctx = useFpa<Context>('/fpa/context');
	if (ctx.error)
		return (
			<PageShell>
				<Problem error={ctx.error} />
			</PageShell>
		);
	if (!ctx.data)
		return (
			<PageShell>
				<Loading />
			</PageShell>
		);
	return (
		<DashboardFrame
			ctx={ctx.data}
			current="peer_benchmarking"
			question="How do we compare with reviewed peers on reported KPIs?"
		>
			<PeersBody
				ctx={ctx.data}
				money={{ currency: ctx.data.currency, scale: ctx.data.scale }}
			/>
		</DashboardFrame>
	);
}

function PeersBody({ ctx, money }: { ctx: Context; money: Money }) {
	const bk = useFpa<{ baskets: Basket[] }>('/fpa/peers/baskets');
	const [picked, setPicked] = useState<string | null>(null);
	const [reviewedOnly, setReviewedOnly] = useState(true);
	const [fy, setFy] = useState<number | null>(null);
	const [tile, setTile] = useState<Tile | null>(null);
	const [metric, setMetric] = useState<string | null>(null);
	const [evidence, setEvidence] = useState<string | null>(null);
	const [review, setReview] = useState<{ company: string | null } | null>(null);
	const perms = ctx.scope.permissions;
	// the synthetic fixture baskets are for administrators (screens and tests), never offered to a business seat
	const admin = perms.includes('fpa:configure');
	const baskets = (bk.data?.baskets ?? []).filter((b) => admin || !b.synthetic);
	// the real (SEC) basket first; a synthetic one is selectable but never the default
	const ordered = [...baskets.filter((b) => !b.synthetic), ...baskets.filter((b) => b.synthetic)];
	const basket = ordered.find((b) => b.id === picked) ?? ordered[0] ?? null;
	const q = basket
		? `/fpa/peers?${new URLSearchParams({
				basket_id: basket.id,
				reviewed_only: String(reviewedOnly),
				...(fy !== null ? { fiscal_year: String(fy) } : {}),
			}).toString()}`
		: null;
	const v = useFpa<Bench>(q);
	// the other basis too, so the coverage counts name both and never contradict the headline strip (preview)
	const qOther = q
		? q.replace(`reviewed_only=${reviewedOnly}`, `reviewed_only=${!reviewedOnly}`)
		: null;
	const other = useFpa<Bench>(qOther);
	const canReview = perms.includes('fpa:peer:review');
	const canEditBasket = canReview || perms.includes('fpa:peer:extract');
	if (bk.error) return <Problem error={bk.error} />;
	if (!bk.data) return <Loading what="Loading the peer baskets…" />;
	if (!ordered.length || !basket)
		return (
			<div className={w.empty} role="status">
				<b>No peer basket yet</b>
				<p className={w.muted}>
					The sector&apos;s peer sets are not loaded for this organisation (they need a
					sector in its profile).
				</p>
			</div>
		);
	const synthetic = basket.synthetic;
	const fresh =
		v.data && v.data.basket.id === basket.id && (fy === null || v.data.fiscal_year === fy)
			? v.data
			: null;
	const reload = () => {
		bk.reload();
		v.reload();
	};
	const controls = (
		<div className={s.headRow}>
			<div className={s.context}>
				<label className={s.chip}>
					Peer basket{' '}
					<select
						className={s.chip}
						value={basket.id}
						onChange={(e) => {
							setPicked(e.target.value);
							setFy(null);
						}}
						aria-label="Peer basket"
					>
						{ordered.map((b) => (
							<option key={b.id} value={b.id}>
								{b.synthetic ? `SYNTHETIC fixture · ${b.name}` : b.name}
							</option>
						))}
					</select>
				</label>
				<div className={s.pillRow} role="radiogroup" aria-label="Benchmark basis">
					<button
						type="button"
						role="radio"
						aria-checked={reviewedOnly}
						className={`${s.pill} ${reviewedOnly ? s.pillOn : ''}`}
						onClick={() => setReviewedOnly(true)}
					>
						Reviewed only (official)
					</button>
					<button
						type="button"
						role="radio"
						aria-checked={!reviewedOnly}
						className={`${s.pill} ${!reviewedOnly ? s.pillOn : ''}`}
						onClick={() => setReviewedOnly(false)}
					>
						Unreviewed preview
					</button>
				</div>
				{fresh?.years.length ? (
					<label className={s.chip}>
						Fiscal year{' '}
						<select
							className={s.chip}
							value={String(fy ?? fresh.fiscal_year ?? '')}
							onChange={(e) => setFy(Number(e.target.value))}
							aria-label="Fiscal year"
						>
							{fresh.fiscal_year === null ? <option value="">—</option> : null}
							{fresh.years.map((y) => (
								<option key={y} value={String(y)}>
									FY{y}
								</option>
							))}
						</select>
					</label>
				) : null}
				<Status value={basket.status} />
				{basket.snapshot ? (
					<Status value={`Snapshot ${basket.snapshot.id} · ${basket.snapshot.state}`} />
				) : null}
			</div>
			<div className={w.row}>
				{canEditBasket ? (
					<button
						type="button"
						className={w.ghost}
						onClick={() => setReview({ company: null })}
					>
						Peer review
					</button>
				) : null}
				<Link className={w.ghost} href="/dashboards/planning?tab=scenarios">
					Open in Scenarios
				</Link>
				<Link className={w.primary} href="/projects?new=W07">
					Create peer review
				</Link>
			</div>
		</div>
	);
	return (
		<div className={s.frame}>
			{synthetic ? (
				<p className={s.banner} role="note">
					{SYNTHETIC}
				</p>
			) : null}
			{controls}
			{v.error ? <Problem error={v.error} /> : null}
			{!fresh && !v.error ? <Loading what="Computing the benchmark…" /> : null}
			{fresh ? (
				<BenchView
					d={fresh}
					ctx={ctx}
					money={money}
					onTile={setTile}
					onMetric={setMetric}
					onEvidence={setEvidence}
					other={
						other.data && other.data.basket.id === fresh.basket.id ? other.data : null
					}
					reviewedOnly={reviewedOnly}
					onReview={
						canReview && !fresh.synthetic ? (c) => setReview({ company: c }) : null
					}
				/>
			) : null}
			{tile ? (
				<Dialog
					title={tile.label}
					sub="How this figure is derived"
					onClose={() => setTile(null)}
					side
				>
					{synthetic ? <p className={s.banner}>{SYNTHETIC}</p> : null}
					<Section title="Definition">
						<p className={w.muted}>{tile.basis}</p>
					</Section>
					<Section title="Basis">
						<p className={w.muted}>
							{fresh
								? `${fresh.basis}; FY${fresh.fiscal_year ?? '—'}; basket ${fresh.basket.name}.`
								: '—'}
						</p>
					</Section>
				</Dialog>
			) : null}
			{metric && fresh ? (
				<MetricDetail
					k={fresh.kpis.find((x) => x.metric_id === metric) ?? null}
					d={fresh}
					own={ctx.organisation}
					onClose={() => setMetric(null)}
				/>
			) : null}
			{evidence && fresh ? (
				<EvidenceDialog
					c={fresh.companies.find((x) => x.company_id === evidence) ?? null}
					d={fresh}
					onClose={() => setEvidence(null)}
				/>
			) : null}
			{review && fresh ? (
				<ReviewDialog
					d={fresh}
					basket={basket}
					initial={review.company}
					canReview={canReview}
					canExtract={canEditBasket}
					onClose={() => setReview(null)}
					onDone={reload}
				/>
			) : null}
		</div>
	);
}

function BenchView({
	d,
	other,
	reviewedOnly,
	ctx,
	money,
	onTile,
	onMetric,
	onEvidence,
	onReview,
}: {
	d: Bench;
	/** the same basket on the other basis (reviewed ↔ preview), for the coverage counts */
	other: Bench | null;
	reviewedOnly: boolean;
	ctx: Context;
	money: Money;
	onTile: (t: Tile) => void;
	onMetric: (id: string) => void;
	onEvidence: (id: string) => void;
	onReview: ((company: string) => void) | null;
}) {
	const ok = d.kpis.filter((k) => k.statistics.status === 'ok').length;
	const okOther = other ? other.kpis.filter((k) => k.statistics.status === 'ok').length : null;
	const okPreview = reviewedOnly ? okOther : ok;
	const okReviewed = reviewedOnly ? ok : okOther;
	const n = d.kpis.length;
	const basisWord = reviewedOnly ? 'reviewed' : 'in preview';
	const sides = d.kpis.map(side);
	const better = sides.filter((x) => x === 'better').length;
	const comparable = sides.filter((x) => x !== null).length;
	const notComparable = d.kpis.length - comparable;
	const tiles: Tile[] = [
		{
			id: 'peer_companies',
			label: 'Peer companies',
			value: d.companies.length,
			unit: 'count',
			basis: `companies included in the basket "${d.basket.name}"`,
		},
		{
			id: 'kpi_coverage',
			label: 'KPIs with a peer median',
			// both bases named, so this never contradicts the headline strip (which counts the preview)
			value: [
				okPreview !== null ? `${okPreview} of ${n} in preview` : null,
				okReviewed !== null ? `${okReviewed} of ${n} reviewed` : null,
			]
				.filter(Boolean)
				.join(' · '),
			unit: 'text',
			basis: `KPIs with at least ${d.min_peers} valid peers (percentiles shown), counted on the unreviewed preview and on reviewed filings only; the view below uses ${reviewedOnly ? 'reviewed filings only' : 'the unreviewed preview'}`,
		},
		{
			id: 'sector_position',
			label: `Sector position, ${basisWord}`,
			value: comparable
				? `${better} of ${comparable} better`
				: reviewedOnly
					? 'Nothing reviewed yet'
					: 'Not comparable',
			unit: 'text',
			basis: `KPIs on the favourable side of the peer median, of those comparable; ${notComparable} not comparable (no median, no own value or no favourable direction)`,
		},
		{
			id: 'reports_reviewed',
			label: 'Reports reviewed',
			value: `${d.reviewed_companies} of ${d.companies.length}`,
			unit: 'text',
			basis: d.synthetic
				? 'synthetic fixture companies are never reviewed into a benchmark'
				: 'companies whose extracted filing facts a reviewer confirmed',
		},
	];
	const ownMissing = d.kpis.filter((k) => k.own_value === null);
	const withIssues = d.kpis.filter((k) => k.excluded.length || k.not_available.length);
	return (
		<>
			<KpiStrip tiles={tiles} money={money} onOpen={onTile} />
			<div className={s.split}>
				<Card
					title={`${ctx.organisation} vs peers · FY${d.fiscal_year ?? '—'}`}
					actions={<Status value={`Basis: ${d.basis}`} />}
				>
					<div className={p.legend} aria-hidden="true">
						<span>
							<span className={p.keyDiamond} />
							{ctx.organisation}
						</span>
						<span>
							<span className={p.keyBand} />
							P25–P75
						</span>
						<span>
							<span className={p.keyMedian} />
							Median
						</span>
						<span>
							<span className={p.keyDot} />
							Peer value
						</span>
					</div>
					<div className={p.kpis}>
						{d.kpis.map((k) => (
							<KpiRow
								key={k.metric_id}
								k={k}
								own={ctx.organisation}
								onOpen={() => onMetric(k.metric_id)}
							/>
						))}
						{!d.kpis.length ? (
							<p className={w.muted}>No KPIs in this benchmark.</p>
						) : null}
					</div>
					<p className={w.small}>
						Percentiles only with at least {d.min_peers} valid peers; every included
						peer value is drawn, none is hidden. Ratios in %, days in d, multiples in ×;
						the delta to the median of a ratio is in percentage points. Own values are
						computed from {ctx.organisation}&apos;s closed actuals with the same
						formulas.
					</p>
					<p className={w.small}>
						Open in Scenarios starts a hypothetical what-if that you set yourself; a
						benchmark never changes a driver automatically.
					</p>
				</Card>
				<div className={s.frame}>
					<Card title="Peer insights">
						{ownMissing.length ? (
							<Section title={`${ctx.organisation}: not available`}>
								<ul className={s.evidence}>
									{ownMissing.map((k) => (
										<li key={k.metric_id}>
											{k.name}: {k.own_reason ?? 'no value'}
										</li>
									))}
								</ul>
							</Section>
						) : null}
						{withIssues.map((k) => (
							<details key={k.metric_id} className={p.details}>
								<summary>
									{k.name} · {k.excluded.length} excluded,{' '}
									{k.not_available.length} not available
								</summary>
								<ul className={s.evidence}>
									{k.excluded.map((x) => (
										<li key={`x-${x.company_id}`}>
											<b>{issuerName(x.company_name, x.company_id)}</b>{' '}
											excluded ({fmtKpi(x.value, k.unit)}):{' '}
											{x.exclusion_reasons.join('; ')}
										</li>
									))}
									{k.not_available.map((x) => (
										<li key={`n-${x.company_id}`}>
											<b>{issuerName(x.company_name, x.company_id)}</b> not
											available: {x.na_reasons.join('; ')}
										</li>
									))}
								</ul>
							</details>
						))}
						{!withIssues.length && !ownMissing.length ? (
							<p className={w.muted}>
								Every peer value is included and every own value is available.
							</p>
						) : null}
					</Card>
					<Card title="Source freshness">
						<ul className={w.list}>
							{d.companies.map((c) => {
								const url = str(c.source?.document_url);
								const fetched = str(c.source?.fetched_at);
								return (
									<li key={c.company_id} className={w.listRow}>
										<span className={w.listMain}>
											<span>
												<b>{issuerName(c.name, c.company_id)}</b>
												{c.ticker ? ` · ${c.ticker}` : ''}
											</span>
											<span className={w.small}>
												{fetched
													? `Fetched ${fetched.slice(0, 10)}`
													: c.synthetic
														? 'Generated fixture, no source document'
														: 'Fetch time not recorded'}
												{url ? (
													<>
														{' · '}
														<a
															className={w.link}
															href={url}
															target="_blank"
															rel="noopener noreferrer"
														>
															Source document
														</a>
													</>
												) : null}
											</span>
										</span>
										<span className={w.row}>
											<Status value={human(c.review_status)} />
											<button
												type="button"
												className={w.ghost}
												onClick={() => onEvidence(c.company_id)}
											>
												Evidence
											</button>
											{onReview ? (
												<button
													type="button"
													className={w.ghost}
													onClick={() => onReview(c.company_id)}
												>
													Review
												</button>
											) : null}
										</span>
									</li>
								);
							})}
							{!d.companies.length ? (
								<li className={w.muted}>
									No companies are included in this basket.
								</li>
							) : null}
						</ul>
					</Card>
				</div>
			</div>
		</>
	);
}

function KpiRow({ k, own, onOpen }: { k: Kpi; own: string; onOpen: () => void }) {
	const st = k.statistics;
	const ok =
		st.status === 'ok' &&
		st.median !== undefined &&
		st.p25 !== undefined &&
		st.p75 !== undefined;
	const peers = k.included.map((x) => x.value).filter((x) => Number.isFinite(x));
	const all = [
		...peers,
		...(k.own_value !== null ? [k.own_value] : []),
		...(ok ? [st.p25 as number, st.p75 as number] : []),
	];
	let lo = all.length ? Math.min(...all) : 0;
	let hi = all.length ? Math.max(...all) : 1;
	const pad = (hi - lo) * 0.06 || Math.abs(hi) * 0.1 || 1;
	lo -= pad;
	hi += pad;
	const at = (x: number) => `${((x - lo) / (hi - lo)) * 100}%`;
	const rel = side(k);
	const describe = `${k.name}: ${own} ${fmtKpi(k.own_value, k.unit)}; ${
		ok
			? `peer median ${fmtKpi(st.median, k.unit)}, P25 ${fmtKpi(st.p25, k.unit)}, P75 ${fmtKpi(st.p75, k.unit)}`
			: `${st.n_valid} valid peers, no percentiles`
	}; ${peers.length} peer values: ${peers.map((x) => fmtKpi(x, k.unit)).join(', ') || 'none'}`;
	return (
		<div className={p.kpiRow}>
			<div className={p.name}>
				<button
					type="button"
					className={s.rowBtn}
					onClick={onOpen}
					aria-label={`Metric detail: ${k.name}`}
				>
					<b>{k.name}</b>
				</button>
				<span className={w.small}>{direction(k.favourable_direction)}</span>
				{k.non_gaap ? (
					<span title={k.non_gaap_label ?? undefined}>
						<Status value="Non-GAAP" />{' '}
						<span className={w.small}>{k.non_gaap_label}</span>
					</span>
				) : null}
			</div>
			<div className={p.track} role="img" aria-label={describe}>
				{all.length ? (
					<>
						<span className={p.axis} />
						{ok ? (
							<>
								<span
									className={p.band}
									style={{
										left: at(st.p25 as number),
										width: `calc(${at(st.p75 as number)} - ${at(st.p25 as number)})`,
									}}
								/>
								<span
									className={p.median}
									style={{ left: at(st.median as number) }}
								/>
							</>
						) : null}
						{peers.map((x, i) => (
							<span
								key={`${k.metric_id}-${i}`}
								className={p.dot}
								style={{ left: at(x) }}
							/>
						))}
						{k.own_value !== null ? (
							<span className={p.diamond} style={{ left: at(k.own_value) }} />
						) : null}
					</>
				) : (
					<span className={w.small}>No values to draw.</span>
				)}
			</div>
			<div className={p.nums}>
				<span>
					{own}: <b>{fmtKpi(k.own_value, k.unit)}</b>
					{k.own_value === null && k.own_reason ? (
						<span className={w.small}> ({k.own_reason})</span>
					) : null}
				</span>
				{ok ? (
					<span className={w.small}>
						Median {fmtKpi(st.median, k.unit)} · P25–P75 {fmtKpi(st.p25, k.unit)} –{' '}
						{fmtKpi(st.p75, k.unit)} · n {st.n_valid}
					</span>
				) : (
					<span className={w.small}>
						{st.n_valid} valid peer{st.n_valid === 1 ? '' : 's'}, at least{' '}
						{st.min_valid_peers} needed — no percentiles
					</span>
				)}
				{k.delta_to_median !== null ? (
					<span
						className={rel === 'better' ? s.good : rel === 'worse' ? s.bad : undefined}
					>
						Δ to median {fmtDelta(k.delta_to_median, k.unit)}
						{rel ? ` (${rel})` : ' (no favourable direction)'}
					</span>
				) : null}
				{k.rank_label ? <span className={w.small}>{k.rank_label}</span> : null}
			</div>
		</div>
	);
}

function MetricDetail({
	k,
	d,
	own,
	onClose,
}: {
	k: Kpi | null;
	d: Bench;
	own: string;
	onClose: () => void;
}) {
	if (!k)
		return (
			<Dialog title="Metric detail" onClose={onClose} side>
				<p className={w.muted}>This KPI is not in the current benchmark.</p>
			</Dialog>
		);
	const st = k.statistics;
	return (
		<Dialog
			title={`Metric detail · ${k.name}`}
			sub={`${d.basis} · FY${d.fiscal_year ?? '—'} · ${d.basket.name}`}
			onClose={onClose}
			side
		>
			{d.synthetic ? <p className={s.banner}>{SYNTHETIC}</p> : null}
			<Section title="Definition">
				<ul className={s.evidence}>
					<li>
						Formula: <span className={s.mono}>{k.formula}</span>
					</li>
					<li>
						Unit:{' '}
						{k.unit === 'ratio'
							? 'ratio, shown as %'
							: k.unit === 'days'
								? 'days'
								: k.unit === 'multiple'
									? 'multiple (×)'
									: k.unit}{' '}
						· {direction(k.favourable_direction)}
					</li>
					{k.non_gaap ? <li>Non-GAAP: {k.non_gaap_label ?? 'yes'}</li> : null}
				</ul>
			</Section>
			<Section title="Peer statistics">
				{st.status === 'ok' ? (
					<ul className={s.evidence}>
						<li>
							Median {fmtKpi(st.median, k.unit)} · P25 {fmtKpi(st.p25, k.unit)} · P75{' '}
							{fmtKpi(st.p75, k.unit)}
						</li>
						<li>
							Min {fmtKpi(st.min, k.unit)} · max {fmtKpi(st.max, k.unit)} ·{' '}
							{st.n_valid} valid peers (at least {st.min_valid_peers} needed)
						</li>
						{st.interpolation ? <li>Percentiles: {st.interpolation}</li> : null}
					</ul>
				) : (
					<p className={w.muted}>
						{st.n_valid} valid peer{st.n_valid === 1 ? '' : 's'}, at least{' '}
						{st.min_valid_peers} needed — no percentiles.
					</p>
				)}
			</Section>
			<Section title={own}>
				<ul className={s.evidence}>
					<li>
						Value {fmtKpi(k.own_value, k.unit)}
						{k.own_value === null ? ` — ${k.own_reason ?? 'not available'}` : ''}
					</li>
					{k.delta_to_median !== null ? (
						<li>Δ to median {fmtDelta(k.delta_to_median, k.unit)}</li>
					) : null}
					{k.rank_label ? <li>{k.rank_label}</li> : null}
				</ul>
			</Section>
			<Section title={`Included peers (${k.included.length})`}>
				{k.included.length ? (
					<div className={s.scroll}>
						<table className={s.table}>
							<thead>
								<tr>
									<th>Company</th>
									<th>Value</th>
									<th>Review status</th>
								</tr>
							</thead>
							<tbody>
								{k.included.map((x) => (
									<tr key={x.company_id}>
										<td>{issuerName(x.company_name, x.company_id)}</td>
										<td>{fmtKpi(x.value, k.unit)}</td>
										<td>{human(x.review_status)}</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
				) : (
					<p className={w.muted}>No peer value is in the pool on this basis.</p>
				)}
			</Section>
			{k.excluded.length ? (
				<Section title={`Excluded (${k.excluded.length})`}>
					<ul className={s.evidence}>
						{k.excluded.map((x) => (
							<li key={x.company_id}>
								<b>{issuerName(x.company_name, x.company_id)}</b> (
								{fmtKpi(x.value, k.unit)}): {x.exclusion_reasons.join('; ')}
							</li>
						))}
					</ul>
				</Section>
			) : null}
			{k.not_available.length ? (
				<Section title={`Not available (${k.not_available.length})`}>
					<ul className={s.evidence}>
						{k.not_available.map((x) => (
							<li key={x.company_id}>
								<b>{issuerName(x.company_name, x.company_id)}</b>:{' '}
								{x.na_reasons.join('; ')}
							</li>
						))}
					</ul>
				</Section>
			) : null}
			<Section title="Not returned by this view">
				<p className={w.small}>
					Numerator and denominator per company, the comparability controls and the metric
					definition version are computed per KPI value but the benchmark response does
					not carry them, so they are not shown here.
				</p>
			</Section>
		</Dialog>
	);
}

function EvidenceDialog({ c, d, onClose }: { c: Company | null; d: Bench; onClose: () => void }) {
	if (!c)
		return (
			<Dialog title="Annual report evidence" onClose={onClose} side>
				<p className={w.muted}>This company is not in the current benchmark.</p>
			</Dialog>
		);
	const src = c.source ?? {};
	const url = str(src.document_url);
	const rows = d.kpis.map((k) => {
		const inc = k.included.find((x) => x.company_id === c.company_id);
		const exc = k.excluded.find((x) => x.company_id === c.company_id);
		const na = k.not_available.find((x) => x.company_id === c.company_id);
		return {
			k,
			value: inc ? fmtKpi(inc.value, k.unit) : exc ? fmtKpi(exc.value, k.unit) : '—',
			state: inc
				? 'included'
				: exc
					? `excluded: ${exc.exclusion_reasons.join('; ')}`
					: na
						? `not available: ${na.na_reasons.join('; ')}`
						: '—',
		};
	});
	return (
		<Dialog
			title={`Annual report evidence · ${issuerName(c.name, c.company_id)}`}
			sub={<Status value={human(c.review_status)} />}
			onClose={onClose}
			side
		>
			{c.synthetic ? <p className={s.banner}>{SYNTHETIC}</p> : null}
			<Section title="Issuer">
				<ul className={s.evidence}>
					<li>
						{issuerName(c.issuer_name ?? c.name)}
						{c.ticker ? ` · ${c.ticker}` : ''}
					</li>
					{!c.synthetic && !c.cik ? (
						<li>
							A US-listed SEC filer shown under a letter: its name, ticker and CIK are
							withheld.
						</li>
					) : null}
					<li>
						{c.cik ? `CIK ${c.cik} · ` : ''}sector {human(c.sector)} · fiscal year end{' '}
						{c.fiscal_year_end ?? '—'}
					</li>
				</ul>
			</Section>
			<Section title="Source">
				<ul className={s.evidence}>
					<li>
						{url ? (
							<a
								className={w.link}
								href={url}
								target="_blank"
								rel="noopener noreferrer"
							>
								Official SEC companyfacts (XBRL){c.cik ? ` for CIK ${c.cik}` : ''}
							</a>
						) : c.synthetic ? (
							'No source document: a generated fixture company.'
						) : (
							'SEC EDGAR companyfacts (XBRL); the link is withheld because it names the company.'
						)}
					</li>
					{str(src.fetched_at) ? <li>Fetched {str(src.fetched_at)}</li> : null}
					{str(src.document_hash) ? (
						<li>
							Hash <span className={s.mono}>{str(src.document_hash)}</span>
							{str(src.hash_algorithm) ? ` (${str(src.hash_algorithm)})` : ''}
						</li>
					) : null}
					{str(src.generator) ? (
						<li>
							Generator {str(src.generator)}
							{str(src.fixture_version) ? ` · ${str(src.fixture_version)}` : ''}
						</li>
					) : null}
					{str(src.terms) ? <li>Terms: {str(src.terms)}</li> : null}
					<li>Export policy: link only — the original filing is not redistributed.</li>
				</ul>
			</Section>
			<Section title={`KPI values in this benchmark · FY${d.fiscal_year ?? '—'}`}>
				<div className={s.scroll}>
					<table className={s.table}>
						<thead>
							<tr>
								<th>KPI</th>
								<th>Value</th>
								<th>In the pool</th>
							</tr>
						</thead>
						<tbody>
							{rows.map((r) => (
								<tr key={r.k.metric_id}>
									<td>{r.k.name}</td>
									<td>{r.value}</td>
									<td
										className={s.dim}
										style={{ whiteSpace: 'normal', minWidth: 200 }}
									>
										{r.state}
									</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
			</Section>
			<Section title="Filings and tags">
				<p className={w.small}>
					The filing accession numbers and XBRL tags behind each KPI value are recorded
					per value but not returned by this view; per-fact evidence needs the fact ids,
					which the benchmark response does not carry.
				</p>
			</Section>
		</Dialog>
	);
}

const DECISIONS = [
	{ id: 'confirmed', label: 'Confirm the extracted facts' },
	{ id: 'excluded', label: 'Exclude the company' },
	{ id: 'needs_correction', label: 'Needs correction' },
	{ id: 'reopened', label: 'Reopen (back to not reviewed)' },
];

function ReviewDialog({
	d,
	basket,
	initial,
	canReview,
	canExtract = false,
	onClose,
	onDone,
}: {
	d: Bench;
	basket: Basket;
	initial: string | null;
	canReview: boolean;
	canExtract?: boolean;
	onClose: () => void;
	onDone: () => void;
}) {
	const real = d.companies.filter((c) => !c.synthetic);
	const names = new Map(d.companies.map((c) => [c.company_id, issuerName(c.name, c.company_id)]));
	const [company, setCompany] = useState(
		initial && real.some((c) => c.company_id === initial)
			? initial
			: (real[0]?.company_id ?? ''),
	);
	const [decision, setDecision] = useState('confirmed');
	const [reason, setReason] = useState('');
	const [member, setMember] = useState(initial ?? basket.members[0]?.company_id ?? '');
	const current = basket.members.find((m) => m.company_id === member);
	const [include, setInclude] = useState<boolean>(current ? !current.included : false);
	const [mReason, setMReason] = useState('');
	const [msg, setMsg] = useState<string | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const run = async (fn: () => Promise<string>) => {
		setBusy(true);
		setError(null);
		setMsg(null);
		try {
			setMsg(await fn());
			onDone();
		} catch (e) {
			setError(errText(e));
		} finally {
			setBusy(false);
		}
	};
	const frozen = basket.status === 'published';
	return (
		<Dialog title="Peer review" sub={`${basket.name} · ${basket.status}`} onClose={onClose}>
			{basket.synthetic ? <p className={s.banner}>{SYNTHETIC}</p> : null}
			{canReview ? (
				<Section title="Review a company's extracted facts">
					{basket.synthetic || !real.length ? (
						<p className={w.muted}>
							A synthetic fixture company is never reviewed into a benchmark.
						</p>
					) : (
						<>
							<div className={s.formGrid}>
								<label className={s.field}>
									<span>Company</span>
									<select
										className={w.select}
										value={company}
										onChange={(e) => setCompany(e.target.value)}
									>
										{real.map((c) => (
											<option key={c.company_id} value={c.company_id}>
												{issuerName(c.name, c.company_id)} (
												{human(c.review_status)})
											</option>
										))}
									</select>
								</label>
								<label className={s.field}>
									<span>Decision</span>
									<select
										className={w.select}
										value={decision}
										onChange={(e) => setDecision(e.target.value)}
									>
										{DECISIONS.map((x) => (
											<option key={x.id} value={x.id}>
												{x.label}
											</option>
										))}
									</select>
								</label>
							</div>
							<ReasonField value={reason} onChange={setReason} min={10} />
							<div className={w.row}>
								<button
									type="button"
									className={w.primary}
									disabled={busy || !company || reason.trim().length < 10}
									onClick={() =>
										run(async () => {
											const r = await post<{
												company_id: string;
												review_status: string;
											}>(
												`/fpa/peers/companies/${encodeURIComponent(company)}/review`,
												{ decision, reason },
											);
											setReason('');
											return `${names.get(r.company_id) ?? r.company_id}: review status is now ${human(r.review_status)}.`;
										})
									}
								>
									Record review
								</button>
							</div>
						</>
					)}
				</Section>
			) : null}
			<Section title="Basket membership">
				{frozen ? (
					<p className={w.note}>
						A published basket is frozen: start a peer review workspace to change it.{' '}
						<Link className={w.link} href="/projects?new=W07">
							Create peer review
						</Link>
					</p>
				) : (
					<>
						<div className={s.formGrid}>
							<label className={s.field}>
								<span>Member</span>
								<select
									className={w.select}
									value={member}
									onChange={(e) => {
										setMember(e.target.value);
										const m = basket.members.find(
											(x) => x.company_id === e.target.value,
										);
										setInclude(m ? !m.included : false);
									}}
								>
									{basket.members.map((m) => (
										<option key={m.company_id} value={m.company_id}>
											{names.get(m.company_id) ?? m.company_id} ·{' '}
											{m.included ? 'included' : 'excluded'}
										</option>
									))}
								</select>
							</label>
							<label className={s.field}>
								<span>Membership</span>
								<select
									className={w.select}
									value={include ? 'include' : 'exclude'}
									onChange={(e) => setInclude(e.target.value === 'include')}
								>
									<option value="include">Include in the basket</option>
									<option value="exclude">Exclude from the basket</option>
								</select>
							</label>
						</div>
						{current?.note ? (
							<p className={w.small}>Last note: {current.note}</p>
						) : null}
						<ReasonField value={mReason} onChange={setMReason} min={10} />
						<div className={w.row}>
							<button
								type="button"
								className={w.primary}
								disabled={busy || !member || mReason.trim().length < 10}
								onClick={() =>
									run(async () => {
										await post(
											`/fpa/peers/baskets/${encodeURIComponent(basket.id)}/members/${encodeURIComponent(member)}`,
											{ included: include, reason: mReason },
										);
										setMReason('');
										return `${names.get(member) ?? member} is now ${include ? 'included in' : 'excluded from'} the basket.`;
									})
								}
							>
								Save membership
							</button>
						</div>
					</>
				)}
			</Section>
			{!basket.synthetic && (canReview || canExtract) ? (
				<PeerAnalystNotes
					basketId={basket.id}
					names={names}
					onUse={(c, text) => {
						if (c && real.some((x) => x.company_id === c)) setCompany(c);
						setReason(text);
					}}
				/>
			) : null}
			{msg ? (
				<p className={w.note} role="status">
					{msg}
				</p>
			) : null}
			{error ? (
				<p className={w.error} role="alert">
					{error}
				</p>
			) : null}
			<p className={w.small}>
				Every decision is recorded with your reason. A published benchmark uses reviewed
				facts only.
			</p>
		</Dialog>
	);
}

type PeerNoteRow = {
	kind: 'comparability' | 'exclusion' | 'too_few_peers' | 'data_gap';
	company_id: string | null;
	metric_id: string | null;
	note: string;
	refs: string[];
	evidence: string[];
	grounded: boolean;
	ungrounded: string[];
};
type PeerProposal = {
	id: number;
	table: string;
	agent_name: string;
	status: 'proposed' | 'failed';
	summary: string;
	notes: PeerNoteRow[];
	model_error: string | null;
	at: string;
};

const KIND: Record<PeerNoteRow['kind'], string> = {
	comparability: 'Comparability',
	exclusion: 'Proposed exclusion',
	too_few_peers: 'Too few peers',
	data_gap: 'Data gap',
};

/** The peer analyst agent's notes for the reviewer: a proposal only. "Use" copies a note into the review form; the
 *  person still chooses the decision and records it with their own reason. */
function PeerAnalystNotes({
	basketId,
	names,
	onUse,
}: {
	basketId: string;
	names: Map<string, string>;
	onUse: (company: string | null, text: string) => void;
}) {
	const [p, setP] = useState<PeerProposal | null | undefined>(undefined);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const path = `/fpa/peers/baskets/${encodeURIComponent(basketId)}/notes`;
	useEffect(() => {
		let live = true;
		fpa<{ proposal: PeerProposal | null }>(path)
			.then((r) => live && setP(r.proposal))
			.catch(() => live && setP(null));
		return () => {
			live = false;
		};
	}, [path]);
	const ask = async () => {
		setBusy(true);
		setError(null);
		try {
			setP((await post<{ proposal: PeerProposal }>(path, {})).proposal);
		} catch (e) {
			setError(errText(e));
		} finally {
			setBusy(false);
		}
	};
	return (
		<Section title="Peer analyst's notes (a proposal)">
			<p className={w.small}>
				The peer analyst agent reads the extracted facts and proposes comparability notes
				and exclusions. It decides nothing: you record every review with your own reason.
			</p>
			{p === undefined ? <p className={w.muted}>Reading the latest notes…</p> : null}
			{p ? (
				<div data-table={p.table} data-id={p.id}>
					<p className={w.small}>
						{p.agent_name} · {new Date(p.at).toLocaleString('en-GB')}
						{p.status === 'failed' ? ` · failed: ${p.model_error ?? 'no answer'}` : ''}
					</p>
					{p.summary ? <p>{p.summary}</p> : null}
					<ul className={w.list}>
						{p.notes.map((n, i) => (
							<li key={i}>
								<b>{KIND[n.kind]}</b>
								{n.company_id
									? ` · ${names.get(n.company_id) ?? n.company_id}`
									: ''}
								{n.metric_id ? ` · ${n.metric_id}` : ''}
								<br />
								<span>{n.note}</span>
								<br />
								<span className={w.small} title={n.evidence.join('\n')}>
									{n.grounded
										? `Cites ${n.refs.join(', ')}`
										: `Not checked against the facts${n.ungrounded.length ? `: ${n.ungrounded.join(', ')}` : ''}`}
								</span>{' '}
								{n.grounded ? (
									<button
										type="button"
										className={w.link}
										onClick={() =>
											onUse(n.company_id, `Peer analyst note: ${n.note}`)
										}
									>
										Use in review
									</button>
								) : null}
							</li>
						))}
					</ul>
				</div>
			) : null}
			{p === null ? <p className={w.muted}>No notes yet.</p> : null}
			<div className={w.row}>
				<button type="button" className={w.ghost} disabled={busy} onClick={ask}>
					{busy
						? 'The peer analyst is reading the facts…'
						: p
							? 'Ask again'
							: 'Ask the peer analyst'}
				</button>
			</div>
			{error ? (
				<p className={w.error} role="alert">
					{error}
				</p>
			) : null}
		</Section>
	);
}
