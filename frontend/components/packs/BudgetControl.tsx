'use client';

/* Budget Control's own tiles (owner's photos, 19 Nov 2026): the burn-down with its run-out list, why it runs out and
   the options; project cost against physical progress; the contingency pool. Every figure is a row of the tile's
   query, or arithmetic on its rows that the tile states on its face. */

import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { fmt, type Row } from './charts';
import { LineChart } from '@/features/budgeting-fpa/components/cockpit/kit';
import styles from './budget.module.css';

/* On the dashboard's fit grid (the card carries data-fit) a tile shows its compact face and the screen never scrolls;
   what carries `WIDE` (why it runs out, the options, secondary columns and keys) is shown in its ✦ Analyse pop-up. */
const WIDE = 'ff-wide';

const YELLOW = '#e2c524';
const AMBER = '#c99a3c';
const GREEN = '#3fbf6a';
const RED = '#ef5a3c';
const GREY = '#9a9ca2';

const n = (v: unknown): number => {
	const x = typeof v === 'number' ? v : Number(v);
	return Number.isFinite(x) ? x : 0;
};
const s = (v: unknown): string => (v === null || v === undefined ? '' : String(v));
const pct = (v: number) => `${fmt(v * 100, 'number')}%`;

type Month = { x: string; y: number };

/** The first of the month `k` months after an ISO month (YYYY-MM-01). */
const addMonths = (iso: string, k: number): string => {
	const total = Number(iso.slice(0, 4)) * 12 + Number(iso.slice(5, 7)) - 1 + k;
	return `${Math.floor(total / 12)}-${String((total % 12) + 1).padStart(2, '0')}-01`;
};
/** A code runs out when its run-out is a month (not "Not this year" or "Not before project end"). */
const runsOut = (r: Row): boolean => !s(r.runs_out).startsWith('Not');
/** "Jun-27" for an ISO month. */
const monthLabel = (iso: string): string =>
	iso
		? new Date(`${iso.slice(0, 10)}T00:00:00Z`)
				.toLocaleString('en', { month: 'short', year: '2-digit', timeZone: 'UTC' })
				.replace(' ', '-')
		: '';
type Req = { id: string; type: string; usd: number; from: string };

// ------------------------------------------------------------------------------------------------ burn-down

/** The height of a box, kept current as it resizes (the chart fills what the card leaves it). */
function useBoxHeight(): [React.RefObject<HTMLDivElement | null>, number] {
	const ref = useRef<HTMLDivElement>(null);
	const [h, setH] = useState(0);
	useEffect(() => {
		const el = ref.current;
		if (!el) return;
		const ro = new ResizeObserver(([e]) => setH(Math.round(e.contentRect.height)));
		ro.observe(el);
		return () => ro.disconnect();
	}, []);
	return [ref, h];
}

function BurnLines({ r }: { r: Row }) {
	const [box, boxH] = useBoxHeight();
	const hist = ((r.months as unknown as Month[] | undefined) ?? []).map((p) => ({
		x: s(p.x).slice(0, 10),
		y: n(p.y),
	}));
	if (!hist.length) return <p className={styles.empty}>No months for this budget code.</p>;
	const budget = n(r.budget);
	const pace = n(r.pace);
	const left = n(r.months_left);
	const last = hist[hist.length - 1];
	// the code's own window: a project's first to last month, an opex code's January to December
	const start = s(r.start).slice(0, 10) || hist[0].x;
	const total = n(r.months_total) || 12;
	const ahead = Array.from({ length: left }, (_, i) => addMonths(last.x, i + 1));
	const over = n(r.gap) < 0;
	const series = [
		{ name: 'Remaining budget', points: hist, color: YELLOW, area: true },
		{
			name: 'At current pace',
			points: [last, ...ahead.map((x, i) => ({ x, y: last.y - pace * (i + 1) }))],
			color: over ? RED : GREEN,
			dashed: true,
			width: 2.4,
		},
		{
			name: 'Even pace',
			points: Array.from({ length: total }, (_, i) => ({
				x: addMonths(start, i),
				y: budget * (1 - (i + 1) / total),
			})),
			color: GREY,
			dashed: true,
			width: 1.2,
		},
		{
			// the open commitments are one figure today, not a path through time: a bar at today from the remaining
			// budget down to what is left once the PRs and POs are paid (budget − actual − commitments)
			name: 'Open commitments',
			points: [
				{ x: last.x, y: last.y },
				{ x: last.x, y: n(r.available) },
			],
			color: AMBER,
			dashed: false,
			width: 6,
		},
	];
	return (
		<div className={styles.lines}>
			{/* the chart takes the height its box has (fixed in the pop-up, what the card leaves on the fit grid) */}
			<div ref={box} className={styles.chartBox}>
				<LineChart
					height={Math.max(60, (boxH || 300) - 26)}
					f="number"
					unit="USD m"
					today={last.x}
					series={series}
					hline={{ y: 0, color: RED, label: 'Budget used up' }}
				/>
			</div>
		</div>
	);
}

