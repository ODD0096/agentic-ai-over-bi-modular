'use client';

/* Planning → Budget (spec v2.0 D2.1): the cycle's draft against its top-down targets and the approved reference.
   Four tiles, the budget lines by unit, cost centre and account, the submission status per unit and the five largest
   gaps. Owners edit only their own scope in a draft; the gap between targets and the proposal is shown, never
   plugged. Every popup is a formal dialog: Budget Line Inspector, Spread, Submission Review, Reconciliation. */

import { useMemo, useState } from 'react';
import w from '@components/work/work.module.css';
import { FpaError, post } from '@components/fpa/api';
import s from '../fpa.module.css';
import { useEmbedded } from '@components/fpa/embed';
import {
	kInput,
	kUnit,
	lineLabel,
	moneyK,
	moneyM,
	month,
	parseK,
	pct,
	type Money,
} from '@components/fpa/format';
import type { Context, Tile } from '@components/fpa/types';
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
} from '@components/fpa/ui';

type Line = {
	entity_id: string;
	bu_id: string;
	cost_center_id: string;
	account_id: string;
	account: string;
	line: string;
	owner_email: string | null;
	owner_name?: string | null;
	bu_name?: string;
	cost_center_name?: string;
	months: Record<string, number>;
	proposal: number;
	reference: number | null;
	vs_reference: number | null;
	version: Record<string, number>;
};
type Sub = {
	bu_id: string;
	bu_name: string;
	owner_email: string | null;
	owner_name?: string | null;
	state: string;
	due: string | null;
	note: string | null;
	/** a unit that planned at the target's level states one total instead of lines */
	line?: string | null;
	submitted_amount?: number | null;
};
type Gap = {
	bu_id: string;
	bu_name: string;
	line: string;
	target: number | null;
	bottom_up: number | null;
	gap: number | null;
	gap_pct: number | null;
	status: string;
};
type BudgetView = {
	fiscal_year: number | null;
	plan: { id: string; name: string; status: string } | null;
	reference: { id: string; name: string } | null;
	needs?: string;
	cutoff: string;
	tiles: Tile[];
	lines: Line[];
	submissions: Sub[];
	gaps: Gap[];
	reconciliation: {
		/** one total per P&L line (engine.budget.reconcile_targets): a list, each row naming its line */
		by_line: {
			line: string;
			target: number;
			bottom_up: number;
			gap: number;
			target_without_submission: number;
			bottom_up_without_target: number;
			bu_count: number;
		}[];
	} | null;
	editable: boolean;
	target_line?: string | null;
};

const dueLabel = (iso: string | null) =>
	iso
		? new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString('en-GB', {
				day: 'numeric',
				month: 'short',
				timeZone: 'UTC',
			})
		: '';

