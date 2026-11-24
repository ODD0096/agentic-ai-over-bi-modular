'use client';

/* Admin → Data operations → Close: period-close readiness (owner, 20 Nov 2026, the first gap of the review). For a month,
   per legal entity and close feed: loaded (the warehouse holds the entity's actuals) and reconciled (source and
   warehouse agree on rows and sums, read now). A person certifies an entity's month with a reason, only when every feed
   is ready; when the figures change afterwards the month shows as changed since certified. Every certify and revoke is
   kept (`GET/POST /api/data-operations/close`). */

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Dialog } from '@/components/fpa/ui';
import { DotOrText } from '@/components/home/DotNumber';
import { api } from '@/lib/predict/api';
import s from './dataOperations.module.css';

type Cell = {
	feed: string;
	label: string;
	group_level: boolean;
	loaded: boolean;
	reconciled: boolean;
	source_rows: number;
	warehouse_rows: number;
	source_sum: string;
	warehouse_sum: string;
};
type FinanceCheck = {
	id: string;
	label: string;
	how: string;
	status: 'passed' | 'failed' | 'not applicable';
	why?: string;
	tolerance_usd_m: number;
	compared?: number;
	exception_count?: number;
	exceptions: { record: string; account: string | null; expected: string; found: string }[];
};
type Entry = {
	action: 'certify' | 'revoke';
	reason: string;
	by: string;
	at: string;
	fingerprint: string;
};
type Entity = {
	entity_id: string;
	entity_name: string;
	state: 'certified' | 'ready to certify' | 'not ready' | 'changed since certified';
	ready: boolean;
	feeds: Cell[];
	checks: FinanceCheck[];
	fingerprint: string;
	certification: Entry | null;
	history: Entry[];
};
type Readiness = {
	period: string;
	periods: string[];
	feeds: { id: string; label: string; db: string }[];
	tolerance_usd_m: number;
	entities: Entity[];
};

const monthName = (iso: string) =>
	new Date(`${iso.slice(0, 10)}T00:00:00`).toLocaleDateString('en-GB', {
		month: 'long',
		year: 'numeric',
	});
const when = (iso: string) =>
	new Date(iso).toLocaleString('en-GB', {
		day: 'numeric',
		month: 'short',
		hour: '2-digit',
		minute: '2-digit',
	});
const TONE: Record<Entity['state'], string> = {
	certified: 'ok',
	'ready to certify': 'warn',
	'not ready': '',
	'changed since certified': 'bad',
};
const RULE =
	'Loaded: the warehouse holds the entity’s actuals for the month. Reconciled: the source system and the warehouse have the same rows and sums for it, read now. Finance checks: the ledger’s own controls, within the tolerance. A month is certified by a person, with a reason, only when every feed is loaded and reconciled and no finance check fails; if the figures change afterwards it shows as changed since certified.';

const rows = (n: number) => `${n.toLocaleString('en-GB')} ${n === 1 ? 'row' : 'rows'}`;

function CellView({ c }: { c: Cell }) {
	const why = !c.loaded
		? c.warehouse_rows
			? 'no actuals for this month yet (plan only)'
			: c.source_rows
				? `in the source (${rows(c.source_rows)}), not in the warehouse`
				: 'nothing for this month yet'
		: !c.reconciled
			? `source ${rows(c.source_rows)} / ${c.source_sum}, warehouse ${rows(c.warehouse_rows)} / ${c.warehouse_sum}`
			: `${rows(c.warehouse_rows)} · sum ${Number(c.warehouse_sum).toLocaleString('en-GB', { maximumFractionDigits: 2 })}`;
	return (
		<td title={why}>
			<span className={`${s.chip} ${c.reconciled ? s.ok : c.loaded ? s.bad : ''}`}>
				{c.reconciled ? 'Reconciled' : c.loaded ? 'Differs' : 'Not loaded'}
			</span>
			<div className={s.muted}>{why}</div>
		</td>
	);
}

