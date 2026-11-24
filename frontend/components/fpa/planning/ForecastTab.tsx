'use client';

/* Planning → Forecast (spec v2.0 D2.2, E4): four tiles, the existing Forecast / Drivers / Model widget bound to the
   organisation's OFFICIAL forecast runs (Predictive Intelligence owns them; nothing is re-forecast here), and the
   integrated monthly P&L, balance sheet and cash flow of the working forecast version from one engine run — closed
   months left of the cutoff (immutable), forward months right of it. An approved model is not an approved outlook:
   the outlook is released at gate G4 of the forecast cycle. */

import { useState } from 'react';
import { DriversTab as ModelDrivers } from '@components/predict/DriversTab';
import { ForecastWidget, type WidgetData } from '@components/predict/ForecastWidget';
import w from '@components/work/work.module.css';
import s from '../fpa.module.css';
import {
	isFteLine,
	isRatioLine,
	lineLabel,
	kUnit,
	money as fmtMoney,
	moneyK,
	moneyM,
	month,
	num,
	pct,
	type Money,
} from '@components/fpa/format';
import type { Context, Kpis, StatementRow, Statements, Tile } from '@components/fpa/types';
import {
	Card,
	checkName,
	Dialog,
	IntegrityChecks,
	KpiStrip,
	Loading,
	Problem,
	Section,
	Status,
	useFpa,
	WorkspaceLink,
} from '@components/fpa/ui';

type Run = {
	run_id: number;
	spec_id: number;
	name: string;
	model_version_id: number;
	version: string;
	engine: string;
	as_of: string;
	quality: { wape: number | null; bias: number | null; coverage80: number | null };
	widget: WidgetData | null;
};
type ForecastView = {
	plan_id: string | null;
	plan?: { id: string; name: string; status: string };
	kpis?: Kpis;
	statements?: Statements;
	predictive: { runs: Run[]; needs: string | null };
	budget_reference?: { id: string; name: string } | null;
};

const FORMULA: Record<string, string> = {
	revenue: 'volume × price where both drivers exist, else the revenue driver',
	cogs: 'revenue × COGS %',
	personnel: 'average FTE × cost per FTE × (1 + benefits %) + bonus accrual',
	other_opex: 'driver × inflation index (monthly compounding from the month inflation is set)',
	depreciation: '(opening PP&E + capex ÷ 2) × annual rate ÷ 12',
	interest: 'opening term debt × debt rate ÷ 12 + opening facility × facility rate ÷ 12',
	tax: 'max(0, profit before tax) × tax rate',
	ar: 'revenue × DSO ÷ days in the month',
	inventory: 'COGS × DIO ÷ days in the month',
	ap: 'purchases × DPO ÷ days in the month',
	cash: 'opening cash + operating, investing and financing cash flows',
	closing_cash: 'opening cash + net cash movement',
	facility:
		'opening + draws − repayments (draw only to reach the minimum cash, within the limit)',
	unfunded_shortfall:
		'the part of a gap below the minimum cash the facility cannot fund (never plugged)',
	equity: 'opening equity + net profit − dividends',
	cash_before_financing:
		'opening cash + operating and investing flows − scheduled repayments − dividends',
};

