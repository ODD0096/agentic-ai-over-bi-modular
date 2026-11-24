'use client';

/* Dashboard 03 — Actuals & Variance (spec v2.0 D4, E3, L6, W04): closed actuals against the approved budget and last
   year, the EBITDA bridge as calculated contributions by line, and the material variance cases with their owner.
   Every figure is the API's (GET /fpa/variance?period=). Amounts are effects on profit, so a positive variance is
   favourable for every line. A finding is built only from the case's own numbers; an explanation is a person's
   statement (fpa:variance:explain), kept apart from the calculated contributions. Closed actuals never change here. */

import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { useMemo, useState } from 'react';
import { LineChart, Waterfall } from '@/components/packs/charts';
import w from '@/components/work/work.module.css';
import { DashboardFrame } from './DashboardFrame';
import { PageShell, useEmbedded } from './embed';
import { FpaError, post } from './api';
import s from './fpa.module.css';
import {
	chartMoney,
	lineLabel,
	money as fmtMoney,
	month,
	monthYear,
	num,
	pct,
	type Money,
} from './format';

// a line as a person reads it: acronyms stay capitals ("COGS"), the rest from the shared labels
const LINE_SHORT: Record<string, string> = { cogs: 'COGS', other_opex: 'Other opex' };
const lineName = (c: { line: string; line_label?: string }) =>
	c.line_label ?? LINE_SHORT[c.line] ?? lineLabel(c.line);
const stateName = (c: { state: string; state_label?: string }) =>
	c.state_label ?? c.state.charAt(0).toUpperCase() + c.state.slice(1).replace(/_/g, ' ');
const monthName = (c: { period: string; period_label?: string }) =>
	c.period_label ?? monthYear(c.period);
/** The owner as a name; never the e-mail address on the face of a screen. */
const ownerName = (c: { owner_name?: string | null; owner_email: string | null }) =>
	c.owner_name ?? (c.owner_email ? 'the unit owner' : null);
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
	WorkspaceLink,
} from './ui';

type Series = { periods: string[]; actual: number[]; budget: number[]; last_year: number[] };

type Case = {
	id: string;
	period: string;
	entity_id: string;
	bu_id: string | null;
	bu_name: string;
	account_id: string | null;
	line: string;
	actual: number | null;
	budget: number | null;
	variance: number | null;
	material: boolean;
	state: string;
	owner_email: string | null;
	/** labels only (the API resolves them): the entity's and the owner's names, the line, month and state as read */
	entity_name?: string | null;
	owner_name?: string | null;
	line_label?: string;
	period_label?: string;
	state_label?: string;
	explanation: string | null;
	created_at: string;
	updated_at: string;
	version: number;
};

type ByBu = {
	bu_id: string;
	bu_name: string;
	actual: Record<string, number>;
	budget: Record<string, number>;
	ebitda_actual: number;
	ebitda_budget: number;
};

type VarianceView = {
	period: string;
	fiscal_year: number;
	cutoff: string | null;
	plan: { id: string; name: string; status: string } | null;
	needs: string | null;
	tiles: Tile[];
	series: { revenue: Series; ebitda: Series };
	bridge: { label: string; amount: number; kind: 'start' | 'delta' | 'end' }[];
	bridge_note: string;
	by_bu: ByBu[];
	cases: Case[];
	materiality: { pct: number; abs: number };
};

// each figure carries its own scale (€112.0M), so a title names the currency only
const unitOf = (m: Money) => m.currency;
const allZero = (xs: number[]) => xs.every((x) => x === 0);

/** The closed months the screen may ask for: the actuals cutoff and the eleven months before it. */
function closedMonths(cutoff: string): string[] {
	const y = Number(cutoff.slice(0, 4));
	const m = Number(cutoff.slice(5, 7));
	return Array.from({ length: 12 }, (_, i) => {
		const k = y * 12 + (m - 1) - i;
		return `${Math.floor(k / 12)}-${String((k % 12) + 1).padStart(2, '0')}`;
	});
}

export function ActualsVarianceDashboard() {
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
			current="actuals_variance"
			question="Which material variances are open, and what explains them?"
		>
			{ctx.data.cutoff ? (
				<VarianceBody
					ctx={ctx.data}
					cutoff={ctx.data.cutoff}
					money={{ currency: ctx.data.currency, scale: ctx.data.scale }}
				/>
			) : (
				<div className={w.empty} role="status">
					<b>Needs closed actuals</b>
					<p className={w.muted}>
						{ctx.data.needs ?? 'No month is closed yet: variances need closed actuals.'}
					</p>
				</div>
			)}
		</DashboardFrame>
	);
}