/** One code in the run-out list: actual, commitments (hatched) and available on one bar, today as a tick. */
function RiskItem({ r, active, onPick }: { r: Row; active: boolean; onPick: () => void }) {
	const budget = n(r.budget) || 1;
	const spent = Math.min(1, n(r.spent) / budget);
	const com = Math.min(1 - spent, n(r.committed) / budget);
	const out = runsOut(r);
	const done =
		r.complete_pct === null || r.complete_pct === undefined
			? ''
			: ` · ${pct(n(r.complete_pct))} complete`;
	return (
		<button
			type="button"
			className={`${styles.risk} ${active ? styles.riskOn : ''}`}
			onClick={onPick}
			aria-pressed={active}
		>
			<span className={styles.riskHead}>
				<b>{s(r.name)}</b>
				<span className={out ? styles.pillBad : styles.pillGood}>
					{out ? `Out ${s(r.runs_out).slice(0, 3)}` : 'OK'}
				</span>
				<b className={n(r.gap) < 0 ? styles.bad : styles.good}>
					{n(r.gap) < 0 ? '−' : '+'}
					{fmt(Math.abs(n(r.gap)), 'number1')}
				</b>
			</span>
			<span className={styles.small}>{s(r.code)}</span>
			<span className={styles.riskBar} aria-hidden="true">
				<i style={{ width: `${spent * 100}%`, background: YELLOW }} />
				<i className={styles.hatch} style={{ width: `${com * 100}%` }} />
				<em style={{ left: `${n(r.elapsed) * 100}%` }} />
			</span>
			<span className={`${styles.small} ${WIDE}`}>
				Available now {fmt(Math.max(0, n(r.available)), 'number1')}
				{n(r.available) < 0
					? ` · budget adjustment needed ${fmt(-n(r.available), 'number1')}`
					: done}
			</span>
		</button>
	);
}

