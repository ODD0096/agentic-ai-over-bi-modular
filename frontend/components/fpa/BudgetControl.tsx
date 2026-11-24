'use client';

/* Dashboard 02 — Budget Control (spec v2.0 D3, W03; FIN-04): how much budget is still available after booked actuals
   and open commitments. Every figure is the API's (GET /fpa/control): the four tiles, the position per budget code,
   the top exceptions, the PR → PO → goods receipt → invoice lineage and the transfer requests. Commitments are budget,
   not cash; whether an open requisition reserves budget is the organisation's policy, shown on the face. A transfer
   is previewed (before/after of both codes) and then requested; it is decided in a W03 workspace, never posted to the
   ERP from here. */

import Link from 'next/link';
import { useMemo, useRef, useState } from 'react';
import w from '@/components/work/work.module.css';
import { DashboardFrame } from './DashboardFrame';
import { PageShell, useEmbedded } from './embed';
import { FpaError, actionKey, post } from './api';
import s from './fpa.module.css';
import { money as fmtMoney, kUnit, moneyK, month, pct, type Money } from './format';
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

type Policy = {
	pr_reserves_budget: boolean;
	near_exhausted_pct: number;
	elapsed_share: number | null;
	underused_pct_of_elapsed: number;
};

type PosRow = {
	budget_code: string;
	approved: number;
	approved_transfers: number;
	budget: number;
	booked_actuals: number;
	open_po: number;
	open_pr: number;
	open_pr_reserved: number;
	open_commitments: number;
	consumed: number;
	available: number;
	utilisation_pct: number | null;
	status: string;
	description: string | null;
	cost_center_id: string | null;
	cost_center: string | null;
	bu_id: string | null;
	bu_name: string | null;
	account_id: string | null;
};

type Totals = Omit<
	PosRow,
	| 'budget_code'
	| 'status'
	| 'description'
	| 'cost_center_id'
	| 'cost_center'
	| 'bu_id'
	| 'bu_name'
	| 'account_id'
> & {
	status_counts: Record<string, number>;
};

type Exception = {
	budget_code: string;
	status: string;
	exception_amount: number;
	available: number | null;
	budget: number | null;
	consumed: number | null;
	utilisation_pct: number | null;
};

type CommitmentException = {
	kind: string;
	message: string;
	amount: number | null;
	budget_code: string | null;
	po_id: string | null;
	po_line_no: string | null;
	invoice_id: string | null;
	gr_id: string | null;
};

type PoLine = {
	po_id: string;
	po_line_no: string;
	budget_code: string;
	supplier_name: string | null;
	source_status: string;
	po_amount: number;
	received: number;
	invoiced: number;
	open_commitment: number;
	released: number;
	status: string;
	flags: string[];
	exceptions: string[];
	lineage: {
		pr: { pr_id: string; pr_line_no: string; amount: number; status: string } | null;
		gr: {
			gr_id: string;
			amount: number;
			reversed: number;
			net: number;
			reversed_by: string[];
		}[];
		invoices: {
			invoice_id: string;
			amount: number;
			status: string;
			counted: boolean;
			gl_journal_id: string | null;
			rows: number;
		}[];
	};
};

type Transfer = {
	id: string;
	source_code: string;
	dest_code: string;
	amount: number;
	reason: string;
	state: string;
	requested_by: string;
	requested_by_name?: string | null;
	requested_at: string;
	decided_by: string | null;
	decided_at: string | null;
};

type ControlView = {
	fiscal_year: number;
	cutoff: string | null;
	plan: { id: string; name: string; status: string } | null;
	policy: Policy | null;
	needs: string | null;
	tiles: Tile[];
	rows: PosRow[];
	totals: Totals;
	exceptions: Exception[];
	commitment_exceptions: CommitmentException[];
	commitments: {
		totals: {
			pr_open: number;
			po_open: number;
			invoiced: number;
			received: number;
			unmatched_invoiced: number;
		};
		po_lines: PoLine[];
	};
	transfers: Transfer[];
};

type Effect = {
	ok: boolean;
	error: string | null;
	message: string;
	amount: number | null;
	source: { budget_code: string; before: PosRow | null; after: PosRow | null };
	dest: { budget_code: string; before: PosRow | null; after: PosRow | null };
};

