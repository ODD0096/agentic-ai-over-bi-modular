'use client';

/* Planning → Drivers (spec v2.0 D2.5): one tab with the register of business assumptions and the impact test
   (Driver Library + Driver Impact merged, D05). Test a value from a month and see Current / Adjusted / Difference in
   the P&L, balance sheet and cash per month; record it in the working version with the old value, the new value, the
   reason and your name. A released outlook is never edited: recording starts a new draft. */

import { useState } from 'react';
import w from '@components/work/work.module.css';
import { FpaError, post } from '@components/fpa/api';
import s from '../fpa.module.css';
import { lineLabel, money as fmtMoney, month, num, type Money } from '@components/fpa/format';
import type { Context, Driver, Preview, Tile } from '@components/fpa/types';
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
} from '@components/fpa/ui';

type View = {
	plan: { id: string; name: string; status: string } | null;
	sections: Record<string, Driver[]>;
	changes: {
		id: number;
		driver_id: string;
		entity_id: string;
		period_from: string;
		old_value: number | null;
		new_value: number;
		reason: string;
		actor: string;
		recorded_at: string;
		impact: { ebitda_fy_delta?: number };
	}[];
	tiles: Tile[];
};

const SECTION: Record<string, string> = {
	revenue: 'Revenue & operations',
	operations: 'Revenue & operations',
	cost_inflation: 'Cost & inflation',
	working_capital: 'Working capital policy',
	capital_financing: 'Capital & financing',
	workforce: 'Workforce',
};