export function BurnDown({ rows }: { rows: Row[] }) {
	const [code, setCode] = useState(s(rows[0]?.code));
	// the run-out list: the codes over budget at the end of their window, those within it, or all
	const [view, setView] = useState<'over' | 'within' | 'all'>('over');
	const r = rows.find((x) => s(x.code) === code) ?? rows[0];
	if (!r) return <p className={styles.empty}>No budget codes in scope.</p>;
	const budget = n(r.budget);
	const spent = n(r.spent);
	const committed = n(r.committed);
	const avail = n(r.available);
	const pace = n(r.pace);
	const plan = n(r.plan_pace);
	const left = n(r.months_left);
	const gap = n(r.gap);
	// a project counts in its own months, an opex code in the year's (the row's months_total)
	const total = n(r.months_total) || 12;
	const elapsed = total - left;
	const project = r.is_project === true;
	const endLabel = project ? 'project end' : 'year end';
	const endMonth = monthLabel(s(r.end));
	// a project in execution is projected by earned value (estimate at completion = actual ÷ % complete), an opex code
	// by its last-three-month run-rate (screen audit, 20 Nov 2026: a project on track by earned value was shown as
	// running out at its run-rate)
	const ev = s(r.basis) === 'earned value';
	const rest = pace * left;
	const out = runsOut(r);
	const risk = rows.filter(runsOut);
	const overs = rows.filter((x) => n(x.gap) < 0);
	const withins = rows.filter((x) => n(x.gap) >= 0);
	const listed = view === 'over' ? overs : view === 'within' ? withins : rows;
	const reqs = (r.requests as unknown as Req[] | undefined) ?? [];
	const surplus = rows
		.filter((x) => s(x.code) !== s(r.code) && n(x.gap) > 0)
		.sort((a, b) => n(b.gap) - n(a.gap))[0];
	const ask = `Start a budget change for ${s(r.name)} (${s(r.code)}): forecast ${endLabel} gap ${gap < 0 ? 'over' : 'within'} ${fmt(Math.abs(gap), 'number1')} USD m.`;
	return (
		<div className={styles.burn}>
			<div className={styles.burnMain}>
				{/* on the fit grid: the code and its three deciding figures on one line, so the chart keeps the height */}
				<div className={styles.fitLine}>
					<select
						value={s(r.code)}
						onChange={(e) => setCode(e.target.value)}
						className={styles.select}
						aria-label="Budget code"
					>
						{rows.map((x) => (
							<option key={s(x.code)} value={s(x.code)}>
								{s(x.name)}
							</option>
						))}
					</select>
					<span>
						<span className={styles.label}>Runs out</span>
						<b className={out ? styles.bad : styles.good}>{s(r.runs_out)}</b>
					</span>
					<span>
						<span className={styles.label}>{endLabel} gap</span>
						<b className={gap < 0 ? styles.bad : styles.good}>
							{gap < 0 ? 'Over' : 'Within'} {fmt(Math.abs(gap), 'number1')}
						</b>
					</span>
					<span>
						<span className={styles.label}>Pace / month</span>
						<b className={pace > plan ? styles.bad : styles.good}>
							{fmt(pace, 'number1')}
						</b>{' '}
						<span className={styles.small}>plan {fmt(plan, 'number1')}</span>
					</span>
				</div>
				<div className={`${styles.figs} ${styles.full}`}>
					<label className={styles.fig}>
						<span className={styles.label}>Budget code</span>
						<select
							value={s(r.code)}
							onChange={(e) => setCode(e.target.value)}
							className={styles.select}
						>
							{rows.map((x) => (
								<option key={s(x.code)} value={s(x.code)}>
									{s(x.name)}
								</option>
							))}
						</select>
					</label>
					<div className={styles.fig}>
						<span className={styles.label}>Budget</span>
						<b className={styles.val}>{fmt(budget, 'number1')}</b>
					</div>
					<div className={styles.fig}>
						<span className={styles.label}>Spent</span>
						<b className={styles.val}>{fmt(spent, 'number1')}</b>
						<span className={styles.small}>
							{pct(spent / (budget || 1))} · {pct(elapsed / total)} of{' '}
							{project
								? `project time (${monthLabel(s(r.start))} – ${endMonth})`
								: 'year'}
						</span>
					</div>
					<div className={styles.fig}>
						<span className={styles.label} title="Budget − actual − open commitments">
							Available now ⓘ
						</span>
						<b className={`${styles.val} ${avail < 0 ? styles.bad : ''}`}>
							{fmt(avail, 'number1')}
						</b>
						<span className={styles.small}>budget − actual − commitments</span>
					</div>
					<div className={styles.fig}>
						<span
							className={styles.label}
							title={
								ev
									? 'The monthly spend that reaches the estimate at completion (actual ÷ % complete) by the project end'
									: 'Average actual spend of the last three months'
							}
						>
							Spend pace / month ⓘ
						</span>
						<b className={`${styles.val} ${pace > plan ? styles.bad : styles.good}`}>
							{fmt(pace, 'number1')}
						</b>
						<span className={styles.small}>
							plan {fmt(plan, 'number1')} (budget ÷ {total} months)
						</span>
					</div>
					<div className={styles.fig}>
						<span className={styles.label}>Forecast {endLabel} gap</span>
						<b className={`${styles.val} ${gap < 0 ? styles.bad : styles.good}`}>
							{gap < 0 ? 'Over' : 'Within'} {fmt(Math.abs(gap), 'number1')}
						</b>
						<span className={styles.small}>
							forecast spend {fmt(spent + rest, 'number1')} vs budget{' '}
							{fmt(budget, 'number1')}
						</span>
					</div>
				</div>
				<div className={styles.full}>
					<span className={styles.label}>Runs out</span>
					<b className={`${styles.runs} ${out ? styles.bad : styles.good}`}>
						{s(r.runs_out)}
					</b>
				</div>
				<BurnLines r={r} />
			</div>
			<aside className={styles.burnSide}>
				<div className={styles.sideHead}>
					<span className={styles.label}>
						Run-out risk at current pace · {risk.length} of {rows.length} codes
					</span>
					<span className={`${styles.small} ${WIDE}`}>
						Bars: actual · commitments (hatched) · available | today
					</span>
				</div>
				<div className={styles.filter} role="group" aria-label="Show budget codes">
					{(
						[
							['over', `Forecast over · ${overs.length}`],
							['within', `Forecast within · ${withins.length}`],
							['all', `All · ${rows.length}`],
						] as const
					).map(([v, label]) => (
						<button
							key={v}
							type="button"
							aria-pressed={view === v}
							className={view === v ? styles.filterOn : undefined}
							onClick={() => setView(v)}
						>
							{label}
						</button>
					))}
				</div>
				<div className={styles.riskList}>
					{!listed.length && <p className={styles.empty}>No budget codes here.</p>}
					{listed.map((x) => (
						<RiskItem
							key={s(x.code)}
							r={x}
							active={s(x.code) === s(r.code)}
							onPick={() => setCode(s(x.code))}
						/>
					))}
				</div>
			</aside>
			<div className={`${styles.why} ${WIDE}`}>
				<div>
					<span className={styles.label}>
						Why it runs out · projected overrun {fmt(Math.max(0, -gap), 'number1')}
					</span>
					<p className={styles.whyText}>
						{ev
							? `Estimate at completion ${fmt(spent + rest, 'number1')} = actual ${fmt(spent, 'number1')} ÷ ${fmt(n(r.complete_pct), 'pct')} complete (earned value), against the budget ${fmt(budget, 'number1')}: ${gap < 0 ? 'over' : 'within'} by ${fmt(Math.abs(gap), 'number1')} at ${endMonth}.`
							: gap < 0
								? `Spent ${fmt(spent - (budget * elapsed) / total, 'number1')} ahead of plan to date (budget × ${elapsed}/${total} months), and the run-rate ${fmt(pace, 'number1')} is ${fmt(pace - plan, 'number1')} a month above plan for ${left} more months to ${endMonth}.`
								: `At the current run-rate this code stays within budget; ${fmt(gap, 'number1')} remains at ${endLabel} (${endMonth}).`}
					</p>
				</div>
				<div>
					<span className={styles.label}>Options</span>
					<ul className={styles.options}>
						{reqs.map((x) => (
							<li key={x.id}>
								<b>{x.id}</b> {x.type} {fmt(x.usd, 'number1')} from{' '}
								{x.from || 'new budget'} · pending
							</li>
						))}
						{surplus && (
							<li>
								Transfer from <b>{s(surplus.code)}</b> {s(surplus.name)}: forecast
								surplus {fmt(n(surplus.gap), 'number1')}
							</li>
						)}
						{gap < 0 && left > 0 && (
							<li>
								Reduce run-rate to{' '}
								{fmt(Math.max(0, (budget - spent) / left), 'number1')} per month to
								stay within budget
							</li>
						)}
						{rest > 0 && (
							<li>
								Open commitments {fmt(committed, 'number1')} cover{' '}
								{pct(Math.min(1, committed / rest))} of the projected remaining
								spend
							</li>
						)}
					</ul>
					<Link className={styles.btn} href={`/chat?ask=${encodeURIComponent(ask)}`}>
						Start a budget change
					</Link>
				</div>
			</div>
		</div>
	);
}