const STATUS_LABEL: Record<string, string> = {
	ok: 'OK',
	overspent: 'Overspent',
	near_exhausted: 'Near exhausted',
	underused: 'Underused',
};
const statusLabel = (v: string) => STATUS_LABEL[v] ?? v.replace(/_/g, ' ');
/** A purchase document line as people read it: "PO-4412 · line 1" (a "1.0" from the source reads as line 1). */
const poLine = (doc: string, line: string | number | null | undefined) => {
	if (line === null || line === undefined || line === '') return doc;
	const n = Number(line);
	return `${doc} · line ${Number.isInteger(n) ? n : line}`;
};

// each figure carries its own scale (€112.0M), so a title names the currency only
const day = (v: string | null | undefined) => (v ? String(v).slice(0, 10) : '—');
const err = (e: unknown) => (e instanceof FpaError ? e.message : String(e));

export function BudgetControlDashboard() {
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
			current="budget_control"
			question="How much budget is still available after actuals and commitments?"
		>
			<BudgetControlBody
				ctx={ctx.data}
				money={{ currency: ctx.data.currency, scale: ctx.data.scale }}
			/>
		</DashboardFrame>
	);
}

function BudgetControlBody({ ctx, money }: { ctx: Context; money: Money }) {
	const embedded = useEmbedded();
	const v = useFpa<ControlView>('/fpa/control');
	const [bu, setBu] = useState('all');
	const [tile, setTile] = useState<Tile | null>(null);
	const [detail, setDetail] = useState<PosRow | null>(null);
	const [recon, setRecon] = useState(false);
	const [transfer, setTransfer] = useState(false);
	const rows = useMemo(
		() => (v.data?.rows ?? []).filter((r) => bu === 'all' || r.bu_id === bu),
		[v.data, bu],
	);
	if (v.error) return <Problem error={v.error} />;
	if (!v.data) return <Loading what="Loading the budget position…" />;
	const d = v.data;
	const units = [
		...new Map(
			d.rows
				.filter((r) => r.bu_id)
				.map((r) => [r.bu_id as string, r.bu_name ?? (r.bu_id as string)]),
		).entries(),
	];
	const canTransfer =
		ctx.scope.permissions.includes('fpa:transfer:request') ||
		ctx.scope.permissions.includes('fpa:workspace:create');
	const reserves = d.policy?.pr_reserves_budget ?? null;
	const recent = [...d.transfers].reverse().slice(0, 6);
	const byCode = new Map(d.rows.map((r) => [r.budget_code, r]));
	return (
		<div className={s.frame}>
			<div className={s.headRow}>
				<div className={s.context}>
					<span className={s.chip}>FY{d.fiscal_year}</span>
					{d.plan ? (
						<span className={s.chip}>
							Approved budget: {d.plan.name} · {d.plan.status}
						</span>
					) : null}
					{d.cutoff ? <span className={s.chip}>Actuals to {month(d.cutoff)}</span> : null}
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
						Commitment reconciliation ({d.commitment_exceptions.length})
					</button>
					{canTransfer ? (
						<button
							type="button"
							className={s.ink}
							onClick={() => setTransfer(true)}
							disabled={d.rows.length < 2}
						>
							Budget transfer
						</button>
					) : null}
				</div>
			</div>
			{d.needs ? (
				<div className={w.empty} role="status">
					<b>Needs an approved budget</b>
					<p className={w.muted}>{d.needs}</p>
				</div>
			) : null}
			{embedded ? null : <KpiStrip tiles={d.tiles} money={money} onOpen={setTile} />}
			<details className={s.quietMore}>
				<summary>How commitments count</summary>
				<p className={w.small}>
					Commitments are budget, not cash: an open purchase order or requisition reserves
					budget, it is not a payment.
					{reserves === null
						? ' The requisition policy is not returned.'
						: reserves
							? ' Policy: an open purchase requisition reserves budget, so it counts in open commitments.'
							: ' Policy: an open purchase requisition does not reserve budget; it is shown but not counted.'}
					{d.policy
						? ` A code is near exhausted from ${pct(d.policy.near_exhausted_pct, 0)} utilisation.`
						: ''}
				</p>
			</details>
			<div className={s.split}>
				<Card title={`Budget position by code, FY${d.fiscal_year}, ${kUnit(money)}`}>
					{rows.length ? (
						<div className={s.scroll}>
							<table className={s.table}>
								<thead>
									<tr>
										<th>Budget code</th>
										<th>Description</th>
										<th>Unit · cost centre</th>
										<th>Approved</th>
										<th>Transfers</th>
										<th>Actuals</th>
										<th>Open PO</th>
										<th>
											Open PR{' '}
											{reserves === null
												? ''
												: reserves
													? '(reserved)'
													: '(not reserved)'}
										</th>
										<th>Available</th>
										<th>Utilisation</th>
										<th>Status</th>
									</tr>
								</thead>
								<tbody>
									{rows.map((r) => (
										<tr key={r.budget_code}>
											<td>
												<button
													type="button"
													className={s.rowBtn}
													onClick={() => setDetail(r)}
													aria-label={`PR/PO detail for ${r.budget_code}`}
												>
													{r.budget_code}
												</button>
											</td>
											<td className={s.dim}>{r.description ?? '—'}</td>
											<td className={s.dim}>
												{r.bu_name ?? r.bu_id ?? '—'} ·{' '}
												{r.cost_center ?? r.cost_center_id ?? '—'}
											</td>
											<td>{moneyK(r.approved)}</td>
											<td>
												{r.approved_transfers
													? moneyK(r.approved_transfers, {
															sign: true,
														})
													: '—'}
											</td>
											<td>{moneyK(r.booked_actuals)}</td>
											<td>{moneyK(r.open_po)}</td>
											<td className={reserves ? undefined : s.dim}>
												{moneyK(r.open_pr)}
											</td>
											<td className={r.available < 0 ? s.bad : undefined}>
												{moneyK(r.available)}
											</td>
											<td>{pct(r.utilisation_pct)}</td>
											<td>
												<Status value={statusLabel(r.status)} />
											</td>
										</tr>
									))}
								</tbody>
								{bu === 'all' ? (
									<tfoot>
										<tr className={s.sub}>
											<td>Total in scope</td>
											<td />
											<td />
											<td>{moneyK(d.totals.approved)}</td>
											<td>
												{moneyK(d.totals.approved_transfers, {
													sign: true,
												})}
											</td>
											<td>{moneyK(d.totals.booked_actuals)}</td>
											<td>{moneyK(d.totals.open_po)}</td>
											<td>{moneyK(d.totals.open_pr)}</td>
											<td>{moneyK(d.totals.available)}</td>
											<td>{pct(d.totals.utilisation_pct)}</td>
											<td />
										</tr>
									</tfoot>
								) : null}
							</table>
						</div>
					) : (
						<p className={w.muted}>
							No budget codes in your scope{bu === 'all' ? '' : ' for this unit'}.
						</p>
					)}
					<p className={w.small}>
						Derived per code: available = approved + approved transfers − booked actuals
						− open PO
						{reserves ? ' − open PR' : ''}; utilisation = (actuals + open commitments) ÷
						(approved + transfers). Open the code for its PR → PO → goods receipt →
						invoice lineage.
					</p>
				</Card>
				<div className={s.frame}>
					{embedded ? null : (
						<Card title="Top exceptions">
							<ul className={w.list}>
								{d.exceptions.map((x) => (
									<li key={x.budget_code} className={w.listRow}>
										<span className={w.listMain}>
											{byCode.get(x.budget_code) ? (
												<button
													type="button"
													className={s.rowBtn}
													onClick={() =>
														setDetail(byCode.get(x.budget_code) ?? null)
													}
												>
													{x.budget_code}
												</button>
											) : (
												<span>{x.budget_code}</span>
											)}
											<span className={w.small}>
												{byCode.get(x.budget_code)?.description ?? ''} ·
												utilisation {pct(x.utilisation_pct)}
											</span>
										</span>
										<span className={w.row}>
											<span
												className={
													x.status === 'overspent' ? s.bad : undefined
												}
											>
												{x.status === 'overspent' ? 'over by ' : 'left '}
												{fmtMoney(x.exception_amount, money)}
											</span>
											<Status value={statusLabel(x.status)} />
										</span>
									</li>
								))}
								{!d.exceptions.length ? (
									<li className={w.muted}>
										No overspent, near-exhausted or underused codes.
									</li>
								) : null}
							</ul>
							<p className={w.small}>
								Ranked by |available| (the overspend, or the budget left).
							</p>
						</Card>
					)}
					<Card title="Recent transfers">
						<ul className={w.list}>
							{recent.map((t) => (
								<li key={t.id} className={w.listRow}>
									<span className={w.listMain}>
										<span>
											{t.source_code} → {t.dest_code}
										</span>
										<span className={w.small}>
											{t.id} · requested {day(t.requested_at)} by{' '}
											{t.requested_by_name ?? 'a colleague'}
										</span>
									</span>
									<span className={w.row}>
										<span>{fmtMoney(t.amount, money)}</span>
										<Status value={t.state} />
									</span>
								</li>
							))}
							{!recent.length ? (
								<li className={w.muted}>No budget transfers requested yet.</li>
							) : null}
						</ul>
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
						{tile.badge_label ? <p className={w.muted}>{tile.badge_label}.</p> : null}
					</Section>
					<Section title="Version">
						<p className={w.muted}>
							{d.plan ? `${d.plan.name} (${d.plan.status})` : 'No approved budget'};
							actuals closed through {d.cutoff ? month(d.cutoff) : '—'}.
						</p>
					</Section>
				</Dialog>
			) : null}
			{detail ? (
				<PoDetail
					row={detail}
					lines={d.commitments.po_lines.filter(
						(l) => l.budget_code === detail.budget_code,
					)}
					exceptions={d.commitment_exceptions.filter(
						(x) => x.budget_code === detail.budget_code,
					)}
					reserves={reserves}
					money={money}
					onClose={() => setDetail(null)}
				/>
			) : null}
			{recon ? <Reconciliation d={d} money={money} onClose={() => setRecon(false)} /> : null}
			{transfer ? (
				<TransferDialog
					rows={d.rows}
					money={money}
					onClose={() => setTransfer(false)}
					onDone={() => v.reload()}
				/>
			) : null}
		</div>
	);
}