export function BudgetTab({ ctx, money }: { ctx: Context; money: Money }) {
	const embedded = useEmbedded();
	const v = useFpa<BudgetView>('/fpa/planning/budget');
	const [bu, setBu] = useState('all');
	const [inspect, setInspect] = useState<Line | null>(null);
	const [spread, setSpread] = useState<Line | null>(null);
	const [sub, setSub] = useState<Sub | null>(null);
	const [recon, setRecon] = useState(false);
	const [tile, setTile] = useState<Tile | null>(null);
	const lines = useMemo(
		() => (v.data?.lines ?? []).filter((l) => bu === 'all' || l.bu_id === bu),
		[v.data, bu],
	);
	if (v.error) return <Problem error={v.error} />;
	if (!v.data) return <Loading />;
	const d = v.data;
	if (!d.plan)
		return (
			<div className={w.empty}>
				<b>No budget version for FY{d.fiscal_year}</b>
				<p className={w.muted}>{d.needs}</p>
			</div>
		);
	const units = [
		...new Map([
			...d.submissions.map((x) => [x.bu_id, x.bu_name] as [string, string]),
			...d.lines.map(
				(l) =>
					[
						l.bu_id,
						d.submissions.find((x) => x.bu_id === l.bu_id)?.bu_name ?? l.bu_id,
					] as [string, string],
			),
		]).entries(),
	];
	const tiles = d.tiles.map((t) =>
		t.id === 'submitted_proposal' && t.units_total
			? {
					...t,
					sub: `of ${moneyM(t.of_target ?? null, money)} target · ${t.units_in} of ${t.units_total} units in`,
				}
			: t.id === 'gap_to_target' && t.units_total
				? { ...t, sub: `${t.units_in} of ${t.units_total} units in, like for like` }
				: t,
	);
	const k = kUnit(money);
	const lineName =
		d.target_line === 'ebitda'
			? 'EBITDA'
			: d.target_line
				? lineLabel(d.target_line)
				: 'Revenue';
	return (
		<div className={s.frame}>
			<div className={s.headRow}>
				<div className={s.context}>
					<span className={s.chip}>{d.plan.name}</span>
					<Status value={d.plan.status === 'draft' ? 'Draft' : d.plan.status} />
					{d.reference ? (
						<span className={s.chip}>Reference: {d.reference.name}</span>
					) : null}
					<label className={s.chip}>
						Unit{' '}
						<select
							className={s.chip}
							value={bu}
							onChange={(e) => setBu(e.target.value)}
							aria-label="Business unit"
						>
							<option value="all">All in scope</option>
							{units.map(([id, name]) => (
								<option key={id} value={id}>
									{name}
								</option>
							))}
						</select>
					</label>
				</div>
				<div className={w.row}>
					<button type="button" className={w.ghost} onClick={() => setRecon(true)}>
						Reconciliation
					</button>
					<WorkspaceLink template="W01" name="annual budget" fiscalYear={d.fiscal_year} />
				</div>
			</div>
			<KpiStrip tiles={tiles} money={money} onOpen={setTile} />
			<div className={s.split}>
				{!d.lines.length ? (
					<Card title={`Submitted totals, ${lineName}, FY${d.fiscal_year}`}>
						<p className={w.muted}>
							The units of this budget plan {lineName} as one total each, not line by
							line, so there are no budget lines to edit here.
						</p>
						<div className={s.scroll}>
							<table className={s.table}>
								<thead>
									<tr>
										<th>Unit</th>
										<th>Submitted, {k}</th>
										<th>Status</th>
										<th>Due</th>
									</tr>
								</thead>
								<tbody>
									{d.submissions
										.filter((x) => bu === 'all' || x.bu_id === bu)
										.map((x) => (
											<tr key={x.bu_id}>
												<td>
													<button
														type="button"
														className={s.rowBtn}
														onClick={() => setSub(x)}
													>
														{x.bu_name}
													</button>
												</td>
												<td>
													{x.submitted_amount == null
														? 'Not submitted'
														: moneyK(x.submitted_amount)}
												</td>
												<td>
													<Status value={x.state.replace('_', ' ')} />
												</td>
												<td className={s.dim}>{dueLabel(x.due)}</td>
											</tr>
										))}
								</tbody>
							</table>
						</div>
					</Card>
				) : (
					<Card title={`Budget lines, FY${d.fiscal_year}`}>
						<div className={s.scroll}>
							<table className={`${s.table} ${s.tableFit}`}>
								<thead>
									<tr>
										<th>Line</th>
										<th>Unit · cost centre</th>
										<th>Proposal, {k}</th>
										<th>Approved reference, {k}</th>
										<th>Against reference, {k}</th>
										<th>Owner</th>
										{d.editable ? (
											<th className={s.act} aria-label="Actions" />
										) : null}
									</tr>
								</thead>
								<tbody>
									{lines.map((l) => (
										<tr key={`${l.bu_id}|${l.cost_center_id}|${l.account_id}`}>
											<td>
												<button
													type="button"
													className={s.rowBtn}
													onClick={() => setInspect(l)}
												>
													{l.account}
												</button>
											</td>
											<td className={`${s.dim} ${s.wrap}`}>
												{l.bu_name ??
													d.submissions.find((x) => x.bu_id === l.bu_id)
														?.bu_name ??
													'—'}{' '}
												· {l.cost_center_name ?? '—'}
											</td>
											<td>{moneyK(l.proposal)}</td>
											<td className={s.dim}>{moneyK(l.reference)}</td>
											<td
												className={
													l.vs_reference === null
														? s.dim
														: l.vs_reference >= 0
															? s.good
															: s.bad
												}
											>
												{moneyK(l.vs_reference, { sign: true })}
											</td>
											<td className={s.dim}>{l.owner_name ?? '—'}</td>
											{d.editable ? (
												<td className={s.act}>
													<button
														type="button"
														className={`${w.ghost} ${s.small}`}
														onClick={() => setSpread(l)}
														aria-label={`Spread ${l.account}, ${l.cost_center_name ?? ''}`}
													>
														Spread
													</button>
												</td>
											) : null}
										</tr>
									))}
								</tbody>
							</table>
						</div>
					</Card>
				)}
				<div className={s.frame}>
					<Card title="Submissions by unit">
						<ul className={w.list}>
							{d.submissions.map((x) => (
								<li key={x.bu_id} className={w.listRow}>
									<button
										type="button"
										className={s.rowBtn}
										onClick={() => setSub(x)}
									>
										{x.bu_name}
									</button>
									<span className={w.row}>
										<span className={w.small}>
											{x.due ? `Due ${dueLabel(x.due)}` : ''}
										</span>
										<Status value={x.state.replace('_', ' ')} />
									</span>
								</li>
							))}
						</ul>
					</Card>
					{embedded ? null : (
						<Card title={`Largest gaps to target (${lineName})`}>
							<ul className={w.list}>
								{d.gaps.map((g) => (
									<li key={`${g.bu_id}${g.line}`} className={w.listRow}>
										<span>{g.bu_name}</span>
										<span
											className={g.gap !== null && g.gap < 0 ? s.bad : s.good}
										>
											{moneyM(g.gap, money, { sign: true })} ({pct(g.gap_pct)}
											)
										</span>
									</li>
								))}
								{!d.gaps.length ? (
									<li className={w.muted}>No gaps among the submitted units.</li>
								) : null}
							</ul>
							<p className={w.small}>
								Submitted bottom-up − top-down target per unit; never plugged.
							</p>
						</Card>
					)}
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
							{d.plan.name} ({d.plan.status}); actuals closed through{' '}
							{ctx.cutoff ? month(ctx.cutoff) : '—'}.
						</p>
					</Section>
				</Dialog>
			) : null}
			{inspect ? (
				<LineInspector
					line={inspect}
					planId={d.plan.id}
					money={money}
					onClose={() => setInspect(null)}
				/>
			) : null}
			{spread ? (
				<SpreadDialog
					line={spread}
					planId={d.plan.id}
					money={money}
					onClose={() => setSpread(null)}
					onDone={() => {
						setSpread(null);
						v.reload();
					}}
				/>
			) : null}
			{sub ? (
				<SubmissionDialog
					sub={sub}
					planId={d.plan.id}
					ctx={ctx}
					lines={d.lines.filter((l) => l.bu_id === sub.bu_id)}
					money={money}
					onClose={() => setSub(null)}
					onDone={() => {
						setSub(null);
						v.reload();
					}}
				/>
			) : null}
			{recon ? (
				<Dialog
					title="Reconciliation, top-down and bottom-up"
					onClose={() => setRecon(false)}
				>
					<div className={s.scroll}>
						<table className={s.table}>
							<thead>
								<tr>
									<th>Line</th>
									<th>Top-down target, {k}</th>
									<th>Bottom-up (submitted), {k}</th>
									<th>Gap, {k}</th>
								</tr>
							</thead>
							<tbody>
								{[...(d.reconciliation?.by_line ?? [])]
									// lines with a target first; a line nobody set a target for says so
									.sort(
										(a, b) =>
											Number(noTarget(a)) - Number(noTarget(b)) ||
											lineLabel(a.line).localeCompare(lineLabel(b.line)),
									)
									.map((r) => (
										<tr key={r.line}>
											<td>{lineLabel(r.line)}</td>
											{noTarget(r) ? (
												<>
													<td className={w.muted}>No target set</td>
													<td>{moneyK(r.bottom_up)}</td>
													<td className={w.muted}>—</td>
												</>
											) : (
												<>
													<td>{moneyK(r.target)}</td>
													<td>{moneyK(r.bottom_up)}</td>
													<td className={r.gap < 0 ? s.bad : s.good}>
														{moneyK(r.gap, { sign: true })}
													</td>
												</>
											)}
										</tr>
									))}
								{(d.reconciliation?.by_line ?? []).length ? null : (
									<tr>
										<td colSpan={4} className={w.muted}>
											No top-down targets or submitted lines yet.
										</td>
									</tr>
								)}
							</tbody>
						</table>
					</div>
					<p className={w.small}>
						The gap stays visible until owners revise their submissions; nothing is
						plugged.
					</p>
				</Dialog>
			) : null}
		</div>
	);
}