// ------------------------------------------------------------------------------------------------ projects

export function ProjectProgress({ rows }: { rows: Row[] }) {
	if (!rows.length) return <p className={styles.empty}>No projects in scope.</p>;
	return (
		<div className={styles.projects}>
			<div className={styles.tableWrap}>
				<table className={styles.table}>
					<thead>
						<tr>
							<th>Project</th>
							<th className={WIDE}>Phase</th>
							<th className={WIDE}>Window</th>
							<th className={`${styles.num} ${WIDE}`}>Phase budget</th>
							<th className={`${styles.num} ${WIDE}`}>Actual</th>
							<th className={`${styles.num} ${WIDE}`}>Committed</th>
							<th className={`${styles.num} ${WIDE}`}>Remaining</th>
							<th className={styles.num}>% spent</th>
							<th className={styles.num}>% complete</th>
							<th className={WIDE}>Status</th>
						</tr>
					</thead>
					<tbody>
						{rows.map((r) => {
							const sp = n(r.spent_pct);
							const ahead = n(r.ahead_pts);
							return (
								<tr key={s(r.project)}>
									<td>
										<b>{s(r.project)}</b>
									</td>
									<td className={WIDE}>{s(r.phase)}</td>
									<td className={WIDE}>{s(r.window)}</td>
									<td className={`${styles.num} ${WIDE}`}>
										{fmt(r.budget, 'number1')}
									</td>
									<td className={`${styles.num} ${WIDE}`}>
										{fmt(r.actual, 'number1')}
									</td>
									<td className={`${styles.num} ${WIDE}`}>
										{fmt(r.committed, 'number1')}
									</td>
									<td
										className={`${styles.num} ${WIDE} ${n(r.remaining) < 0 ? styles.bad : ''}`}
									>
										{fmt(r.remaining, 'number1')}
									</td>
									<td className={styles.num}>
										<span className={styles.spent}>
											<span className={styles.track}>
												<i
													style={{ width: `${Math.min(100, sp * 100)}%` }}
												/>
												<em
													style={{
														left: `${Math.min(100, n(r.complete_pct) * 100)}%`,
													}}
												/>
											</span>
											<span
												className={
													ahead > 10
														? styles.bad
														: ahead > 5
															? styles.warn
															: ''
												}
											>
												{pct(sp)}
											</span>
										</span>
									</td>
									<td className={styles.num}>{pct(n(r.complete_pct))}</td>
									<td className={WIDE}>
										<span
											className={
												ahead > 10
													? styles.pillBad
													: ahead > 5
														? styles.pillWarn
														: styles.pillGood
											}
										>
											{s(r.status)}
										</span>
									</td>
								</tr>
							);
						})}
					</tbody>
				</table>
			</div>
			<p className={`${styles.key} ${WIDE}`}>
				<span className={styles.swatch} style={{ background: YELLOW }} /> % spent (actual ÷
				phase budget)
				<span className={styles.tick} /> % complete
				<span className={styles.swatch} style={{ background: RED }} /> Red: spend more than
				10 points ahead · amber: 5 to 10
			</p>
		</div>
	);
}