function PoDetail({
	row,
	lines,
	exceptions,
	reserves,
	money,
	onClose,
}: {
	row: PosRow;
	lines: PoLine[];
	exceptions: CommitmentException[];
	reserves: boolean | null;
	money: Money;
	onClose: () => void;
}) {
	return (
		<Dialog
			title={`PR/PO detail · ${row.budget_code}`}
			sub={
				<>
					{row.description ?? '—'} · {row.bu_name ?? row.bu_id ?? '—'} ·{' '}
					{row.cost_center ?? row.cost_center_id ?? '—'}{' '}
					<Status value={statusLabel(row.status)} />
				</>
			}
			onClose={onClose}
			side
		>
			<Section title="Position">
				<div className={s.compare}>
					<div className={s.cmp}>
						<div className={s.kpiLabel}>Approved + transfers</div>
						<div className={s.cmpBig}>{fmtMoney(row.budget, money)}</div>
					</div>
					<div className={s.cmp}>
						<div className={s.kpiLabel}>Booked actuals</div>
						<div className={s.cmpBig}>{fmtMoney(row.booked_actuals, money)}</div>
					</div>
					<div className={s.cmp}>
						<div className={s.kpiLabel}>Open commitments</div>
						<div className={s.cmpBig}>{fmtMoney(row.open_commitments, money)}</div>
					</div>
					<div className={s.cmp}>
						<div className={s.kpiLabel}>Available</div>
						<div className={`${s.cmpBig} ${row.available < 0 ? s.bad : ''}`}>
							{fmtMoney(row.available, money)}
						</div>
					</div>
				</div>
				<p className={w.small}>
					Open PO {fmtMoney(row.open_po, money)}; open PR {fmtMoney(row.open_pr, money)}
					{reserves === null
						? ''
						: reserves
							? ' (reserves budget under the policy)'
							: ' (does not reserve budget under the policy)'}
					. Derived: available = {fmtMoney(row.budget, money)} −{' '}
					{fmtMoney(row.booked_actuals, money)} − {fmtMoney(row.open_commitments, money)}.
				</p>
			</Section>
			<Section title={`Purchase order lines (${lines.length})`}>
				{lines.length ? (
					<div className={s.scroll}>
						<table className={s.table}>
							<thead>
								<tr>
									<th>PO / line</th>
									<th>Supplier</th>
									<th>PO amount</th>
									<th>Received (net)</th>
									<th>Invoiced</th>
									<th>Open commitment</th>
									<th>Released</th>
									<th>Status</th>
								</tr>
							</thead>
							<tbody>
								{lines.map((l) => (
									<tr key={`${l.po_id}/${l.po_line_no}`}>
										<td>{poLine(l.po_id, l.po_line_no)}</td>
										<td className={s.dim}>{l.supplier_name ?? '—'}</td>
										<td>{fmtMoney(l.po_amount, money)}</td>
										<td>{fmtMoney(l.received, money)}</td>
										<td>{fmtMoney(l.invoiced, money)}</td>
										<td>{fmtMoney(l.open_commitment, money)}</td>
										<td className={s.dim}>
											{l.released ? fmtMoney(l.released, money) : '—'}
										</td>
										<td>
											<Status value={l.status.replace(/_/g, ' ')} />
										</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
				) : (
					<p className={w.muted}>No purchase order lines on this code.</p>
				)}
				<p className={w.small}>
					Open commitment = PO amount − invoiced (never below zero); a closed PO releases
					its remainder. Requisitions not yet converted to a PO are counted in open PR
					above; the API does not return them line by line.
				</p>
			</Section>
			{lines.length ? (
				<Section title="Lineage · PR → PO → goods receipt → invoice">
					<ul className={s.evidence}>
						{lines.map((l) => (
							<li key={`${l.po_id}/${l.po_line_no}`}>
								<b>{poLine(l.po_id, l.po_line_no)}</b> (
								{l.source_status.replace(/_/g, ' ')}, {fmtMoney(l.po_amount, money)}
								)
								<br />
								PR:{' '}
								{l.lineage.pr
									? `${poLine(l.lineage.pr.pr_id, l.lineage.pr.pr_line_no)} · ${l.lineage.pr.status} · ${fmtMoney(l.lineage.pr.amount, money)}`
									: 'none'}
								<br />
								Goods receipts:{' '}
								{l.lineage.gr.length
									? l.lineage.gr
											.map(
												(g) =>
													`${g.gr_id} net ${fmtMoney(g.net, money)}${g.reversed ? ` (reversed ${fmtMoney(g.reversed, money)} by ${g.reversed_by.join(', ')})` : ''}`,
											)
											.join('; ')
									: 'none'}
								<br />
								Invoices:{' '}
								{l.lineage.invoices.length
									? l.lineage.invoices
											.map(
												(i) =>
													`${i.invoice_id} · ${i.status}${i.counted ? '' : ' (not counted)'} · ${fmtMoney(i.amount, money)}${i.gl_journal_id ? ` · GL ${i.gl_journal_id}` : ''}`,
											)
											.join('; ')
									: 'none'}
								{l.flags.length || l.exceptions.length ? (
									<>
										<br />
										Flags:{' '}
										{[...l.flags, ...l.exceptions]
											.map((f) => f.replace(/_/g, ' '))
											.join(', ')}
									</>
								) : null}
							</li>
						))}
					</ul>
				</Section>
			) : null}
			<Section title={`Exceptions on this code (${exceptions.length})`}>
				<ul className={s.evidence}>
					{exceptions.map((x, i) => (
						<li key={`${x.kind}-${i}`}>
							<Status value={x.kind.replace(/_/g, ' ')} /> {x.message}
							{x.amount !== null ? ` · ${fmtMoney(x.amount, money)}` : ''}
						</li>
					))}
					{!exceptions.length ? <li>No matching exceptions on this code.</li> : null}
				</ul>
			</Section>
		</Dialog>
	);
}

function Reconciliation({
	d,
	money,
	onClose,
}: {
	d: ControlView;
	money: Money;
	onClose: () => void;
}) {
	const kinds = new Map<string, number>();
	for (const x of d.commitment_exceptions) kinds.set(x.kind, (kinds.get(x.kind) ?? 0) + 1);
	const t = d.commitments.totals;
	return (
		<Dialog
			title="Commitment reconciliation"
			sub="PR → PO → goods receipt → invoice, each amount counted once"
			onClose={onClose}
			side
		>
			<Section title="Totals in scope">
				<ul className={s.evidence}>
					<li>Open requisitions: {fmtMoney(t.pr_open, money)}</li>
					<li>Open purchase orders: {fmtMoney(t.po_open, money)}</li>
					<li>Received (net of reversals): {fmtMoney(t.received, money)}</li>
					<li>Invoiced (posted, counted once): {fmtMoney(t.invoiced, money)}</li>
					<li>
						Invoiced without a known PO line (in no budget code):{' '}
						{fmtMoney(t.unmatched_invoiced, money)}
					</li>
				</ul>
			</Section>
			<Section title="By kind">
				<div className={s.context}>
					{[...kinds.entries()].map(([k, n]) => (
						<span key={k} className={s.chip}>
							{k.replace(/_/g, ' ')}: {n}
						</span>
					))}
					{!kinds.size ? <span className={w.muted}>No exceptions.</span> : null}
				</div>
			</Section>
			<Section
				title={`Exceptions (${d.commitment_exceptions.length}${d.commitment_exceptions.length >= 50 ? ', the first 50' : ''})`}
			>
				{d.commitment_exceptions.length ? (
					<div className={s.scroll}>
						<table className={s.table}>
							<thead>
								<tr>
									<th>Kind</th>
									<th>Budget code</th>
									<th>PO / line</th>
									<th>Invoice</th>
									<th>Receipt</th>
									<th>Amount</th>
								</tr>
							</thead>
							<tbody>
								{d.commitment_exceptions.map((x, i) => (
									<tr key={`${x.kind}-${i}`} title={x.message}>
										<td>{x.kind.replace(/_/g, ' ')}</td>
										<td>{x.budget_code ?? '—'}</td>
										<td>{x.po_id ? poLine(x.po_id, x.po_line_no) : '—'}</td>
										<td>{x.invoice_id ?? '—'}</td>
										<td>{x.gr_id ?? '—'}</td>
										<td>{fmtMoney(x.amount, money)}</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
				) : (
					<p className={w.muted}>
						No commitment exceptions: every PO line, receipt and invoice matches.
					</p>
				)}
			</Section>
			<Section title="Messages">
				<ul className={s.evidence}>
					{d.commitment_exceptions.slice(0, 50).map((x, i) => (
						<li key={`${x.kind}-m-${i}`}>{x.message}</li>
					))}
					{!d.commitment_exceptions.length ? <li>Nothing to reconcile.</li> : null}
				</ul>
			</Section>
		</Dialog>
	);
}

function TransferDialog({
	rows,
	money,
	onClose,
	onDone,
}: {
	rows: PosRow[];
	money: Money;
	onClose: () => void;
	onDone: () => void;
}) {
	// suggested pair: the code with the most budget left gives to the most overspent one; both stay editable
	const byAvail = [...rows].sort((a, b) => (b.available ?? 0) - (a.available ?? 0));
	const [src, setSrc] = useState(byAvail[0]?.budget_code ?? '');
	const [dst, setDst] = useState(
		byAvail[byAvail.length - 1]?.budget_code ?? rows[1]?.budget_code ?? '',
	);
	const [amount, setAmount] = useState('');
	const [reason, setReason] = useState('');
	const [effect, setEffect] = useState<Effect | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const [done, setDone] = useState<{ id: string; state: string; replayed: boolean } | null>(null);
	// one idempotency key per requested action: a retry of the same request reuses it, a changed request gets a new one
	const key = useRef<string | null>(null);
	const amt = Number(amount);
	const valid = !!src && !!dst && src !== dst && Number.isFinite(amt) && amt > 0;
	const change = (fn: () => void) => {
		fn();
		key.current = null;
		setEffect(null);
		setError(null);
	};
	const preview = async () => {
		setBusy(true);
		setError(null);
		try {
			setEffect(
				await post<Effect>('/fpa/control/transfer-preview', {
					source_code: src,
					dest_code: dst,
					amount: amt,
				}),
			);
		} catch (e) {
			setError(err(e));
		} finally {
			setBusy(false);
		}
	};
	const request = async () => {
		setBusy(true);
		setError(null);
		key.current = key.current ?? actionKey('bt');
		try {
			const r = await post<{ transfer: Transfer; replayed: boolean }>(
				'/fpa/control/transfers',
				{
					source_code: src,
					dest_code: dst,
					amount: amt,
					reason,
					idempotency_key: key.current,
				},
			);
			setDone({ id: r.transfer.id, state: r.transfer.state, replayed: r.replayed });
			onDone();
		} catch (e) {
			setError(err(e));
		} finally {
			setBusy(false);
		}
	};
	const label = (r: PosRow) =>
		`${r.budget_code} · ${r.description ?? ''} (available ${fmtMoney(r.available, money)})`;
	return (
		<Dialog
			title="Budget transfer"
			sub="An internal budget movement between two codes, requested here and decided in a W03 workspace; nothing is posted to the ERP."
			onClose={onClose}
		>
			{done ? (
				<>
					<p className={w.note} role="status">
						Transfer {done.id}{' '}
						{done.replayed ? 'was already requested' : 'is requested'} · state{' '}
						{done.state}. A person holding transfer approval decides it in a budget
						control (W03) workspace; total budget does not change.
					</p>
					<div className={w.row}>
						<Link
							className={w.primary}
							href={`/projects?new=W03&transfer=${encodeURIComponent(done.id)}`}
						>
							Start a budget control case
						</Link>
						<button type="button" className={w.ghost} onClick={onClose}>
							Close
						</button>
					</div>
				</>
			) : (
				<>
					<div className={s.formGrid}>
						<label className={s.field}>
							<span>From budget code (source)</span>
							<select
								className={w.select}
								value={src}
								onChange={(e) => change(() => setSrc(e.target.value))}
							>
								{rows.map((r) => (
									<option key={r.budget_code} value={r.budget_code}>
										{label(r)}
									</option>
								))}
							</select>
						</label>
						<label className={s.field}>
							<span>To budget code (destination)</span>
							<select
								className={w.select}
								value={dst}
								onChange={(e) => change(() => setDst(e.target.value))}
							>
								{rows.map((r) => (
									<option key={r.budget_code} value={r.budget_code}>
										{label(r)}
									</option>
								))}
							</select>
						</label>
						<label className={s.field}>
							<span>
								Amount (in {money.currency}
								{money.scale === 'thousands' || money.scale === 'millions'
									? `, whole units, not ${money.scale}`
									: ''}
								)
							</span>
							<input
								className={w.input}
								value={amount}
								onChange={(e) => change(() => setAmount(e.target.value))}
								inputMode="decimal"
							/>
						</label>
					</div>
					{src && src === dst ? (
						<p className={w.error}>Choose two different budget codes.</p>
					) : null}
					<ReasonField value={reason} onChange={setReason} min={10} />
					{effect ? (
						effect.ok ? (
							<Section title="Before → after">
								<div className={s.scroll}>
									<table className={s.table}>
										<thead>
											<tr>
												<th>Code</th>
												<th>Budget before</th>
												<th>Budget after</th>
												<th>Available before</th>
												<th>Available after</th>
												<th>Utilisation after</th>
												<th>Status after</th>
											</tr>
										</thead>
										<tbody>
											{[effect.source, effect.dest].map((x) => (
												<tr key={x.budget_code}>
													<td>{x.budget_code}</td>
													<td>{fmtMoney(x.before?.budget, money)}</td>
													<td>{fmtMoney(x.after?.budget, money)}</td>
													<td>{fmtMoney(x.before?.available, money)}</td>
													<td
														className={
															(x.after?.available ?? 0) < 0
																? s.bad
																: undefined
														}
													>
														{fmtMoney(x.after?.available, money)}
													</td>
													<td>{pct(x.after?.utilisation_pct)}</td>
													<td>
														{x.after ? (
															<Status
																value={statusLabel(x.after.status)}
															/>
														) : (
															'—'
														)}
													</td>
												</tr>
											))}
										</tbody>
									</table>
								</div>
								<p className={w.small}>
									The engine {effect.message}. Total budget is unchanged; actuals
									and commitments stay where they are.
								</p>
							</Section>
						) : (
							<p className={w.error} role="alert">
								Not possible: {effect.message}
							</p>
						)
					) : null}
					{error ? (
						<p className={w.error} role="alert">
							{error}
						</p>
					) : null}
					<div className={w.row}>
						<button
							type="button"
							className={w.ghost}
							disabled={busy || !valid}
							onClick={preview}
						>
							{busy && !effect ? 'Calculating…' : 'Preview before/after'}
						</button>
						<button
							type="button"
							className={w.primary}
							disabled={busy || !valid || !effect?.ok || reason.trim().length < 10}
							onClick={request}
						>
							Request transfer
						</button>
						<button type="button" className={w.ghost} onClick={onClose}>
							Cancel
						</button>
					</div>
					<p className={w.small}>
						Preview first; the request records the before/after you saw, your reason and
						you as requester.
					</p>
				</>
			)}
		</Dialog>
	);
}
