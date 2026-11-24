'use client';

/* Planning → Workforce (spec v2.0 D2.4): opening and closing FTE, personnel cost and revenue per FTE; FTE movements
   per department and month (opening + hires − exits + transfers = closing, rolled by the engine), personnel cost and
   its cash timing per entity. Finance sees aggregates; position and salary detail is for HR only. */

import { useState } from 'react';
import w from '@components/work/work.module.css';
import { FpaError, post } from '@components/fpa/api';
import s from '../fpa.module.css';
import {
	money as fmtMoney,
	kUnit,
	lineLabel,
	moneyK,
	month,
	num,
	type Money,
} from '@components/fpa/format';
import type { Context, Lines, Preview, Tile } from '@components/fpa/types';
import {
	Card,
	checkName,
	Dialog,
	IntegrityChecks,
	KpiStrip,
	Loading,
	Problem,
	ReasonField,
	Section,
	Status,
	useFpa,
	WorkspaceLink,
} from '@components/fpa/ui';

type Row = {
	period: string;
	opening_fte: number;
	hires: number;
	exits: number;
	transfers_in: number;
	transfers_out: number;
	closing_fte: number;
};
type Dept = {
	bu_id: string;
	bu_name: string;
	department: string;
	actual: Record<string, Record<string, number>>;
	plan: Row[];
};
type View = {
	plan_id: string;
	cutoff: string;
	periods: string[];
	input_hash: string;
	tiles: Tile[];
	entities: Record<string, Lines>;
	departments: Dept[];
	check: { status: string; max_abs_diff: number };
	positions: {
		entity_id: string;
		bu_id: string;
		department: string;
		status: string;
		positions: number;
		fte: number;
	}[];
	hr_detail_allowed: boolean;
	needs?: string;
};