// ------------------------------------------------------------------------------------------------ contingency

export function ContingencyPool({ rows }: { rows: Row[] }) {
	if (!rows.length) return <p className={styles.empty}>No contingency pool in scope.</p>;
	const sum = (k: string) => rows.reduce((a, r) => a + n(r[k]), 0);
	const approved = sum('approved');
	const used = sum('used');
	const pending = sum('pending');
	const balance = sum('balance');
	const reserve = sum('reserve');
	const share = approved ? (used + pending) / approved : 0;
	const bar = (v: number) => `${Math.max(0, Math.min(100, (v / (approved || 1)) * 100))}%`;
	return (
		<div className={styles.pool}>
			<div className={styles.poolTop}>
				<svg
					viewBox="0 0 64 64"
					className={styles.ring}
					role="img"
					aria-label={`${pct(share)} used or pending`}
				>
					<circle cx="32" cy="32" r="26" className={styles.ringTrack} />
					<circle
						cx="32"
						cy="32"
						r="26"
						className={styles.ringFill}
						strokeDasharray={`${Math.min(1, share) * 163.4} 163.4`}
						transform="rotate(-90 32 32)"
					/>
					<text x="32" y="36" textAnchor="middle" className={styles.ringText}>
						{pct(share)}
					</text>
				</svg>
				<div>
					<b className={styles.poolBal}>{fmt(balance, 'number')}</b>{' '}
					<span className={styles.small}>balance</span>
					<div className={styles.small}>
						{/* what the ring's share is of (screen audit, 20 Nov 2026) */}
						{pct(share)} of the approved {fmt(approved, 'number')} used or pending ·
						minimum reserve {fmt(reserve, 'number')} · headroom{' '}
						{fmt(balance - reserve, 'number')}
					</div>
				</div>
			</div>
			{[
				['Used', used, YELLOW],
				['Pending', pending, '#f0a43a'],
				['Balance', balance, GREEN],
			].map(([label, v, color]) => (
				<div key={label as string} className={styles.poolRow}>
					<span>{label}</span>
					<span className={styles.track}>
						<i style={{ width: bar(v as number), background: color as string }} />
						{label === 'Balance' && (
							<em style={{ left: bar(reserve) }} title="minimum reserve" />
						)}
					</span>
					<b className={styles.num}>{fmt(v, 'number')}</b>
				</div>
			))}
			<p className={styles.note}>
				Ring: (used + pending) ÷ approved {fmt(approved, 'number')}. Balance = approved −
				used − pending; the tick is the minimum reserve.
			</p>
		</div>
	);
}