/** A line with submitted amounts but no top-down target for any business unit. */
const noTarget = (r: {
	target: number;
	bottom_up: number;
	target_without_submission: number;
	bottom_up_without_target: number;
}) =>
	r.target === 0 &&
	r.target_without_submission === 0 &&
	r.bottom_up_without_target === r.bottom_up;

function LineInspector({
	line,
	planId,
	money,
	onClose,
}: {
	line: Line;
	planId: string;
	money: Money;
	onClose: () => void;
}) {
	const q = new URLSearchParams({
		plan_id: planId,
		entity_id: line.entity_id,
		bu_id: line.bu_id,
		cost_center_id: line.cost_center_id,
		account_id: line.account_id,
	});
	const v = useFpa<{
		lines: { period: string; amount: number; version: number }[];
		actuals: Record<string, number>;
		history: {
			occurred_at: string;
			actor_id: string;
			actor_name?: string;
			event_type: string;
			reason: string | null;
		}[];
		formula: string;
	}>(`/fpa/planning/budget/line?${q.toString()}`);
	return (
		<Dialog
			title={`Budget line, ${line.account}`}
			sub={`${line.bu_name ?? '—'} · ${line.cost_center_name ?? '—'} · owner ${line.owner_name ?? '—'}`}
			onClose={onClose}
			side
		>
			{v.error ? <Problem error={v.error} /> : null}
			{!v.data && !v.error ? <Loading /> : null}
			{v.data ? (
				<>
					<Section title="Months">
						<div className={s.scroll}>
							<table className={s.table}>
								<thead>
									<tr>
										<th>Month</th>
										<th>Budget, {kUnit(money)}</th>
										<th>Same month last year (actual), {kUnit(money)}</th>
									</tr>
								</thead>
								<tbody>
									{v.data.lines.map((r) => {
										const ly = `${Number(r.period.slice(0, 4)) - 1}${r.period.slice(4)}`;
										return (
											<tr key={r.period}>
												<td>{month(r.period)}</td>
												<td>{moneyK(Number(r.amount))}</td>
												<td className={s.dim}>
													{moneyK(v.data!.actuals[ly] ?? null)}
												</td>
											</tr>
										);
									})}
								</tbody>
							</table>
						</div>
					</Section>
					<Section title="Formula">
						<p className={w.muted}>{v.data.formula}</p>
					</Section>
					<Section title="History of this version">
						<ul className={s.evidence}>
							{v.data.history.map((h) => (
								<li key={`${h.occurred_at}${h.event_type}`}>
									{String(h.occurred_at).slice(0, 16).replace('T', ' ')} ·{' '}
									{h.event_type.replace('fpa_', '').replace(/_/g, ' ')} ·{' '}
									<span data-no-translate>{h.actor_name ?? 'Someone'}</span>
									{h.reason ? ` — ${h.reason}` : ''}
								</li>
							))}
							{!v.data.history.length ? <li>No changes recorded yet.</li> : null}
						</ul>
					</Section>
				</>
			) : null}
		</Dialog>
	);
}