export function ForecastTab({
	ctx,
	money,
	onScenarios,
}: {
	ctx: Context;
	money: Money;
	onScenarios: () => void;
}) {
	const [entity, setEntity] = useState<string>('');
	const path = `/fpa/planning/forecast${entity ? `?entity_id=${entity}` : ''}`;
	const v = useFpa<ForecastView>(path);
	const [sub, setSub] = useState<'forecast' | 'drivers' | 'model'>('forecast');
	const [run, setRun] = useState<number>(0);
	const [stmt, setStmt] = useState<'pl' | 'bs' | 'cf'>('pl');
	const [line, setLine] = useState<StatementRow | null>(null);
	const [m, setM] = useState<string | null>(null);
	if (v.error) return <Problem error={v.error} />;
	if (!v.data) return <Loading />;
	const d = v.data;
	const runs = d.predictive.runs;
	const r = runs[run];
	const k = d.kpis ?? {};
	const st = d.statements;
	const tiles: Tile[] = [
		{
			id: 'rev',
			label: 'Revenue, next 12 months',
			value: k.revenue_fy ?? null,
			unit: 'currency',
			basis: `Sum of forward revenue ${st ? `${month(st.periods[0])}–${month(st.periods[st.periods.length - 1])}` : ''} (engine)`,
		},
		{
			id: 'ebitda',
			label: 'EBITDA, next 12 months',
			value: k.ebitda_fy ?? null,
			unit: 'currency',
			basis: 'Sum of forward EBITDA (engine; margin from totals)',
		},
		{
			id: 'cash',
			label: 'Closing cash',
			value: k.closing_cash_end ?? null,
			unit: 'currency',
			basis: `Closing cash at the horizon end; lowest month ${moneyM(k.min_closing_cash ?? null, money)}`,
		},
		{
			id: 'quality',
			label: 'Forecast quality',
			value:
				r?.quality.wape !== null && r?.quality.wape !== undefined
					? pct(r.quality.wape, 1, true)
					: 'No official model',
			unit: 'text',
			basis: r
				? `Rolling backtest WAPE of ${r.name} ${r.version}; 80% interval coverage ${pct(r.quality.coverage80, 0, true)}`
				: (d.predictive.needs ?? ''),
		},
	];
	const entities = ctx.scope.all
		? ctx.entities
		: ctx.entities.filter((e) => ctx.scope.entities.includes(e.id));
	return (
		<div className={s.frame}>
			<div className={s.headRow}>
				<div className={s.context}>
					{d.plan ? (
						<>
							<span className={s.chip}>{d.plan.name}</span>
							<Status
								value={
									d.plan.status === 'published'
										? 'Released outlook'
										: d.plan.status === 'draft'
											? 'Draft'
											: d.plan.status
								}
							/>
						</>
					) : null}
					<label className={s.chip}>
						View{' '}
						<select
							className={s.chip}
							value={entity}
							onChange={(e) => setEntity(e.target.value)}
							aria-label="Entity"
						>
							{ctx.scope.all ? (
								<option value="">Group</option>
							) : (
								<option value="">Choose an entity</option>
							)}
							{entities.map((e) => (
								<option key={e.id} value={e.id}>
									{e.name}
								</option>
							))}
						</select>
					</label>
				</div>
				<div className={w.row}>
					<a
						className={w.ghost}
						href={`/chat?ask=${encodeURIComponent('Why does closing cash move over the forecast horizon, and which drivers matter most?')}`}
					>
						Ask about forecast
					</a>
					<button type="button" className={w.ghost} onClick={onScenarios}>
						Open in Scenarios
					</button>
					<WorkspaceLink template="W02" name="forecast cycle" />
				</div>
			</div>
			<KpiStrip tiles={tiles} money={money} />
			<Card
				title="Forecast · Drivers · Model"
				actions={
					runs.length > 1 ? (
						<select
							className={s.chip}
							value={run}
							onChange={(e) => setRun(Number(e.target.value))}
							aria-label="Prediction"
						>
							{runs.map((x, i) => (
								<option key={x.run_id} value={i}>
									{x.name}
								</option>
							))}
						</select>
					) : null
				}
			>
				{!r ? (
					<p className={w.muted}>{d.predictive.needs}</p>
				) : (
					<>
						<div className={s.tabs} role="tablist" aria-label="Forecast widget">
							{(['forecast', 'drivers', 'model'] as const).map((t) => (
								<button
									key={t}
									type="button"
									role="tab"
									aria-selected={sub === t}
									className={`${s.tab} ${sub === t ? s.tabOn : ''}`}
									onClick={() => setSub(t)}
								>
									{t === 'forecast'
										? 'Forecast'
										: t === 'drivers'
											? 'Drivers'
											: 'Model'}
								</button>
							))}
						</div>
						<p className={w.small}>
							Official run {r.run_id} of {r.name} {r.version} ({r.engine}), as of{' '}
							{String(r.as_of).slice(0, 10)}. A predictive model, separate from the
							planning drivers.
						</p>
						{sub === 'forecast' && r.widget ? (
							<ForecastWidget kind="line" title={r.name} d={r.widget} />
						) : null}
						{sub === 'drivers' ? (
							<ModelDrivers runId={r.run_id} month={m} onMonth={setM} />
						) : null}
						{sub === 'model' ? <Passport mv={r.model_version_id} /> : null}
					</>
				)}
			</Card>
			{st ? (
				<Card
					title={`Financial forecast · ${entity ? entities.find((e) => e.id === entity)?.name : 'Group'}`}
					actions={
						<div className={s.pillRow} role="tablist" aria-label="Statement">
							{(['pl', 'bs', 'cf'] as const).map((x) => (
								<button
									key={x}
									type="button"
									role="tab"
									aria-selected={stmt === x}
									className={`${s.pill} ${stmt === x ? s.pillOn : ''}`}
									onClick={() => setStmt(x)}
								>
									{x === 'pl'
										? 'P&L'
										: x === 'bs'
											? 'Balance sheet'
											: 'Cash flow'}
								</button>
							))}
						</div>
					}
				>
					<IntegrityChecks
						checks={st.checks.map((c) => ({
							name: checkName(c.control_id),
							status: c.status,
							detail: c.max_abs_diff
								? `largest difference ${num(c.max_abs_diff, 2)}`
								: undefined,
						}))}
						evidence={[
							`engine ${st.engine_version}`,
							`input fingerprint ${st.input_hash.slice(0, 10)}`,
						]}
					/>
					<div className={s.scroll}>
						<table className={s.table}>
							<thead>
								<tr>
									<th>Line (money in {kUnit(money)})</th>
									{st.actual_periods.map((p) => (
										<th key={p}>{month(p)}</th>
									))}
									{st.periods.map((p, i) => (
										<th key={p} className={i === 0 ? s.cut : undefined}>
											{month(p)}
										</th>
									))}
									<th>Forward total</th>
								</tr>
							</thead>
							<tbody>
								{st.sections[stmt].map((row) => (
									<tr
										key={row.line}
										className={
											[
												'gross_profit',
												'ebitda',
												'ebit',
												'net_profit',
												'cfo',
												'closing_cash',
												'equity',
											].includes(row.line)
												? s.sub
												: undefined
										}
									>
										<td>
											<button
												type="button"
												className={s.rowBtn}
												onClick={() => setLine(row)}
											>
												{lineLabel(row.line)}
											</button>
										</td>
										{st.actual_periods.map((p) => (
											<td key={p} className={s.actual}>
												{tableCell(row.line, row.actual[p])}
											</td>
										))}
										{st.periods.map((p, i) => (
											<td key={p} className={i === 0 ? s.cut : undefined}>
												{tableCell(row.line, row.forecast[p])}
											</td>
										))}
										<td>
											{row.total === null
												? ''
												: tableCell(row.line, row.total)}
										</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
					<p className={w.small}>
						Grey: closed months (actuals, never changed). The dashed line is the actuals
						cutoff.
					</p>
				</Card>
			) : null}
			{line && st ? (
				<Dialog
					title={lineLabel(line.line)}
					sub="Financial line inspector"
					onClose={() => setLine(null)}
					side
				>
					<Section title="Calculation">
						<p className={w.muted}>
							{FORMULA[line.line] ??
								'Sum or roll-forward of the lines above it (engine).'}
						</p>
					</Section>
					<Section title="End of the horizon and trend">
						<p className={w.muted}>
							{line.kind === 'flow'
								? `Forward total ${cell(line.line, line.total, money)}`
								: `At ${month(st.periods[st.periods.length - 1])}: ${cell(line.line, line.forecast[st.periods[st.periods.length - 1]], money)}`}
						</p>
						<ul className={s.evidence}>
							{st.periods.map((p) => (
								<li key={p}>
									{month(p)}: {cell(line.line, line.forecast[p], money)}
								</li>
							))}
						</ul>
					</Section>
					<Section title="Evidence">
						<p className={s.mono}>
							Engine {st.engine_version} · input fingerprint {st.input_hash} · actuals
							to {month(st.cutoff)}
						</p>
					</Section>
				</Dialog>
			) : null}
		</div>
	);
}

function cell(line: string, v: number | null | undefined, money: Money) {
	if (v === null || v === undefined) return '—';
	if (isRatioLine(line)) return pct(v);
	if (isFteLine(line)) return num(v, 1);
	return fmtMoney(v, money);
}

type Passport = {
	label: string;
	status: string;
	sections: {
		methodology: { engine: string; form: string | null; horizon: number };
		backtesting: {
			rolling: Record<string, number | null>;
			holdout: Record<string, number | null>;
		};
		benchmarking: {
			models: {
				id: number;
				version: string;
				engine: string;
				baseline: boolean;
				wape: number | null;
				bias: number | null;
				coverage80: number | null;
				status: string;
			}[];
		};
		limitations: string[];
		data: {
			periods: number;
			first: string;
			last: string;
			data_version: string;
			quality_status: string;
		};
	};
};

function Passport({ mv }: { mv: number }) {
	const v = useFpa<Passport>(`/fpa/planning/forecast/passport/${mv}`);
	if (v.error) return <Problem error={v.error} />;
	if (!v.data) return <Loading />;
	const p = v.data.sections;
	return (
		<div className={s.frame}>
			<p className={w.muted}>
				<b>{v.data.label}</b> · {v.data.status} · {p.methodology.engine} · horizon{' '}
				{p.methodology.horizon} months · trained on {p.data.periods} months ({p.data.first}{' '}
				to {p.data.last}), data {p.data.data_version}, quality {p.data.quality_status}.
			</p>
			<div className={s.scroll}>
				<table className={s.table}>
					<thead>
						<tr>
							<th>Candidate</th>
							<th>Engine</th>
							<th>Rolling WAPE</th>
							<th>Bias</th>
							<th>80% coverage</th>
							<th>Status</th>
						</tr>
					</thead>
					<tbody>
						{p.benchmarking.models.map((x) => (
							<tr key={x.id}>
								<td>
									{x.version}
									{x.baseline ? ' (baseline)' : ''}
								</td>
								<td className={s.dim}>{x.engine}</td>
								<td>{pct(x.wape, 1, true)}</td>
								<td>{pct(x.bias, 1, true)}</td>
								<td>{pct(x.coverage80, 0, true)}</td>
								<td>
									<Status value={x.status} />
								</td>
							</tr>
						))}
					</tbody>
				</table>
			</div>
			<ul className={s.evidence}>
				{p.limitations.map((l) => (
					<li key={l}>{l}</li>
				))}
			</ul>
		</div>
	);
}

/** A statement table cell: money in thousands (the header says "€k"), ratios in %, FTE with one decimal (audit P11). */
function tableCell(line: string, v: number | null | undefined) {
	if (v === null || v === undefined) return '—';
	if (isRatioLine(line)) return pct(v);
	if (isFteLine(line)) return num(v, 1);
	return moneyK(v);
}