export function DriversTab({ ctx, money }: { ctx: Context; money: Money }) {
	const v = useFpa<View>('/fpa/planning/drivers');
	const [sel, setSel] = useState<Driver | null>(null);
	const [val, setVal] = useState('');
	const [from, setFrom] = useState('');
	const [pv, setPv] = useState<Preview | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const [record, setRecord] = useState(false);
	if (v.error) return <Problem error={v.error} />;
	if (!v.data) return <Loading />;
	const d = v.data;
	const periods = pv?.periods ?? [];
	const canRecord = ctx.scope.permissions.includes('fpa:driver:record');
	const test = async () => {
		if (!sel) return;
		setErr(null);
		try {
			setPv(
				await post<Preview>('/fpa/drivers/test', {
					driver_id: sel.driver_id,
					entity_id: sel.entity_id === '*' ? null : sel.entity_id,
					period_from: from || sel.effective_from,
					value: Number(val),
				}),
			);
		} catch (e) {
			setErr(e instanceof FpaError ? e.message : String(e));
		}
	};
	return (
		<div className={s.frame}>
			<KpiStrip tiles={d.tiles} money={money} />
			<div className={s.split}>
				<Card title={`Driver register · ${d.plan?.name ?? ''}`}>
					{Object.entries(d.sections).map(([sec, list]) => (
						<div key={sec} className={s.section}>
							<h3 className={s.sectionTitle}>{SECTION[sec] ?? sec}</h3>
							<div className={s.scroll}>
								<table className={s.table}>
									<thead>
										<tr>
											<th>Driver</th>
											<th>Entity</th>
											<th>Value</th>
											<th>Unit</th>
											<th>From</th>
											<th>Range</th>
											<th>Owner</th>
											<th>Source</th>
										</tr>
									</thead>
									<tbody>
										{list.map((x) => (
											<tr key={`${x.driver_id}${x.entity_id}`}>
												<td>
													<button
														type="button"
														className={s.rowBtn}
														onClick={() => {
															setSel(x);
															setVal(String(x.current ?? ''));
															setFrom(x.effective_from ?? '');
															setPv(null);
														}}
													>
														{x.name}
													</button>
												</td>
												<td className={s.dim}>
													{x.entity_id === '*'
														? 'All'
														: (ctx.entities.find(
																(e) => e.id === x.entity_id,
															)?.name ?? x.entity_id)}
												</td>
												<td>{num(x.current, 2)}</td>
												<td className={s.dim}>{x.unit}</td>
												<td className={s.dim}>
													{x.effective_from
														? month(x.effective_from)
														: '—'}
												</td>
												<td className={s.dim}>
													{x.min_value ?? '—'} – {x.max_value ?? '—'}
												</td>
												<td className={s.dim}>{x.owner_role ?? '—'}</td>
												<td className={s.dim}>{x.source ?? '—'}</td>
											</tr>
										))}
									</tbody>
								</table>
							</div>
						</div>
					))}
				</Card>
				<Card title="Test a value">
					{!sel ? (
						<p className={w.muted}>Choose a driver in the register.</p>
					) : (
						<div className={s.controls}>
							<p className={w.muted}>
								<b>{sel.name}</b> ({sel.unit}) · now {num(sel.current, 2)} ·
								exposure: {sel.exposure ?? '—'}
							</p>
							<label className={s.field}>
								<span>Test value</span>
								<input
									className={w.input}
									value={val}
									onChange={(e) => setVal(e.target.value)}
									inputMode="decimal"
								/>
							</label>
							<label className={s.field}>
								<span>Effective month (YYYY-MM, after the cutoff)</span>
								<input
									className={w.input}
									value={from}
									onChange={(e) => setFrom(e.target.value)}
								/>
							</label>
							{sel.engine_linked === false ? (
								<p className={w.small} role="note">
									This driver is in the register, but the planning engine does not
									read it yet, so its impact cannot be tested here.
								</p>
							) : null}
							{err ? <p className={w.error}>{err}</p> : null}
							<div className={w.row}>
								<button
									type="button"
									className={s.ink}
									onClick={test}
									disabled={
										sel.engine_linked === false ||
										!Number.isFinite(Number(val)) ||
										val === ''
									}
								>
									Test value
								</button>
								<button
									type="button"
									className={w.ghost}
									onClick={() => {
										setPv(null);
										setVal(String(sel.current ?? ''));
									}}
								>
									Reset
								</button>
								<button
									type="button"
									className={w.ghost}
									disabled={!pv || !canRecord}
									onClick={() => setRecord(true)}
								>
									Record change
								</button>
							</div>
							{pv ? (
								<>
									<div className={s.context}>
										<Status
											value={
												pv.feasible
													? 'Within constraints'
													: 'Breaches a constraint'
											}
										/>
										{pv.dependency_path[0] ? (
											<span className={w.small}>
												Affects:{' '}
												{pv.dependency_path[0].affected_lines
													.slice(0, 6)
													.map(lineLabel)
													.join(', ')}
											</span>
										) : null}
									</div>
									<div className={s.scroll}>
										<table className={s.table}>
											<thead>
												<tr>
													<th>Line</th>
													<th>Current plan</th>
													<th>Adjusted plan</th>
													<th>Difference</th>
												</tr>
											</thead>
											<tbody>
												{(
													[
														'revenue',
														'ebitda',
														'net_profit',
														'ar',
														'closing_cash',
													] as const
												).map((l) => {
													const fy = (
														x:
															| Record<string, number | null>
															| undefined,
													) =>
														['ar', 'closing_cash'].includes(l)
															? (x?.[periods[periods.length - 1]] ??
																null)
															: periods.reduce(
																	(a, p) => a + (x?.[p] ?? 0),
																	0,
																);
													const a = fy(pv.baseline.group[l]);
													const b = fy(pv.adjusted.group[l]);
													return (
														<tr key={l}>
															<td>
																{lineLabel(l)}
																{['ar', 'closing_cash'].includes(l)
																	? ' (end)'
																	: ' (horizon)'}
															</td>
															<td>{fmtMoney(a, money)}</td>
															<td>{fmtMoney(b, money)}</td>
															<td
																className={
																	(b ?? 0) - (a ?? 0) >= 0
																		? s.good
																		: s.bad
																}
															>
																{fmtMoney(
																	(b ?? 0) - (a ?? 0),
																	money,
																	{ sign: true },
																)}
															</td>
														</tr>
													);
												})}
											</tbody>
										</table>
									</div>
									<details>
										<summary className={w.small}>
											Impact per month (EBITDA, closing cash)
										</summary>
										<div className={s.scroll}>
											<table className={s.table}>
												<thead>
													<tr>
														<th>Line</th>
														{periods.map((p) => (
															<th key={p}>{month(p)}</th>
														))}
													</tr>
												</thead>
												<tbody>
													{(['ebitda', 'closing_cash'] as const).map(
														(l) => (
															<tr key={l}>
																<td>{lineLabel(l)} Δ</td>
																{periods.map((p) => (
																	<td key={p}>
																		{fmtMoney(
																			pv.delta.group[l]?.[
																				p
																			] ?? null,
																			money,
																			{ sign: true },
																		)}
																	</td>
																))}
															</tr>
														),
													)}
												</tbody>
											</table>
										</div>
									</details>
								</>
							) : null}
						</div>
					)}
				</Card>
			</div>
			<Card title="Recorded changes">
				<ul className={w.list}>
					{d.changes.map((c) => (
						<li key={c.id} className={w.listRow}>
							<span>
								{c.driver_id} ({c.entity_id === '*' ? 'all' : c.entity_id}) from{' '}
								{month(c.period_from)}: {num(c.old_value, 2)} →{' '}
								{num(c.new_value, 2)} — {c.reason}
							</span>
							<span className={w.small}>
								{c.actor} · EBITDA{' '}
								{fmtMoney(c.impact?.ebitda_fy_delta ?? null, money, { sign: true })}
							</span>
						</li>
					))}
					{!d.changes.length ? (
						<li className={w.muted}>No change recorded in this version.</li>
					) : null}
				</ul>
			</Card>
			{record && sel && pv ? (
				<RecordDialog
					driver={sel}
					value={Number(val)}
					from={from || sel.effective_from || ''}
					baseHash={pv.base_hash}
					onClose={() => setRecord(false)}
					onDone={() => {
						setRecord(false);
						setPv(null);
						v.reload();
					}}
				/>
			) : null}
		</div>
	);
}

function RecordDialog({
	driver,
	value,
	from,
	baseHash,
	onClose,
	onDone,
}: {
	driver: Driver;
	value: number;
	from: string;
	baseHash: string;
	onClose: () => void;
	onDone: () => void;
}) {
	const [reason, setReason] = useState('');
	const [err, setErr] = useState<string | null>(null);
	return (
		<Dialog
			title={`Record driver change · ${driver.name}`}
			sub={`${num(driver.current, 2)} → ${num(value, 2)} ${driver.unit} from ${from ? month(from) : '—'}`}
			onClose={onClose}
		>
			<Section title="Where it is recorded">
				<p className={w.muted}>
					In the working draft forecast version, with the old and new value, your reason
					and your name. The released outlook stays as it is.
				</p>
			</Section>
			<ReasonField value={reason} onChange={setReason} />
			{err ? <p className={w.error}>{err}</p> : null}
			<button
				type="button"
				className={w.primary}
				disabled={reason.trim().length < 10}
				onClick={async () => {
					try {
						await post('/fpa/drivers/record', {
							driver_id: driver.driver_id,
							entity_id: driver.entity_id,
							period_from: from,
							value,
							reason,
							expected_base_hash: baseHash,
						});
						onDone();
					} catch (e) {
						setErr(e instanceof FpaError ? e.message : String(e));
					}
				}}
			>
				Record change
			</button>
		</Dialog>
	);
}