function SpreadDialog({
	line,
	planId,
	money,
	onClose,
	onDone,
}: {
	line: Line;
	planId: string;
	money: Money;
	onClose: () => void;
	onDone: () => void;
}) {
	// typed in thousands of the company's currency, as the tables read (audit P4, P11)
	const [total, setTotal] = useState(kInput(line.proposal));
	// untouched, the exact current total is kept (the field shows it rounded to 0.1k)
	const amount = total === kInput(line.proposal) ? Math.round(line.proposal) : parseK(total);
	const [method, setMethod] = useState<'profile' | 'even'>('profile');
	const [reason, setReason] = useState('');
	const [err, setErr] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const save = async () => {
		setBusy(true);
		setErr(null);
		try {
			await post('/fpa/planning/budget/spread', {
				plan_id: planId,
				entity_id: line.entity_id,
				bu_id: line.bu_id,
				cost_center_id: line.cost_center_id,
				account_id: line.account_id,
				total: amount,
				method,
				reason,
			});
			onDone();
		} catch (e) {
			setErr(e instanceof FpaError ? e.message : String(e));
		} finally {
			setBusy(false);
		}
	};
	return (
		<Dialog
			title={`Spread, ${line.account}`}
			sub="Spread a yearly amount over the open months; the months add up exactly."
			onClose={onClose}
		>
			<div className={s.formGrid}>
				<label className={s.field}>
					<span>Year total ({kUnit(money)}, costs negative)</span>
					<span className={s.moneyInput}>
						<span className={s.moneyAffix} aria-hidden="true">
							{kUnit(money).replace(/\s?k$/, '')}
						</span>
						<input
							className={w.input}
							value={total}
							onChange={(e) => setTotal(e.target.value)}
							onBlur={() => amount !== null && setTotal(kInput(amount))}
							inputMode="decimal"
							aria-invalid={amount === null}
						/>
						<span className={s.moneyAffix} aria-hidden="true">
							k
						</span>
					</span>
				</label>
				<label className={s.field}>
					<span>Method</span>
					<select
						className={w.select}
						value={method}
						onChange={(e) => setMethod(e.target.value as 'profile' | 'even')}
					>
						<option value="profile">
							Last year&apos;s monthly profile of this line
						</option>
						<option value="even">Even</option>
					</select>
				</label>
			</div>
			<p className={w.small}>
				Now {moneyK(line.proposal)} {kUnit(money)}; closed months are never changed.
			</p>
			<ReasonField value={reason} onChange={setReason} min={0} label="Note (optional)" />
			{err ? <p className={w.error}>{err}</p> : null}
			<div className={w.row}>
				<button
					type="button"
					className={w.primary}
					disabled={busy || amount === null}
					onClick={save}
				>
					Spread
				</button>
				<button type="button" className={w.ghost} onClick={onClose}>
					Cancel
				</button>
			</div>
		</Dialog>
	);
}