export function Close() {
	const qc = useQueryClient();
	const [period, setPeriod] = useState<string | null>(null);
	const [act, setAct] = useState<{ e: Entity; action: 'certify' | 'revoke' } | null>(null);
	const [checksOf, setChecksOf] = useState<Entity | null>(null);
	const [reason, setReason] = useState('');
	const [busy, setBusy] = useState(false);
	const [err, setErr] = useState<string | null>(null);
	const q = useQuery({
		queryKey: ['dops-close', period],
		queryFn: () =>
			api<Readiness>(
				`/api/data-operations/close${period ? `?period=${period.slice(0, 7)}` : ''}`,
			),
	});
	const r = q.data;
	const count = (st: Entity['state']) => r?.entities.filter((e) => e.state === st).length ?? 0;
	const submit = async () => {
		if (!act || !r) return;
		setBusy(true);
		setErr(null);
		try {
			const next = await api<Readiness>(
				`/api/data-operations/close/${act.e.entity_id}/${r.period.slice(0, 7)}/${act.action}`,
				{ method: 'POST', body: { reason } },
			);
			qc.setQueryData(['dops-close', period], next);
			setAct(null);
			setReason('');
		} catch (e) {
			setErr((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	if (q.isError) return <p className={s.msgBad}>{(q.error as Error).message}</p>;
	if (!r) return <p className={s.empty}>Reading the close…</p>;
	const history = r.entities
		.flatMap((e) => e.history.map((h) => ({ ...h, entity: e.entity_name })))
		.sort((a, b) => b.at.localeCompare(a.at));
	return (
		<>
			<div className={s.filters} role="group" aria-label="Month">
				{[...r.periods].reverse().map((p) => (
					<button
						key={p}
						type="button"
						aria-pressed={p === r.period}
						className={`${s.pill} ${p === r.period ? s.pillOn : ''}`}
						onClick={() => setPeriod(p)}
					>
						{monthName(p)}
					</button>
				))}
			</div>
			<section className={s.kpis} aria-label={`Close of ${monthName(r.period)}`}>
				{(
					[
						['Entities', r.entities.length, monthName(r.period)],
						['Certified', count('certified'), 'by a person, with a reason'],
						[
							'Ready to certify',
							count('ready to certify'),
							'every feed loaded and reconciled',
						],
						['Not ready', count('not ready'), 'a feed not loaded or not reconciled'],
						[
							'Changed since certified',
							count('changed since certified'),
							'figures moved after sign-off',
						],
					] as const
				).map(([l, v, sub]) => (
					<div key={l} className={s.kpi}>
						<span className={s.kpiLabel}>{l}</span>
						<span className={s.kpiValue}>
							<DotOrText value={v} size={26} />
						</span>
						<span className={s.kpiSub}>{sub}</span>
					</div>
				))}
			</section>
			<div className={s.grid}>
				<section className={`${s.card} ${s.span3}`}>
					<div className={s.cardHead}>
						<h2 className={s.cardTitle}>Close of {monthName(r.period)}</h2>
					</div>
					<p className={s.cardSub}>{RULE}</p>
					{r.feeds.length ? (
						<div className={s.tableWrap}>
							<table className={s.table}>
								<thead>
									<tr>
										<th>Entity</th>
										{r.feeds.map((f) => (
											<th key={f.id}>{f.label}</th>
										))}
										<th>Finance checks</th>
										<th>State</th>
										<th />
									</tr>
								</thead>
								<tbody>
									{r.entities.map((e) => (
										<tr key={e.entity_id}>
											<td>{e.entity_name}</td>
											{e.feeds.map((c) => (
												<CellView key={c.feed} c={c} />
											))}
											<td>
												{e.checks.length ? (
													<button
														type="button"
														className={`${s.chip} ${e.checks.some((x) => x.status === 'failed') ? s.bad : s.ok}`}
														style={{
															border: 0,
															cursor: 'pointer',
															font: 'inherit',
														}}
														onClick={() => setChecksOf(e)}
													>
														{e.checks.some((x) => x.status === 'failed')
															? `${e.checks.filter((x) => x.status === 'failed').length} failed`
															: `${e.checks.filter((x) => x.status === 'passed').length} of ${e.checks.filter((x) => x.status !== 'not applicable').length} passed`}
													</button>
												) : (
													<span className={s.chip}>Not run</span>
												)}
												<div className={s.muted}>
													{e.checks.length
														? 'open for each check and its records'
														: 'run once every feed is loaded'}
												</div>
											</td>
											<td>
												<span
													className={`${s.chip} ${TONE[e.state] ? s[TONE[e.state]] : ''}`}
												>
													{e.state.charAt(0).toUpperCase() +
														e.state.slice(1)}
												</span>
												{e.certification && (
													<div className={s.muted}>
														{e.certification.by} ·{' '}
														{when(e.certification.at)}
													</div>
												)}
											</td>
											<td>
												{e.certification ? (
													<button
														type="button"
														className={s.secondary}
														onClick={() =>
															setAct({ e, action: 'revoke' })
														}
													>
														Revoke
													</button>
												) : (
													<button
														type="button"
														className={s.primary}
														disabled={!e.ready}
														onClick={() =>
															setAct({ e, action: 'certify' })
														}
													>
														Certify
													</button>
												)}
												{e.state === 'changed since certified' && (
													<button
														type="button"
														className={s.primary}
														style={{ marginTop: 6 }}
														onClick={() =>
															setAct({ e, action: 'certify' })
														}
														disabled={!e.ready}
													>
														Certify again
													</button>
												)}
											</td>
										</tr>
									))}
								</tbody>
							</table>
						</div>
					) : (
						<p className={s.empty}>
							No close feeds are declared for this organisation yet.
						</p>
					)}
				</section>
				<section className={`${s.card} ${s.span3}`}>
					<h2 className={s.cardTitle}>Certifications of {monthName(r.period)}</h2>
					{history.length ? (
						<div className={s.list}>
							{history.map((h, i) => (
								<div key={i} className={s.row}>
									<span className={s.rowMain}>
										<span className={s.rowTitle}>
											{h.entity} ·{' '}
											{h.action === 'certify'
												? 'certified'
												: 'certification revoked'}
										</span>
										<span className={s.rowSub}>
											{h.by} · {when(h.at)} · “{h.reason}” · figures{' '}
											{h.fingerprint}
										</span>
									</span>
								</div>
							))}
						</div>
					) : (
						<p className={s.empty}>
							Nobody has certified or revoked anything for this month.
						</p>
					)}
				</section>
			</div>
			{checksOf && (
				<Dialog
					side
					title={`Finance checks · ${checksOf.entity_name}, ${monthName(r.period)}`}
					sub={`Tolerance USD ${(r.tolerance_usd_m * 1_000_000).toLocaleString('en-GB')} (${r.tolerance_usd_m} USD m)`}
					onClose={() => setChecksOf(null)}
				>
					<div className={s.list} style={{ maxHeight: 'none' }}>
						{checksOf.checks.map((c) => (
							<div key={c.id} className={s.row} style={{ alignItems: 'flex-start' }}>
								<span className={s.rowMain}>
									<span className={s.rowTitle}>{c.label}</span>
									<span className={s.rowSub}>
										{c.how}
										{c.compared ? ` · ${c.compared} accounts compared` : ''}
									</span>
									{c.why && <span className={s.rowSub}>Why not: {c.why}</span>}
									{c.exceptions.length > 0 && (
										<div className={s.tableWrap} style={{ marginTop: 8 }}>
											<table className={s.table}>
												<thead>
													<tr>
														<th>Record</th>
														<th>Account</th>
														<th className={s.num}>Expected</th>
														<th className={s.num}>Found</th>
													</tr>
												</thead>
												<tbody>
													{c.exceptions.map((x, i) => (
														<tr key={i}>
															<td>{x.record}</td>
															<td>{x.account ?? '—'}</td>
															<td className={s.num}>{x.expected}</td>
															<td className={s.num}>{x.found}</td>
														</tr>
													))}
												</tbody>
											</table>
										</div>
									)}
								</span>
								<span
									className={`${s.chip} ${c.status === 'passed' ? s.ok : c.status === 'failed' ? s.bad : ''}`}
								>
									{c.status === 'passed'
										? 'Passed'
										: c.status === 'failed'
											? `${c.exception_count} exceptions`
											: 'Not applicable'}
								</span>
							</div>
						))}
					</div>
				</Dialog>
			)}
			{act && (
				<Dialog
					title={`${act.action === 'certify' ? 'Certify' : 'Revoke'} ${act.e.entity_name}, ${monthName(r.period)}`}
					sub={
						act.action === 'certify'
							? 'Every feed is loaded and reconciled and no finance check fails. Your name, the reason and the figures you certify are kept.'
							: 'The month is no longer certified. Your name and the reason are kept.'
					}
					onClose={() => setAct(null)}
				>
					<div className={s.detail}>
						<label className={s.field}>
							Reason
							<input
								value={reason}
								onChange={(e) => setReason(e.target.value)}
								placeholder={
									act.action === 'certify'
										? 'e.g. GL, capex and production reviewed against the ERP close'
										: 'e.g. a late journal changes the October GL'
								}
							/>
						</label>
						{err && <p className={s.msgBad}>{err}</p>}
						<div className={s.actions}>
							<button
								type="button"
								className={s.primary}
								disabled={busy || reason.trim().length < 8}
								onClick={submit}
							>
								{act.action === 'certify' ? 'Certify' : 'Revoke'}
							</button>
							<button
								type="button"
								className={s.secondary}
								onClick={() => setAct(null)}
							>
								Cancel
							</button>
						</div>
					</div>
				</Dialog>
			)}
		</>
	);
}