function VarianceBody({ ctx, cutoff, money }: { ctx: Context; cutoff: string; money: Money }) {
	const embedded = useEmbedded();
	const sp = useSearchParams();
	const router = useRouter();
	const path = usePathname();
	const months = useMemo(() => closedMonths(cutoff), [cutoff]);
	const period = months.includes(sp.get('period') ?? '') ? (sp.get('period') as string) : cutoff;
	const v = useFpa<VarianceView>(`/fpa/variance?period=${period}`);
	const [measure, setMeasure] = useState<'revenue' | 'ebitda'>('revenue');
	const [tile, setTile] = useState<Tile | null>(null);
	const [open, setOpen] = useState<string | null>(null);
	const setPeriod = (p: string) => {
		const q = new URLSearchParams(sp.toString());
		q.set('period', p);
		router.replace(`${path}?${q.toString()}`);
	};
	const periodPicker = (
		<label className={s.chip}>
			Period{' '}
			<select
				className={s.chip}
				value={period}
				onChange={(e) => setPeriod(e.target.value)}
				aria-label="Closed month"
			>
				{months.map((p) => (
					<option key={p} value={p}>
						{month(p)}
					</option>
				))}
			</select>
		</label>
	);
	if (v.error)
		return (
			<div className={s.frame}>
				<div className={s.context}>{periodPicker}</div>
				<Problem error={v.error} />
			</div>
		);
	if (!v.data || v.data.period !== period)
		return <Loading what="Loading actuals and variances…" />;
	const d = v.data;
	chartMoney(money);
	const ser = d.series[measure];
	const hasBudget = !!d.plan;
	const hasLy = !allZero(ser.last_year);
	const rows = ser.periods.flatMap((p, i) => [
		{ x: `${p}-01`, series: 'Actual', value: ser.actual[i] },
		...(hasBudget ? [{ x: `${p}-01`, series: 'Budget', value: ser.budget[i] }] : []),
		...(hasLy
			? [{ x: `${p}-01`, series: 'Last year (same month)', value: ser.last_year[i] }]
			: []),
	]);
	const kase = d.cases.find((c) => c.id === open) ?? null;
	const canExplain = ctx.scope.permissions.includes('fpa:variance:explain');
	return (
		<div className={s.frame}>
			<div className={s.headRow}>
				<div className={s.context}>
					{periodPicker}
					{d.plan ? (
						<span className={s.chip}>
							Approved budget: {d.plan.name} · {d.plan.status}
						</span>
					) : null}
					<span className={s.chip}>
						Material when a variance is at least {fmtMoney(d.materiality.abs, money)}{' '}
						and {num(d.materiality.pct, 1)}% of budget
					</span>
				</div>
				<div className={w.row}>
					<WorkspaceLink template="W04" name="monthly reporting" />
				</div>
			</div>
			{d.needs ? (
				<div className={w.empty} role="status">
					<b>Needs an approved budget</b>
					<p className={w.muted}>{d.needs}</p>
				</div>
			) : null}
			{embedded ? null : <KpiStrip tiles={d.tiles} money={money} onOpen={setTile} />}
			<div className={embedded ? undefined : s.split}>
				{/* the monthly lines and the bridge are tiles above when embedded under the dashboard */}
				<div className={s.frame} hidden={embedded}>
					<Card
						title={`${measure === 'revenue' ? 'Revenue' : 'EBITDA'} by month · FY${d.fiscal_year} · ${unitOf(money)}`}
						actions={
							<div className={s.pillRow} role="radiogroup" aria-label="Measure">
								{(['revenue', 'ebitda'] as const).map((m) => (
									<button
										key={m}
										type="button"
										role="radio"
										aria-checked={measure === m}
										className={`${s.pill} ${measure === m ? s.pillOn : ''}`}
										onClick={() => setMeasure(m)}
									>
										{m === 'revenue' ? 'Revenue' : 'EBITDA'}
									</button>
								))}
							</div>
						}
					>
						<LineChart
							rows={rows}
							f="money"
							order={['Actual', 'Budget', 'Last year (same month)']}
							dashed={['Budget', 'Last year']}
						/>
						<p className={w.small}>
							Closed months {month(ser.periods[0])} to {month(d.period)}.{' '}
							{hasBudget
								? ''
								: 'No approved budget for this year, so no budget line is drawn. '}
							{hasLy
								? ''
								: `No actuals booked for FY${d.fiscal_year - 1} in your scope, so no last-year line is drawn. `}
							No forecast line: this view compares closed actuals with the approved
							budget and last year.
						</p>
					</Card>
					<Card title={`EBITDA bridge · year to date · ${unitOf(money)}`}>
						{hasBudget ? (
							<Waterfall
								rows={d.bridge.map((b) => ({
									step: b.label,
									value: b.amount,
									kind: b.kind,
								}))}
								f="money"
							/>
						) : (
							<p className={w.muted}>
								The bridge needs an approved budget for FY{d.fiscal_year}.
							</p>
						)}
						<p className={w.small}>{d.bridge_note}</p>
					</Card>
				</div>
				<div className={s.frame}>
					<Card title={`Material variances, ${monthYear(d.period)}`}>
						<ul className={w.list}>
							{d.cases.map((c) => {
								const fav = (c.variance ?? 0) >= 0;
								return (
									<li key={c.id} className={w.listRow}>
										<span className={w.listMain}>
											<span>
												<b>{c.bu_name}</b> · {lineName(c)}
											</span>
											<span className={w.small}>
												Actual {fmtMoney(c.actual, money)} · budget{' '}
												{fmtMoney(c.budget, money)} · owner{' '}
												{ownerName(c) ?? 'not set'}
											</span>
											<span className={fav ? s.good : s.bad}>
												{fmtMoney(c.variance, money, { sign: true })}{' '}
												{c.variance === null
													? ''
													: fav
														? 'favourable'
														: 'unfavourable'}
											</span>
										</span>
										<span className={w.row}>
											<Status value={stateName(c)} />
											<button
												type="button"
												className={w.ghost}
												onClick={() => setOpen(c.id)}
											>
												Analyse
											</button>
										</span>
									</li>
								);
							})}
							{!d.cases.length ? (
								<li className={w.muted}>
									{hasBudget
										? 'No material variances in this month.'
										: 'No variance cases without an approved budget.'}
								</li>
							) : null}
						</ul>
						<p className={w.small}>
							Variance = actual − budget, as effect on profit: positive is favourable
							for every line (costs are negative).
						</p>
					</Card>
					<Card title={`EBITDA by unit · year to date · ${unitOf(money)}`}>
						<div className={s.scroll}>
							<table className={s.table}>
								<thead>
									<tr>
										<th>Unit</th>
										<th>Actual</th>
										<th>Budget</th>
										<th>Variance</th>
									</tr>
								</thead>
								<tbody>
									{d.by_bu.map((b) => {
										const diff = b.ebitda_actual - b.ebitda_budget;
										return (
											<tr key={b.bu_id}>
												<td>{b.bu_name}</td>
												<td>{fmtMoney(b.ebitda_actual, money)}</td>
												<td className={s.dim}>
													{hasBudget
														? fmtMoney(b.ebitda_budget, money)
														: '—'}
												</td>
												<td
													className={
														!hasBudget
															? s.dim
															: diff >= 0
																? s.good
																: s.bad
													}
												>
													{hasBudget
														? `${fmtMoney(diff, money, { sign: true })} ${diff >= 0 ? 'fav.' : 'unfav.'}`
														: '—'}
												</td>
											</tr>
										);
									})}
									{!d.by_bu.length ? (
										<tr>
											<td colSpan={4} className={s.dim}>
												No actuals in your scope for this year.
											</td>
										</tr>
									) : null}
								</tbody>
							</table>
						</div>
						<p className={w.small}>
							Derived: variance = actual − budget (EBITDA = revenue + COGS + personnel
							+ other opex, effects on profit).
						</p>
					</Card>
				</div>
			</div>
			{tile ? (
				<Dialog
					title={tile.label}
					sub="How this figure is derived"
					onClose={() => setTile(null)}
					side
				>
					<Section title="Definition">
						<p className={w.muted}>{tile.basis}</p>
					</Section>
					<Section title="Version">
						<p className={w.muted}>
							{d.plan ? `${d.plan.name} (${d.plan.status})` : 'No approved budget'};
							closed actuals through {month(d.period)}.
						</p>
					</Section>
				</Dialog>
			) : null}
			{kase ? (
				<Analysis
					c={kase}
					d={d}
					money={money}
					canExplain={canExplain}
					onClose={() => setOpen(null)}
					onRefresh={() => v.reload()}
				/>
			) : null}
		</div>
	);
}