function SubmissionDialog({
	sub,
	planId,
	ctx,
	lines,
	money,
	onClose,
	onDone,
}: {
	sub: Sub;
	planId: string;
	ctx: Context;
	lines: Line[];
	money: Money;
	onClose: () => void;
	onDone: () => void;
}) {
	const [note, setNote] = useState('');
	const [err, setErr] = useState<string | null>(null);
	const fpaTeam = ctx.scope.permissions.includes('fpa:workspace:create');
	const act = async (state: string) => {
		setErr(null);
		try {
			await post(`/fpa/planning/budget/submissions/${planId}/${sub.bu_id}`, { state, note });
			onDone();
		} catch (e) {
			setErr(e instanceof FpaError ? e.message : String(e));
		}
	};
	const total = lines.reduce((a, l) => a + l.proposal, 0);
	return (
		<Dialog
			title={`Submission, ${sub.bu_name}`}
			sub={<Status value={sub.state.replace('_', ' ')} />}
			onClose={onClose}
		>
			<Section title="Completeness">
				<p className={w.muted}>
					{lines.length} budget lines, net effect on profit {moneyM(total, money)}; owner{' '}
					{sub.owner_name ?? '—'}
					{sub.due ? `, due ${dueLabel(sub.due)}` : ''}.
				</p>
				{sub.note ? <p className={w.note}>{sub.note}</p> : null}
			</Section>
			<ReasonField
				value={note}
				onChange={setNote}
				min={0}
				label="Note to the owner or FP&A (optional)"
			/>
			{err ? <p className={w.error}>{err}</p> : null}
			<div className={w.row}>
				{['not_started', 'in_progress', 'returned'].includes(sub.state) ? (
					<button type="button" className={w.primary} onClick={() => act('submitted')}>
						Submit
					</button>
				) : null}
				{sub.state === 'submitted' && fpaTeam ? (
					<>
						<button type="button" className={w.primary} onClick={() => act('accepted')}>
							Accept
						</button>
						<button type="button" className={w.ghost} onClick={() => act('returned')}>
							Return to owner
						</button>
					</>
				) : null}
			</div>
		</Dialog>
	);
}
