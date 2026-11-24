'use client';

/* The three statements' monthly breakdown (owner, 18 Nov 2026, from the reference): a tab per statement, the chosen
   line as a chart (actual in the closed months, the latest estimate after them, the budget dashed), the lines to pick
   with their year-end gap against the budget, and the month-by-month table of actual or forecast, budget and
   variance. The gap's words say its direction against the budget, its colour whether that is good news. Every figure is a row of the dashboard's `stmt_months` tile; a variance or a year-end total is the
   arithmetic stated on its face. The AI Insights and recommendations sit below it (AnalyseModal, wide). */

import { useMemo, useState } from 'react';
import { fmt, LineChart, monthYear, type Row } from './charts';
import styles from './packs.module.css';

const num = (v: unknown) => (v === null || v === undefined || v === '' ? null : Number(v));

/** A line's year-end figure: the sum of its months for a flow, December for a balance. */
const yearEnd = (rows: Row[], key: 'actual' | 'le' | 'budget', balance: boolean) => {
	const vals = rows.map((r) => num(r[key]));
	if (balance) return vals[vals.length - 1] ?? null;
	return vals.some((v) => v !== null) ? vals.reduce<number>((a, v) => a + (v ?? 0), 0) : null;
};

export function StatementsWorkspace({ rows, focus }: { rows: Row[]; focus?: string }) {
	const statements = useMemo(() => [...new Set(rows.map((r) => String(r.statement)))], [rows]);
	const [st, setSt] = useState(focus && statements.includes(focus) ? focus : statements[0]);
	const of = rows.filter((r) => String(r.statement) === st);
	const lines = [...new Set(of.map((r) => String(r.line)))];
	const [picked, setPicked] = useState<string | null>(null);
	const line = picked && lines.includes(picked) ? picked : lines[0];
	const months = [...new Set(of.map((r) => String(r.month)))].sort();
	const balance = st === 'Balance sheet' || st.startsWith('Working capital');
	// the last closed month: the last month with an actual
	const closed = months
		.filter((m) => of.some((r) => String(r.month) === m && num(r.actual) !== null))
		.pop();
	const byLine = (l: string) =>
		months.map(
			(m) => of.find((r) => String(r.line) === l && String(r.month) === m) ?? ({} as Row),
		);
	const gapOf = (l: string) => {
		const lr = byLine(l);
		// the year as it will land: actuals for the closed months, the latest estimate after them
		const landed = lr.map((r) => (num(r.actual) !== null ? num(r.actual) : num(r.le)));
		const land = balance
			? (landed[landed.length - 1] ?? null)
			: landed.reduce<number>((a, v) => a + (v ?? 0), 0);
		const bud = yearEnd(lr, 'budget', balance);
		return { land, bud, gap: land !== null && bud !== null ? land - bud : null };
	};
	const chartRows: Row[] = byLine(line).flatMap((r) => [
		...(num(r.actual) !== null ? [{ x: r.month, series: 'Actual', value: r.actual }] : []),
		// the forecast (latest estimate) on every month, always visible (owner, 19 Nov 2026)
		...(num(r.le) !== null ? [{ x: r.month, series: 'Forecast', value: r.le }] : []),
		...(num(r.budget) !== null ? [{ x: r.month, series: 'Budget', value: r.budget }] : []),
	]);
	const g = gapOf(line);
	const better = (l: string) => !/^(Receivables|Inventory|Net working capital)$/.test(l);
	const chip = (gap: number | null, l: string) => {
		if (gap === null) return <span className={styles.gapChip}>—</span>;
		const good = better(l) ? gap > 0 : gap < 0;
		return (
			<span
				className={`${styles.gapChip} ${Math.abs(gap) < 0.5 ? styles.gapOn : good ? styles.gapGood : styles.gapBad}`}
			>
				{Math.abs(gap) < 0.5
					? 'On budget'
					: `${gap > 0 ? 'Above budget +' : 'Below budget −'}${fmt(Math.abs(gap), 'number')}`}
			</span>
		);
	};
	return (
		<div className={styles.sw}>
			<div className={styles.swTabs} role="tablist" aria-label="Statement">
				{statements.map((s) => (
					<button
						key={s}
						type="button"
						role="tab"
						aria-selected={s === st}
						className={s === st ? styles.swTabOn : styles.swTab}
						onClick={() => {
							setSt(s);
							setPicked(null);
						}}
					>
						{s}
					</button>
				))}
			</div>
			<div className={styles.swTop}>
				<section className={styles.swChart} aria-label={`${line} by month`}>
					<div className={styles.swChartHead}>
						<b>{line} · USD m</b>
						<span>Year end vs budget {chip(g.gap, line)}</span>
					</div>
					<LineChart rows={chartRows} f="number" dashed={['Budget', 'Forecast']} />
					<p className={styles.swNote}>
						Actuals through {closed ? monthYear(closed) : '—'}; after that the latest
						estimate. Year end = {balance ? 'December' : 'the sum of the months'}.
					</p>
				</section>
				<section className={styles.swLines} aria-label="Statement lines">
					<b>Select a statement line</b>
					{lines.map((l) => (
						<button
							key={l}
							type="button"
							aria-pressed={l === line}
							className={l === line ? styles.swLineOn : styles.swLine}
							onClick={() => setPicked(l)}
						>
							<span>{l}</span>
							{chip(gapOf(l).gap, l)}
						</button>
					))}
				</section>
			</div>
			<div className={styles.swTableWrap}>
				<table className={styles.swTable}>
					<thead>
						<tr>
							<th>USD m</th>
							<th />
							{months.map((m) => (
								<th
									key={m}
									className={
										closed && m <= closed ? styles.swActualCol : undefined
									}
								>
									{monthYear(m)}
									<small>{closed && m <= closed ? 'Actual' : 'Forecast'}</small>
								</th>
							))}
							<th>Year end vs budget</th>
						</tr>
					</thead>
					<tbody>
						{lines.map((l) => {
							const lr = byLine(l);
							const gl = gapOf(l);
							return ['Actual / forecast', 'Budget', 'Variance'].map((k, i) => (
								<tr
									key={`${l}-${k}`}
									className={l === line ? styles.swRowOn : undefined}
								>
									{i === 0 ? (
										<th rowSpan={3} scope="rowgroup">
											<button
												type="button"
												className={styles.swLineTag}
												onClick={() => setPicked(l)}
											>
												{l}
											</button>
										</th>
									) : null}
									<td className={styles.swKind}>{k}</td>
									{lr.map((r, j) => {
										const a = num(r.actual) ?? num(r.le);
										const b = num(r.budget);
										const v =
											k === 'Budget'
												? b
												: k === 'Variance'
													? a !== null && b !== null
														? a - b
														: null
													: a;
										const good = v !== null && (better(l) ? v > 0 : v < 0);
										return (
											<td
												key={j}
												className={`${closed && months[j]! <= closed ? styles.swActualCol : ''} ${k === 'Variance' && v !== null && Math.abs(v) >= 0.5 ? (good ? styles.good : styles.bad) : ''}`}
											>
												{v === null
													? '—'
													: `${k === 'Variance' && v > 0 ? '+' : ''}${fmt(v, 'number')}`}
											</td>
										);
									})}
									{i === 0 ? (
										<td rowSpan={3} className={styles.swEnd}>
											{chip(gl.gap, l)}
											<small>
												FY {fmt(gl.land, 'number')} vs{' '}
												{fmt(gl.bud, 'number')}
											</small>
										</td>
									) : null}
								</tr>
							));
						})}
					</tbody>
				</table>
			</div>
		</div>
	);
}