/** The uniform analysis popup (spec E3) for one variance case. */
function Analysis({
	c,
	d,
	money,
	canExplain,
	onClose,
	onRefresh,
}: {
	c: Case;
	d: VarianceView;
	money: Money;
	canExplain: boolean;
	onClose: () => void;
	onRefresh: () => void;
}) {
	const [evidence, setEvidence] = useState(false);
	const [text, setText] = useState('');
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const [saved, setSaved] = useState(false);
	const budget = c.budget ?? 0;
	const variance = c.variance;
	const fav = (variance ?? 0) >= 0;
	const absVar = Math.abs(variance ?? 0);
	const absBud = Math.abs(budget);
	const pctOfBudget =
		c.budget !== null && budget !== 0 && variance !== null ? (variance / absBud) * 100 : null;
	const floor = (absBud * d.materiality.pct) / 100;
	const absOk = absVar >= d.materiality.abs;
	const pctOk = absVar >= floor;
	const pctAbs = pctOfBudget === null ? null : Math.abs(pctOfBudget);
	const unit = d.by_bu.find((b) => b.bu_id === c.bu_id);
	const ytdA = unit?.actual[c.line] ?? null;
	const ytdB = unit?.budget[c.line] ?? null;
	const save = async () => {
		setBusy(true);
		setError(null);
		try {
			await post(`/fpa/variance/${encodeURIComponent(c.id)}/explain`, {
				text,
				expected_version: c.version,
			});
			setSaved(true);
			setText('');
			onRefresh();
		} catch (e) {
			setError(e instanceof FpaError ? e.message : String(e));
			if (e instanceof FpaError && e.code === 'STALE_VERSION') onRefresh();
		} finally {
			setBusy(false);
		}
	};
	const ask = `What could explain the ${lineName(c)} variance of ${c.bu_name} in ${monthName(c)} (actual against the approved budget)? Separate calculated facts from hypotheses.`;
	return (
		<Dialog
			title={`Variance · ${c.bu_name} · ${lineName(c)}`}
			sub={
				<>
					{monthName(c)} · {c.entity_name ?? 'entity not named'} · actual vs{' '}
					{d.plan ? d.plan.name : 'approved budget'} <Status value={stateName(c)} />
				</>
			}
			onClose={onClose}
			side
		>
			<div className={s.compare}>
				<div className={s.cmp}>
					<div className={s.kpiLabel}>Actual</div>
					<div className={s.cmpBig}>{fmtMoney(c.actual, money)}</div>
				</div>
				<div className={s.cmp}>
					<div className={s.kpiLabel}>Budget</div>
					<div className={s.cmpBig}>{fmtMoney(c.budget, money)}</div>
				</div>
				<div className={s.cmp}>
					<div className={s.kpiLabel}>Variance</div>
					<div className={`${s.cmpBig} ${fav ? s.good : s.bad}`}>
						{fmtMoney(variance, money, { sign: true })}
					</div>
					<div className={s.cmpRow}>
						<span>{fav ? 'Favourable' : 'Unfavourable'}</span>
						<span>{pct(pctOfBudget)}</span>
					</div>
				</div>
			</div>
			<Section title={`This unit and line, ${unitOf(money)}`}>
				<div className={s.scroll}>
					<table className={s.table}>
						<thead>
							<tr>
								<th>Basis</th>
								<th>Actual</th>
								<th>Budget</th>
								<th>Variance</th>
							</tr>
						</thead>
						<tbody>
							<tr>
								<td>{monthName(c)}</td>
								<td>{fmtMoney(c.actual, money)}</td>
								<td>{fmtMoney(c.budget, money)}</td>
								<td className={fav ? s.good : s.bad}>
									{fmtMoney(variance, money, { sign: true })}
								</td>
							</tr>
							<tr>
								<td>Year to date</td>
								<td>{fmtMoney(ytdA, money)}</td>
								<td>{d.plan ? fmtMoney(ytdB, money) : '—'}</td>
								<td
									className={
										ytdA !== null && ytdB !== null && ytdA - ytdB >= 0
											? s.good
											: s.bad
									}
								>
									{ytdA !== null && ytdB !== null && d.plan
										? fmtMoney(ytdA - ytdB, money, { sign: true })
										: '—'}
								</td>
							</tr>
						</tbody>
					</table>
				</div>
			</Section>
			<Section title="Finding">
				<p>
					{c.bu_name} {lineName(c)} in {monthName(c)} was {fmtMoney(c.actual, money)}{' '}
					against a budget of {fmtMoney(c.budget, money)}:{' '}
					{fmtMoney(variance === null ? null : absVar, money)}{' '}
					{variance === null ? '' : fav ? 'favourable' : 'unfavourable'}
					{pctOfBudget !== null ? ` (${pct(Math.abs(pctOfBudget))} of budget)` : ''}.
				</p>
				<p className={w.small}>Calculated from this case; it is not a cause.</p>
			</Section>
			<Section title="Why is this flagged?">
				<ul className={s.evidence}>
					<li>
						{fmtMoney(absVar, money)} is {absOk ? 'above' : 'below'} the{' '}
						{fmtMoney(d.materiality.abs, money)} threshold.
					</li>
					<li>
						{fmtMoney(absVar, money)} is{' '}
						{pctAbs !== null ? `${pct(pctAbs)} of the budget, ` : ''}
						{pctOk ? 'above' : 'below'} the {num(d.materiality.pct, 1)}% threshold (
						{fmtMoney(floor, money)} on a budget of {fmtMoney(absBud, money)}).
					</li>
					<li>
						{absOk && pctOk
							? 'Above both thresholds, so it is material.'
							: 'A variance is material only when it is above both thresholds.'}{' '}
						The thresholds are set in Admin, materiality.
					</li>
				</ul>
			</Section>
			<Section title="Recommended actions">
				<ul className={s.evidence}>
					<li>
						Explain the variance —{' '}
						{ownerName(c) ?? 'the unit owner (not set in the master data)'} or FP&amp;A,
						with evidence.
					</li>
					<li>Review the explanation — the controller.</li>
					<li>
						Report it in the month&apos;s pack — FP&amp;A, in a monthly reporting (W04)
						workspace.
					</li>
				</ul>
			</Section>
			<Section title="Explanation, a person's statement">
				{c.explanation ? (
					<p className={w.note}>{c.explanation}</p>
				) : (
					<p className={w.muted}>Not explained yet.</p>
				)}
				{saved ? (
					<p className={w.note} role="status">
						Explanation saved; the case is now explained.
					</p>
				) : null}
				{canExplain ? (
					<>
						<ReasonField
							value={text}
							onChange={setText}
							min={20}
							label={c.explanation ? 'Replace the explanation' : 'Explanation'}
						/>
						{error ? (
							<p className={w.error} role="alert">
								{error}
							</p>
						) : null}
						<div className={w.row}>
							<button
								type="button"
								className={w.primary}
								disabled={busy || text.trim().length < 20}
								onClick={save}
							>
								{busy ? 'Saving…' : 'Save explanation'}
							</button>
						</div>
					</>
				) : (
					<p className={w.small}>
						Your role doesn&apos;t allow explaining variances. Ask your administrator
						for an FP&amp;A role that does.
					</p>
				)}
			</Section>
			<div className={w.row}>
				<button
					type="button"
					className={w.ghost}
					aria-expanded={evidence}
					onClick={() => setEvidence((x) => !x)}
				>
					{evidence ? 'Hide evidence' : 'View evidence'}
				</button>
				<button type="button" className={w.ghost} onClick={onRefresh}>
					Refresh analysis
				</button>
				<a className={w.link} href={`/chat?ask=${encodeURIComponent(ask)}`}>
					Ask the agent
				</a>
				<a
					className={w.link}
					href={`/projects?new=W04&period=${encodeURIComponent(c.period)}`}
				>
					Open workspace
				</a>
			</div>
			{evidence ? (
				<Section title="Evidence">
					<ul className={s.evidence}>
						<li>
							Case <span className={s.mono}>{c.id}</span> · version {c.version}
						</li>
						<li>
							Period {monthName(c)} · entity {c.entity_name ?? c.entity_id} · business
							unit {c.bu_name} · line {lineName(c)}
							{c.account_id ? ` · account ${c.account_id}` : ''}
						</li>
						<li>
							Source: general ledger actuals via the organisation&apos;s binding;
							approved budget version {d.plan ? `${d.plan.name} (${d.plan.id})` : '—'}
							.
						</li>
						<li>
							Calculation: variance = actual − budget (effect on profit); materiality
							as above.
						</li>
						<li>
							Opened {String(c.created_at).slice(0, 16).replace('T', ' ')} · last
							changed {String(c.updated_at).slice(0, 16).replace('T', ' ')}
						</li>
					</ul>
				</Section>
			) : null}
		</Dialog>
	);
}