export function WorkforceTab({ ctx, money }: { ctx: Context; money: Money }) {
	const v = useFpa<View>('/fpa/planning/workforce');
	const [hire, setHire] = useState<Dept | null>(null);
	const [opts, setOpts] = useState<Dept | null>(null);
	const [hr, setHr] = useState(false);
	if (v.error) return <Problem error={v.error} />;
	if (!v.data) return <Loading />;
	const d = v.data;
	if (d.needs) return <p className={w.muted}>{d.needs}</p>;
	const canPlan = ctx.scope.permissions.some(
		(p) => p === 'fpa:workforce:edit' || p === 'fpa:plan:edit',
	);
	return (
		<div className={s.frame}>
			<div className={s.headRow}>
				<span />
				<div className={w.row}>
					<WorkspaceLink template="W06" name="workforce plan" />
				</div>
			</div>
			<KpiStrip tiles={d.tiles} money={money} />
			<div className={s.context}>
				<IntegrityChecks
					checks={[
						{
							name: checkName('fte_rollforward'),
							status: d.check.status,
							detail: d.check.max_abs_diff
								? `largest difference ${num(d.check.max_abs_diff, 2)}`
								: undefined,
						},
					]}
					evidence={[`input fingerprint ${d.input_hash.slice(0, 10)}`]}
				/>
				{d.hr_detail_allowed ? (
					<button type="button" className={w.ghost} onClick={() => setHr(true)}>
						Position detail (HR)
					</button>
				) : (
					<span className={w.small}>Position and salary detail is for HR only.</span>
				)}
			</div>
			<Card title="FTE by department and month">
				<div className={s.scroll}>
					<table className={s.table}>
						<thead>
							<tr>
								<th>Department</th>
								<th>Opening {month(d.cutoff)}</th>
								{d.periods.map((p) => (
									<th key={p}>{month(p)}</th>
								))}
								<th>Hires</th>
								<th>Exits</th>
								<th aria-label="Actions" />
							</tr>
						</thead>
						<tbody>
							{d.departments.map((x) => (
								<tr key={`${x.bu_id}|${x.department}`}>
									<td>
										{x.bu_name} · {x.department}
									</td>
									<td className={s.actual}>{num(x.plan[0]?.opening_fte, 1)}</td>
									{x.plan.map((r) => (
										<td
											key={r.period}
											title={`+${r.hires} hires, −${r.exits} exits, +${r.transfers_in}/−${r.transfers_out} transfers`}
										>
											{num(r.closing_fte, 1)}
										</td>
									))}
									<td>
										{num(
											x.plan.reduce((a, r) => a + r.hires, 0),
											1,
										)}
									</td>
									<td>
										{num(
											x.plan.reduce((a, r) => a + r.exits, 0),
											1,
										)}
									</td>
									<td>
										<div className={w.row}>
											{canPlan ? (
												<button
													type="button"
													className={w.ghost}
													onClick={() => setHire(x)}
												>
													Plan hire
												</button>
											) : null}
											<button
												type="button"
												className={w.ghost}
												onClick={() => setOpts(x)}
											>
												Hiring options
											</button>
										</div>
									</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
			</Card>
			<Card title={`Personnel cost and cash timing by entity, ${kUnit(money)}`}>
				<div className={s.scroll}>
					<table className={s.table}>
						<thead>
							<tr>
								<th>Entity · line</th>
								{d.periods.map((p) => (
									<th key={p}>{month(p)}</th>
								))}
							</tr>
						</thead>
						<tbody>
							{Object.entries(d.entities).flatMap(([e, lines]) =>
								(
									[
										'avg_fte',
										'salary_cost',
										'benefits_cost',
										'bonus_accrual',
										'bonus_paid',
									] as const
								).map((l) => (
									<tr key={`${e}${l}`}>
										<td>
											{ctx.entities.find((x) => x.id === e)?.name ?? e} ·{' '}
											{lineLabel(l).toLowerCase()}
										</td>
										{d.periods.map((p) => (
											<td key={p}>
												{l === 'avg_fte'
													? num(lines[l]?.[p] ?? null, 1)
													: moneyK(lines[l]?.[p] ?? null)}
											</td>
										))}
									</tr>
								)),
							)}
						</tbody>
					</table>
				</div>
				<p className={w.small}>
					Bonus accrues monthly as cost and is paid in cash in its payment month (cost ≠
					cash timing).
				</p>
			</Card>
			{hire ? (
				<HireDialog
					dept={hire}
					periods={d.periods}
					entityOf={ctx.business_units.find((b) => b.id === hire.bu_id)?.entity_id ?? ''}
					onClose={() => setHire(null)}
					onDone={() => {
						setHire(null);
						v.reload();
					}}
				/>
			) : null}
			{opts ? (
				<HiringOptions
					dept={opts}
					periods={d.periods}
					money={money}
					entityOf={
						ctx.business_units.find((b) => b.id === opts.bu_id)?.entity_id ?? null
					}
					onClose={() => setOpts(null)}
				/>
			) : null}
			{hr ? <HrDetail onClose={() => setHr(false)} money={money} /> : null}
		</div>
	);
}

function HireDialog({
	dept,
	periods,
	entityOf,
	onClose,
	onDone,
}: {
	dept: Dept;
	periods: string[];
	entityOf: string;
	onClose: () => void;
	onDone: () => void;
}) {
	const [period, setPeriod] = useState(periods[0]);
	const [fte, setFte] = useState(1);
	const [reason, setReason] = useState('');
	const [err, setErr] = useState<string | null>(null);
	return (
		<Dialog
			title={`Plan hire · ${dept.department}`}
			sub="Adds hires to the working draft; the cost follows from the engine."
			onClose={onClose}
		>
			<div className={s.formGrid}>
				<label className={s.field}>
					<span>Start month</span>
					<select
						className={w.select}
						value={period}
						onChange={(e) => setPeriod(e.target.value)}
					>
						{periods.map((p) => (
							<option key={p} value={p}>
								{month(p)}
							</option>
						))}
					</select>
				</label>
				<label className={s.field}>
					<span>FTE</span>
					<input
						className={w.input}
						type="number"
						min={0.5}
						step={0.5}
						value={fte}
						onChange={(e) => setFte(Number(e.target.value))}
					/>
				</label>
			</div>
			<ReasonField value={reason} onChange={setReason} />
			{err ? <p className={w.error}>{err}</p> : null}
			<button
				type="button"
				className={w.primary}
				disabled={reason.trim().length < 10}
				onClick={async () => {
					try {
						await post('/fpa/workforce/hire', {
							entity_id: entityOf,
							bu_id: dept.bu_id,
							department: dept.department,
							period,
							fte,
							reason,
						});
						onDone();
					} catch (e) {
						setErr(e instanceof FpaError ? e.message : String(e));
					}
				}}
			>
				Add to the plan
			</button>
		</Dialog>
	);
}

function HiringOptions({
	dept,
	periods,
	money,
	entityOf,
	onClose,
}: {
	dept: Dept;
	periods: string[];
	money: Money;
	entityOf: string | null;
	onClose: () => void;
}) {
	const [n, setN] = useState(2);
	const [period, setPeriod] = useState(periods[0]);
	const [res, setRes] = useState<Preview | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const run = async () => {
		setErr(null);
		try {
			setRes(
				await post<Preview>('/fpa/scenarios/preview', {
					deltas: [
						{
							driver_id: 'hires',
							entity_id: entityOf,
							period_from: period,
							abs_change: n,
							reason: `${n} hires in ${dept.department}`,
						},
					],
				}),
			);
		} catch (e) {
			setErr(e instanceof FpaError ? e.message : String(e));
		}
	};
	const k = res?.kpis;
	return (
		<Dialog
			title={`Hiring options · ${dept.department}`}
			sub="The cost and cash impact of extra hires in the entity, from the engine (a preview, nothing is recorded)."
			onClose={onClose}
		>
			<div className={s.formGrid}>
				<label className={s.field}>
					<span>Extra hires per month from</span>
					<select
						className={w.select}
						value={period}
						onChange={(e) => setPeriod(e.target.value)}
					>
						{periods.map((p) => (
							<option key={p} value={p}>
								{month(p)}
							</option>
						))}
					</select>
				</label>
				<label className={s.field}>
					<span>FTE per month</span>
					<input
						className={w.input}
						type="number"
						min={0.5}
						step={0.5}
						value={n}
						onChange={(e) => setN(Number(e.target.value))}
					/>
				</label>
			</div>
			<button type="button" className={w.primary} onClick={run}>
				Compare with the plan
			</button>
			{err ? <p className={w.error}>{err}</p> : null}
			{k ? (
				<Section title="Impact">
					<ul className={s.evidence}>
						{(
							[
								'ebitda_fy',
								'net_profit_fy',
								'closing_cash_end',
								'min_closing_cash',
							] as const
						).map((x) => (
							<li key={x}>
								{x.replace(/_/g, ' ')}: {fmtMoney(k[x]?.baseline ?? null, money)} →{' '}
								{fmtMoney(k[x]?.adjusted ?? null, money)}
							</li>
						))}
					</ul>
					<p className={w.small}>
						{res?.feasible
							? 'Stays within the minimum cash.'
							: 'Breaches a constraint — see Scenarios.'}
					</p>
				</Section>
			) : null}
		</Dialog>
	);
}

function HrDetail({ onClose, money }: { onClose: () => void; money: Money }) {
	const v = useFpa<
		{
			position_id: string;
			department: string;
			job_title: string;
			grade: string;
			fte: number;
			status: string;
			annual_cost: number;
		}[]
	>('/fpa/workforce/positions');
	return (
		<Dialog
			title="Positions (HR only)"
			sub="Individual cost is restricted to HR; it is never shown to Finance or the agent."
			onClose={onClose}
			side
		>
			{v.error ? <Problem error={v.error} /> : null}
			{v.data ? (
				<div className={s.scroll}>
					<table className={s.table}>
						<thead>
							<tr>
								<th>Position</th>
								<th>Department</th>
								<th>FTE</th>
								<th>Status</th>
								<th>Annual cost</th>
							</tr>
						</thead>
						<tbody>
							{v.data.map((p) => (
								<tr key={p.position_id}>
									<td>
										{p.job_title} ({p.grade})
									</td>
									<td>{p.department}</td>
									<td>{num(p.fte, 1)}</td>
									<td>
										<Status value={p.status.replace('_', ' ')} />
									</td>
									<td>{fmtMoney(p.annual_cost, money)}</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
			) : null}
		</Dialog>
	);
}
