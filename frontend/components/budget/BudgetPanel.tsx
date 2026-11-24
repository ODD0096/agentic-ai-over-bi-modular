'use client';

/* Budget submissions (Step 07 §10) in the project, the Task Cockpit and the widget pop-up: the Project Space card
   (cycle status, open the cycle on the approved target set), the budget cycle in a centered glass pop-up (units ·
   exceptions · G2 & G3 · activity), the business unit's Budget Editor (its own unit only) and the G2/G3 approval card.
   It computes no figure: every value is a field the API returned, money in the cycle's currency; a missing value
   reads "—", never 0. Every write names the revision it was made on; a refusal reads as the API's own sentence.
   G2 and G3 are Work approvals bound to the exact candidate hash — nothing here approves or publishes a budget. */

import { useCallback, useEffect, useState } from 'react';
import E from '@/components/eclRiskPage/eclRisk.module.css';
import { Dialog, ReasonField } from '@/components/fpa/ui';
import { fmt, setMoneySymbol } from '@/components/packs/charts';
import { plainError } from '@/lib/failText';
import type {
	ApprovalView,
	Check,
	Cycle,
	Gap,
	ProjectBudget,
	Submission,
	TaskInfo,
} from '@/types/budget';

const API = '/api/budget/v1';
const newKey = () => `bs-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;

/** A request whose refusal reads as the API's own sentence, never as "Request failed (409)". */
async function call<T>(url: string, body?: unknown): Promise<T> {
	const res = await fetch(url, {
		method: body === undefined ? 'GET' : 'POST',
		cache: 'no-store',
		headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
		body: body === undefined ? undefined : JSON.stringify(body),
	});
	const data = await res.json().catch(() => ({}));
	if (!res.ok) {
		const d = (data as { detail?: unknown }).detail;
		const msg =
			typeof d === 'string'
				? d
				: d && typeof d === 'object' && 'message' in d
					? String((d as { message: unknown }).message)
					: res.status === 404
						? 'Not available to you.'
						: 'This could not be done right now.';
		throw new Error(msg);
	}
	return data as T;
}

const money = (v: string | number | null | undefined) =>
	v === null || v === undefined || v === '' ? '—' : fmt(Number(v), 'money');
const moneyIn = (ccy: string | undefined) => {
	if (ccy) setMoneySymbol(`${ccy} `);
};
const shortHash = (h: string | null | undefined) =>
	h ? `${h.replace('sha256:', '').slice(0, 12)}…` : '—';
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`;
const GAP_LABEL: Record<Gap['status'], string> = {
	ON_TARGET: 'on target',
	BELOW: 'below target',
	ABOVE: 'above target',
	NO_SUBMISSION: 'nothing budgeted',
	NO_TARGET: 'no target',
	NOT_COMPARABLE: 'not comparable',
};

function Pill({
	children,
	tone = 'plain',
}: {
	children: React.ReactNode;
	tone?: 'plain' | 'warn' | 'bad' | 'ok';
}) {
	const cls =
		tone === 'bad'
			? 'bg-[var(--ff-bad-soft)] text-[var(--ff-bad-text)]'
			: tone === 'warn'
				? 'bg-[var(--ff-warn-soft)] text-[var(--ff-warn-text)]'
				: tone === 'ok'
					? 'bg-[var(--ff-ok-soft,var(--ff-surface))] text-[var(--ff-ok-text)]'
					: 'bg-[var(--ff-surface)] text-[var(--ff-fg)]';
	return (
		<span className={`inline-flex items-center rounded-full px-3 py-1 text-[0.78rem] ${cls}`}>
			{children}
		</span>
	);
}

const tone = (s: string): 'plain' | 'warn' | 'bad' | 'ok' =>
	s === 'ACCEPTED' || s === 'READY_TO_SUBMIT' || s === 'RECONCILED_DRAFT' || s === 'G2_ACCEPTED'
		? 'ok'
		: s === 'RETURNED' || s === 'IN_PROGRESS' || s === 'WAIVED_WITH_AUTHORIZED_EXCEPTION'
			? 'warn'
			: 'plain';

function Calm({ children }: { children: React.ReactNode }) {
	return <p className="text-[0.85rem] text-[var(--ff-fg-muted)]">{children}</p>;
}

function Note({ msg }: { msg: string | null }) {
	return msg ? (
		<p className="text-[0.85rem]" role="status">
			{msg}
		</p>
	) : null;
}

function Kpi({ label, value, sub }: { label: string; value: string; sub?: string }) {
	return (
		<div className="min-w-0 rounded-2xl bg-[var(--ff-surface-2)] p-3">
			<span className="block truncate text-[0.78rem] text-[var(--ff-fg-muted)]">{label}</span>
			<span className="block truncate text-[1.15rem] font-light tabular-nums">{value}</span>
			{sub ? (
				<span className="block truncate text-[0.75rem] text-[var(--ff-fg-muted)]">
					{sub}
				</span>
			) : null}
		</div>
	);
}

function gapText(g: Gap) {
	if (g.gap === null) return GAP_LABEL[g.status];
	return `${Number(g.gap) >= 0 ? '+' : ''}${money(g.gap)} (${GAP_LABEL[g.status]})`;
}

function CheckList({ checks }: { checks: Check[] }) {
	return (
		<ul className="flex flex-col gap-1 text-[0.82rem]">
			{checks.map((c) => (
				<li key={c.id} className="flex gap-2">
					<span
						className={
							c.outcome === 'FAIL'
								? c.severity === 'HARD'
									? 'text-[var(--ff-bad-text)]'
									: 'text-[var(--ff-warn-text)]'
								: 'text-[var(--ff-fg-muted)]'
						}
					>
						{c.outcome === 'PASS'
							? '✓'
							: c.outcome === 'FAIL'
								? c.severity === 'HARD'
									? '✕'
									: '!'
								: '–'}
					</span>
					<span>
						<b className="font-medium">{c.title}</b> · {c.detail}
					</span>
				</li>
			))}
		</ul>
	);
}

// ----------------------------------------------------------------------------------------------- Project Space card

export function BudgetCard({
	projectId,
	readOnly = false,
}: {
	projectId: string;
	readOnly?: boolean;
}) {
	const [v, setV] = useState<ProjectBudget | null>(null);
	const [note, setNote] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const [open, setOpen] = useState<string | null>(null);
	const [mine, setMine] = useState<string | null>(null);
	const load = useCallback(() => {
		call<ProjectBudget>(`${API}/projects/${encodeURIComponent(projectId)}`)
			.then(setV)
			.catch(() => setV({ project_id: projectId, applies: false }));
	}, [projectId]);
	useEffect(() => {
		load();
	}, [load]);
	if (!v || !v.applies) return null;
	const c = v.cycle;
	const openCycle = async () => {
		setBusy(true);
		setNote(null);
		try {
			const r = await call<Cycle>(`${API}/cycles`, {
				project_id: projectId,
				idempotency_key: newKey(),
			});
			load();
			setOpen(r.cycle_id);
		} catch (e) {
			setNote((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	const n = (k: string) => c?.counts[k] ?? 0;
	return (
		<div
			className={`${E.glassLook} mt-3 rounded-2xl bg-[var(--ff-surface-2)] p-4`}
			aria-label="Budget submissions"
		>
			<div className="flex flex-wrap items-center justify-between gap-2">
				<b className="text-[0.95rem]">Budget submissions FY{v.fiscal_year}</b>
				{c ? <Pill tone={tone(c.status)}>{c.status_label}</Pill> : null}
			</div>
			{c ? (
				<p className="mt-1 text-[0.85rem] text-[var(--ff-fg-muted)]">
					{plural(c.units.length, 'business unit')} · {n('ACCEPTED')} accepted ·{' '}
					{n('SUBMITTED')} with FP&A · {n('WAIVED_WITH_AUTHORIZED_EXCEPTION')} waived ·{' '}
					{c.units.length -
						n('ACCEPTED') -
						n('SUBMITTED') -
						n('WAIVED_WITH_AUTHORIZED_EXCEPTION')}{' '}
					still with their owners
				</p>
			) : v.own_submissions?.length ? (
				<Calm>
					Your business unit&apos;s budget task is open: you see your own unit only.
				</Calm>
			) : v.target_gate?.ok ? (
				<Calm>
					No budget cycle yet. Opening it binds the cycle to the approved FY
					{v.fiscal_year} target set and sends each business unit&apos;s budget task to
					its owner.
				</Calm>
			) : (
				<Calm>{v.target_gate?.message}</Calm>
			)}
			<Note msg={note} />
			<div className="mt-2 flex flex-wrap gap-2">
				{c ? (
					<button
						type="button"
						className={E.ghostBtn}
						onClick={() => setOpen(c.cycle_id)}
					>
						Open budget cycle
					</button>
				) : null}
				{(v.own_submissions ?? []).map((m) => (
					<button
						key={m.submission_id}
						type="button"
						className={E.ghostBtn}
						onClick={() => setMine(m.submission_id)}
					>
						Open my budget
					</button>
				))}
				{!c && v.can_open && !readOnly ? (
					<button
						type="button"
						className={E.limeBtn}
						disabled={busy}
						onClick={() => void openCycle()}
					>
						{busy ? 'Opening…' : 'Open the budget cycle'}
					</button>
				) : null}
			</div>
			{!c && !v.can_open && v.why_not && v.target_gate?.ok ? <Calm>{v.why_not}</Calm> : null}
			{open ? (
				<CycleDialog
					cycleId={open}
					onClose={() => {
						setOpen(null);
						load();
					}}
				/>
			) : null}
			{mine ? (
				<EditorDialog
					submissionId={mine}
					onClose={() => {
						setMine(null);
						load();
					}}
				/>
			) : null}
		</div>
	);
}

// ----------------------------------------------------------------------------------------------- the cycle

type CTab = 'units' | 'exceptions' | 'gates';
const CTABS: { id: CTab; label: string }[] = [
	{ id: 'units', label: 'Business units' },
	{ id: 'exceptions', label: 'Exceptions' },
	{ id: 'gates', label: 'G2 & G3' },
];

export function CycleDialog({ cycleId, onClose }: { cycleId: string; onClose: () => void }) {
	return (
		<Dialog
			title="Budget cycle"
			sub="Business unit submissions against the approved targets — a draft until G3, never an approved budget"
			onClose={onClose}
			side
		>
			<CycleView cycleId={cycleId} />
		</Dialog>
	);
}

export function CycleView({ cycleId }: { cycleId: string }) {
	const [c, setC] = useState<Cycle | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const [tab, setTab] = useState<CTab>('units');
	const [edit, setEdit] = useState<string | null>(null);
	const load = useCallback(() => {
		call<Cycle>(`${API}/cycles/${encodeURIComponent(cycleId)}`)
			.then((x) => {
				moneyIn(x.currency);
				setC(x);
				setErr(null);
			})
			.catch((e: Error) => setErr(plainError(e)));
	}, [cycleId]);
	useEffect(() => {
		load();
	}, [load]);
	if (err) return <Calm>{err}</Calm>;
	if (!c) return <Calm>Loading…</Calm>;
	const sum = (k: 'REV_FY' | 'EBITDA_FY', f: 'target' | 'bottom_up') => {
		const xs = c.units
			.map((u) => u.gaps.find((g) => g.metric_id === k)?.[f])
			.filter((x): x is string => x !== null && x !== undefined);
		return xs.length ? xs.reduce((a, b) => a + Number(b), 0) : null;
	};
	return (
		<div className={`${E.glassLook} flex min-w-0 flex-col gap-3`}>
			<div className="flex flex-wrap items-center gap-2">
				<Pill tone={tone(c.status)}>{c.status_label}</Pill>
				<Pill>Budget {c.calendar.label}</Pill>
				<Pill>
					Target set revision {c.target_ref.revision_no} ·{' '}
					<span data-no-translate>{shortHash(c.target_ref.content_hash)}</span>
				</Pill>
			</div>
			<div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
				<Kpi
					label="Revenue target (units)"
					value={money(sum('REV_FY', 'target'))}
					sub="approved at G1"
				/>
				<Kpi
					label="Revenue budgeted"
					value={money(sum('REV_FY', 'bottom_up'))}
					sub="latest revisions"
				/>
				<Kpi
					label="EBITDA target (units)"
					value={money(sum('EBITDA_FY', 'target'))}
					sub="approved at G1"
				/>
				<Kpi
					label="EBITDA budgeted"
					value={money(sum('EBITDA_FY', 'bottom_up'))}
					sub="latest revisions"
				/>
			</div>
			<div
				className="flex gap-1 overflow-x-auto [scrollbar-width:none]"
				role="tablist"
				aria-label="Budget cycle sections"
			>
				{CTABS.map((t) => (
					<button
						key={t.id}
						type="button"
						role="tab"
						aria-selected={tab === t.id}
						className={`shrink-0 rounded-full px-3 py-1 text-[0.82rem] ${tab === t.id ? 'bg-[var(--ff-solid)] text-[var(--ff-on-solid)]' : 'bg-[var(--ff-surface)]'}`}
						onClick={() => setTab(t.id)}
					>
						{t.label}
					</button>
				))}
			</div>
			<div className="max-h-[52vh] min-w-0 overflow-auto pr-1" role="tabpanel">
				{tab === 'units' ? <Units c={c} onOpen={setEdit} /> : null}
				{tab === 'exceptions' ? <Exceptions c={c} onDone={load} /> : null}
				{tab === 'gates' ? <Gates c={c} onDone={load} /> : null}
			</div>
			{edit ? (
				<EditorDialog
					submissionId={edit}
					onClose={() => {
						setEdit(null);
						load();
					}}
				/>
			) : null}
		</div>
	);
}

function Units({ c, onOpen }: { c: Cycle; onOpen: (id: string) => void }) {
	return (
		<div className="overflow-x-auto">
			<table className="w-full min-w-[640px] text-[0.82rem]">
				<thead>
					<tr className="text-left text-[var(--ff-fg-muted)]">
						<th className="py-1 pr-2 font-normal">Business unit</th>
						<th className="py-1 pr-2 font-normal">Owner</th>
						<th className="py-1 pr-2 font-normal">Status</th>
						<th className="py-1 pr-2 text-right font-normal">Revenue vs target</th>
						<th className="py-1 pr-2 text-right font-normal">EBITDA vs target</th>
						<th className="py-1 font-normal" />
					</tr>
				</thead>
				<tbody>
					{c.units.map((u) => (
						<tr
							key={u.bu_id}
							className="border-t border-[var(--ff-border,rgba(0,0,0,0.06))]"
						>
							<td className="py-1.5 pr-2">{u.name}</td>
							<td className="py-1.5 pr-2" data-no-translate>
								{u.owner_name}
							</td>
							<td className="py-1.5 pr-2">
								<Pill tone={tone(u.status)}>{u.status_label}</Pill>
							</td>
							{(['REV_FY', 'EBITDA_FY'] as const).map((m) => {
								const g = u.gaps.find((x) => x.metric_id === m);
								return (
									<td key={m} className="py-1.5 pr-2 text-right tabular-nums">
										{g ? (
											<>
												{money(g.bottom_up)} / {money(g.target)}
												<span className="block text-[0.74rem] text-[var(--ff-fg-muted)]">
													{gapText(g)}
												</span>
											</>
										) : (
											'—'
										)}
									</td>
								);
							})}
							<td className="py-1.5 text-right">
								<button
									type="button"
									className={E.ghostBtn}
									onClick={() => onOpen(u.submission_id)}
								>
									Open
								</button>
							</td>
						</tr>
					))}
				</tbody>
			</table>
			<Calm>
				A unit without a submission has no gap — never a zero. Revenue is positive and costs
				negative (effect on profit); a waived unit stays outside the submitted total.
			</Calm>
		</div>
	);
}

const REASONS = [
	['NO_SUBMISSION', 'No submission'],
	['LATE_SUBMISSION', 'Late submission'],
	['NO_EVIDENCE', 'Evidence missing'],
	['SCOPE_CONFLICT', 'Scope conflict'],
	['MISSING_DRIVER', 'Driver missing'],
] as const;

function Exceptions({ c, onDone }: { c: Cycle; onDone: () => void }) {
	const [bu, setBu] = useState('');
	const [code, setCode] = useState<string>('NO_SUBMISSION');
	const [detail, setDetail] = useState('');
	const [why, setWhy] = useState('');
	const [msg, setMsg] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const open = c.units.filter(
		(u) => u.status !== 'ACCEPTED' && u.status !== 'WAIVED_WITH_AUTHORIZED_EXCEPTION',
	);
	const propose = async () => {
		setBusy(true);
		setMsg(null);
		try {
			await call(`${API}/cycles/${c.cycle_id}/exceptions`, {
				bu_id: bu,
				reason_code: code,
				detail,
				idempotency_key: newKey(),
			});
			setDetail('');
			setMsg('Exception proposed: the Head of FP&A decides it.');
			onDone();
		} catch (e) {
			setMsg((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	const decide = async (id: string, decision: 'approve' | 'reject') => {
		setBusy(true);
		setMsg(null);
		try {
			await call(`${API}/cycles/${c.cycle_id}/exceptions/${id}/decision`, {
				decision,
				reason: why,
				idempotency_key: newKey(),
			});
			setWhy('');
			onDone();
		} catch (e) {
			setMsg((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	return (
		<div className="flex flex-col gap-3">
			{c.exceptions.length ? (
				<ul className="flex flex-col gap-2 text-[0.82rem]">
					{c.exceptions.map((x) => (
						<li key={x.id} className="rounded-2xl bg-[var(--ff-surface)] p-3">
							<div className="flex flex-wrap items-center justify-between gap-2">
								<b className="font-medium">
									{x.name} · {x.reason_label}
								</b>
								<Pill
									tone={
										x.decision === 'APPROVED'
											? x.valid
												? 'ok'
												: 'warn'
											: x.decision
												? 'bad'
												: 'plain'
									}
								>
									{x.decision === 'APPROVED'
										? x.valid
											? `Waived until ${x.review_by}`
											: 'Waiver no longer valid'
										: x.decision === 'REJECTED'
											? 'Rejected'
											: 'Awaiting the Head of FP&A'}
								</Pill>
							</div>
							<p className="mt-1">{x.detail}</p>
							<p className="text-[var(--ff-fg-muted)]" data-no-translate>
								Proposed by {x.proposed_by_name}
								{x.decided_by_name ? ` · decided by ${x.decided_by_name}` : ''}
								{x.waivable
									? ''
									: ' · a data or control failure is fixed, never waived'}
							</p>
							{x.can_decide ? (
								<div className="mt-2 flex flex-col gap-2">
									<ReasonField
										value={why}
										onChange={setWhy}
										label="Reason for your decision"
									/>
									<div className="flex flex-wrap gap-2">
										<button
											type="button"
											className={E.limeBtn}
											disabled={busy || why.trim().length < 10 || !x.waivable}
											onClick={() => void decide(x.id, 'approve')}
										>
											Approve the waiver
										</button>
										<button
											type="button"
											className={E.ghostBtn}
											disabled={busy || why.trim().length < 10}
											onClick={() => void decide(x.id, 'reject')}
										>
											Reject
										</button>
									</div>
								</div>
							) : null}
						</li>
					))}
				</ul>
			) : (
				<Calm>No exception proposed. Every unit is expected to submit its budget.</Calm>
			)}
			{c.actions.propose_exception.allowed && open.length ? (
				<div className="flex flex-col gap-2 rounded-2xl bg-[var(--ff-surface)] p-3">
					<b className="text-[0.85rem] font-medium">
						Propose an exception for one business unit
					</b>
					<div className="flex flex-wrap gap-2">
						<select
							className="rounded-xl bg-[var(--ff-surface-2)] px-2 py-1 text-[0.85rem]"
							value={bu}
							onChange={(e) => setBu(e.target.value)}
							aria-label="Business unit"
						>
							<option value="">Choose a unit</option>
							{open.map((u) => (
								<option key={u.bu_id} value={u.bu_id}>
									{u.name}
								</option>
							))}
						</select>
						<select
							className="rounded-xl bg-[var(--ff-surface-2)] px-2 py-1 text-[0.85rem]"
							value={code}
							onChange={(e) => setCode(e.target.value)}
							aria-label="Reason"
						>
							{REASONS.map(([k, l]) => (
								<option key={k} value={k}>
									{l}
								</option>
							))}
						</select>
					</div>
					<ReasonField
						value={detail}
						onChange={setDetail}
						label="What is missing and why"
					/>
					<Calm>
						An exception never carries a replacement amount: the unit&apos;s targets
						stay visible as uncovered.
					</Calm>
					<button
						type="button"
						className={E.ghostBtn}
						disabled={busy || !bu || detail.trim().length < 10}
						onClick={() => void propose()}
					>
						Propose exception
					</button>
				</div>
			) : null}
			<Note msg={msg} />
		</div>
	);
}

function Gates({ c, onDone }: { c: Cycle; onDone: () => void }) {
	const [msg, setMsg] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const m = c.manifest.current;
	const act = async (path: string, done: string) => {
		setBusy(true);
		setMsg(null);
		try {
			await call(`${API}/cycles/${c.cycle_id}/${path}`, { idempotency_key: newKey() });
			setMsg(done);
			onDone();
		} catch (e) {
			setMsg((e as Error).message);
			onDone();
		} finally {
			setBusy(false);
		}
	};
	const r = c.run;
	return (
		<div className="flex flex-col gap-3 text-[0.85rem]">
			<section className="rounded-2xl bg-[var(--ff-surface)] p-3">
				<div className="flex flex-wrap items-center justify-between gap-2">
					<b className="font-medium">G2 · Completion manifest</b>
					<Pill tone={m.status === 'READY_FOR_G2' ? 'ok' : 'warn'}>
						{m.status === 'READY_FOR_G2' ? 'Complete' : 'Incomplete'}
					</Pill>
				</div>
				<p className="mt-1">
					{m.accepted.length} accepted · {m.waived.length} waived ·{' '}
					{m.unresolved_bu_ids.length} unresolved of{' '}
					{plural(m.expected_bu_ids.length, 'expected unit')}
				</p>
				{m.problems.length ? <Calm>{m.problems.join(' ')}</Calm> : null}
				{c.manifest.frozen ? (
					<Calm>
						Frozen manifest no. {c.manifest.frozen.manifest_no} ·{' '}
						<span data-no-translate>{shortHash(c.manifest.frozen.hash)}</span>
						{c.manifest.frozen.current ? '' : ' · out of date: something changed since'}
					</Calm>
				) : null}
				{c.gates.G2 ? (
					<Calm>Accepted at G2 by {c.gates.G2.decided_by_name}.</Calm>
				) : (
					<button
						type="button"
						className={`${E.ghostBtn} mt-2`}
						disabled={busy || !c.actions.prepare_g2.allowed}
						title={c.actions.prepare_g2.why ?? undefined}
						onClick={() =>
							void act(
								'g2:prepare',
								'Manifest frozen and sent to G2: the Head of FP&A decides on exactly this hash.',
							)
						}
					>
						Freeze the manifest for G2
					</button>
				)}
				{!c.gates.G2 && !c.actions.prepare_g2.allowed && c.actions.prepare_g2.why ? (
					<Calm>{c.actions.prepare_g2.why}</Calm>
				) : null}
			</section>
			<section className="rounded-2xl bg-[var(--ff-surface)] p-3">
				<div className="flex flex-wrap items-center justify-between gap-2">
					<b className="font-medium">G3 · Calculation and reconciliation</b>
					{r ? (
						<Pill tone={r.hard_failures.length ? 'bad' : 'warn'}>
							{r.hard_failures.length
								? 'Hard controls fail'
								: 'Calculated with limitations'}
						</Pill>
					) : null}
				</div>
				{r ? (
					<>
						<div className="mt-2 grid grid-cols-2 gap-2 lg:grid-cols-4">
							<Kpi
								label="Revenue"
								value={money(r.output.pl.revenue)}
								sub="accepted units"
							/>
							<Kpi
								label="EBITDA"
								value={money(r.output.pl.ebitda)}
								sub="accepted units"
							/>
							<Kpi
								label="EBITDA gap to target"
								value={money(r.output.comparison.EBITDA_FY?.submitted_scope_gap)}
								sub="submitted units only"
							/>
							<Kpi
								label="Target without a submission"
								value={money(
									r.output.comparison.EBITDA_FY?.target_without_submission,
								)}
								sub="EBITDA of waived units"
							/>
						</div>
						<Calm>
							Run no. {r.run_no} · candidate{' '}
							<span data-no-translate>{shortHash(r.candidate_hash)}</span> ·{' '}
							{r.output.three_statements.reason}
						</Calm>
						<CheckList checks={r.checks} />
					</>
				) : (
					<Calm>
						No calculation yet: it runs on exactly the submissions accepted at G2.
					</Calm>
				)}
				{c.gates.G3 ? (
					<Calm>
						Confirmed at G3 by {c.gates.G3.decided_by_name}: a reconciled draft for the
						challenge round, not an approved budget.
					</Calm>
				) : (
					<button
						type="button"
						className={`${E.ghostBtn} mt-2`}
						disabled={busy || !c.actions.calculate.allowed}
						title={c.actions.calculate.why ?? undefined}
						onClick={() =>
							void act(
								'calculations',
								'Calculated and sent to G3: the financial controller confirms exactly this run.',
							)
						}
					>
						Run the calculation
					</button>
				)}
				{!c.gates.G3 && !c.actions.calculate.allowed && c.actions.calculate.why ? (
					<Calm>{c.actions.calculate.why}</Calm>
				) : null}
			</section>
			<Note msg={msg} />
		</div>
	);
}

// ----------------------------------------------------------------------------------------------- the Budget Editor

export function EditorDialog({
	submissionId,
	onClose,
}: {
	submissionId: string;
	onClose: () => void;
}) {
	return (
		<Dialog
			title="Budget editor"
			sub="Your unit's monthly budget against its approved targets — a draft until accepted"
			onClose={onClose}
			side
		>
			<SubmissionEditor submissionId={submissionId} />
		</Dialog>
	);
}

type ETab = 'lines' | 'checks' | 'history';

export function SubmissionEditor({ submissionId }: { submissionId: string }) {
	const [v, setV] = useState<Submission | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const [msg, setMsg] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const [tab, setTab] = useState<ETab>('lines');
	const [cc, setCc] = useState('');
	const [acct, setAcct] = useState('');
	const [annual, setAnnual] = useState('');
	const [rationale, setRationale] = useState('');
	const [why, setWhy] = useState('');
	const load = useCallback(() => {
		call<Submission>(`${API}/submissions/${encodeURIComponent(submissionId)}`)
			.then((x) => {
				moneyIn(x.currency);
				setV(x);
				setErr(null);
			})
			.catch((e: Error) => setErr(plainError(e)));
	}, [submissionId]);
	useEffect(() => {
		load();
	}, [load]);
	if (err) return <Calm>{err}</Calm>;
	if (!v) return <Calm>Loading…</Calm>;
	const run = async (fn: () => Promise<unknown>, done: string) => {
		setBusy(true);
		setMsg(null);
		try {
			await fn();
			setMsg(done);
			load();
		} catch (e) {
			setMsg((e as Error).message);
			load();
		} finally {
			setBusy(false);
		}
	};
	const account = v.accounts.find((a) => a.account_id === acct);
	const spread = () =>
		run(
			() =>
				call(`${API}/submissions/${v.submission_id}/spread:apply`, {
					cost_center_id: cc,
					account_id: acct,
					annual_amount: annual,
					method: 'even',
					expected_revision: v.latest_revision,
					reason: 'Annual amount spread evenly over the twelve months.',
					idempotency_key: newKey(),
				}),
			'Saved as a new revision: twelve months that add up to the annual amount to the cent.',
		);
	const submit = () =>
		run(
			() =>
				call(`${API}/submissions/${v.submission_id}:submit`, {
					expected_revision: v.revision,
					expected_content_hash: v.content_hash,
					rationale,
					idempotency_key: newKey(),
				}),
			'Submitted: FP&A reviews exactly this revision.',
		);
	const review = (decision: 'accept' | 'return' | 'request_evidence') =>
		run(
			() =>
				call(`${API}/submissions/${v.submission_id}:review`, {
					decision,
					expected_content_hash: v.content_hash,
					reason: why,
					idempotency_key: newKey(),
				}),
			decision === 'accept' ? 'Accepted.' : 'Returned to the owner with your reason.',
		);
	const rev = v.gaps.find((g) => g.metric_id === 'REV_FY');
	const eb = v.gaps.find((g) => g.metric_id === 'EBITDA_FY');
	return (
		<div className={`${E.glassLook} flex min-w-0 flex-col gap-3`}>
			<div className="flex flex-wrap items-center gap-2">
				<b className="text-[0.95rem]">{v.name}</b>
				<Pill tone={tone(v.status)}>{v.status_label}</Pill>
				<Pill>
					Revision {v.revision} ·{' '}
					<span data-no-translate>{shortHash(v.content_hash)}</span>
				</Pill>
				<span className="text-[0.8rem] text-[var(--ff-fg-muted)]" data-no-translate>
					Owner {v.owner_name}
				</span>
			</div>
			<div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
				<Kpi label="Revenue target" value={money(rev?.target)} sub="approved at G1" />
				<Kpi
					label="Revenue budgeted"
					value={money(rev?.bottom_up)}
					sub={rev ? GAP_LABEL[rev.status] : undefined}
				/>
				<Kpi label="EBITDA target" value={money(eb?.target)} sub="approved at G1" />
				<Kpi
					label="EBITDA budgeted"
					value={money(eb?.bottom_up)}
					sub={eb ? GAP_LABEL[eb.status] : undefined}
				/>
			</div>
			{v.last_review ? (
				<Calm>
					{v.last_review.kind === 'ACCEPTED' ? 'Accepted' : 'Returned'} by{' '}
					<span data-no-translate>{v.last_review.by_name}</span>: {v.last_review.reason}
				</Calm>
			) : null}
			<div
				className="flex gap-1 overflow-x-auto [scrollbar-width:none]"
				role="tablist"
				aria-label="Budget editor sections"
			>
				{(
					[
						['lines', 'Budget lines'],
						['checks', 'Checks & submit'],
						['history', 'Revisions'],
					] as const
				).map(([id, label]) => (
					<button
						key={id}
						type="button"
						role="tab"
						aria-selected={tab === id}
						className={`shrink-0 rounded-full px-3 py-1 text-[0.82rem] ${tab === id ? 'bg-[var(--ff-solid)] text-[var(--ff-on-solid)]' : 'bg-[var(--ff-surface)]'}`}
						onClick={() => setTab(id)}
					>
						{label}
					</button>
				))}
			</div>
			<div className="max-h-[50vh] min-w-0 overflow-auto pr-1" role="tabpanel">
				{tab === 'lines' ? (
					<div className="flex flex-col gap-3">
						{v.grid.length ? (
							<div className="overflow-x-auto">
								<table className="w-full min-w-[900px] text-[0.78rem]">
									<thead>
										<tr className="text-left text-[var(--ff-fg-muted)]">
											<th className="py-1 pr-2 font-normal">
												Cost centre · account
											</th>
											{v.periods.map((p) => (
												<th
													key={p.period}
													className="py-1 pr-1 text-right font-normal"
												>
													{p.label.slice(0, 3)}
												</th>
											))}
											<th className="py-1 text-right font-normal">Year</th>
										</tr>
									</thead>
									<tbody>
										{v.grid.map((r) => (
											<tr
												key={`${r.cost_center_id}|${r.account_id}`}
												className="border-t border-[var(--ff-border,rgba(0,0,0,0.06))]"
											>
												<td className="py-1 pr-2">
													{r.cost_center} · {r.account}
													{r.complete ? (
														''
													) : (
														<span className="block text-[var(--ff-warn-text)]">
															months missing
														</span>
													)}
												</td>
												{r.months.map((m, i) => (
													<td
														key={i}
														className="py-1 pr-1 text-right tabular-nums"
													>
														{m === null ? '—' : fmt(Number(m), 'money')}
													</td>
												))}
												<td className="py-1 text-right tabular-nums">
													{money(r.annual)}
												</td>
											</tr>
										))}
									</tbody>
								</table>
							</div>
						) : (
							<Calm>
								No budget line yet. Add an annual amount per cost centre and account
								below.
							</Calm>
						)}
						{v.actions.edit.allowed ? (
							<div className="flex flex-col gap-2 rounded-2xl bg-[var(--ff-surface)] p-3">
								<b className="text-[0.85rem] font-medium">Add or replace a line</b>
								<div className="flex flex-wrap gap-2">
									<select
										className="rounded-xl bg-[var(--ff-surface-2)] px-2 py-1 text-[0.85rem]"
										value={cc}
										onChange={(e) => setCc(e.target.value)}
										aria-label="Cost centre"
									>
										<option value="">Cost centre</option>
										{v.cost_centers.map((x) => (
											<option key={x.cost_center_id} value={x.cost_center_id}>
												{x.name}
											</option>
										))}
									</select>
									<select
										className="rounded-xl bg-[var(--ff-surface-2)] px-2 py-1 text-[0.85rem]"
										value={acct}
										onChange={(e) => setAcct(e.target.value)}
										aria-label="Account"
									>
										<option value="">Account</option>
										{v.accounts.map((a) => (
											<option key={a.account_id} value={a.account_id}>
												{a.code} · {a.name}
											</option>
										))}
									</select>
									<input
										className="w-44 rounded-xl bg-[var(--ff-surface-2)] px-2 py-1 text-[0.85rem] tabular-nums"
										inputMode="decimal"
										placeholder={
											account?.sign === 'negative'
												? 'Annual, e.g. -1200000.00'
												: 'Annual, e.g. 1200000.00'
										}
										value={annual}
										onChange={(e) => setAnnual(e.target.value)}
										aria-label={`Annual amount in ${v.currency}`}
									/>
									<button
										type="button"
										className={E.ghostBtn}
										disabled={busy || !cc || !acct || !annual.trim()}
										onClick={() => void spread()}
									>
										Spread evenly over Jan–Dec
									</button>
								</div>
								<Calm>
									In {v.currency} units.{' '}
									{account
										? `${account.line_label}: enter it ${account.sign}. `
										: ''}
									Revenue is positive and costs are negative (their effect on
									profit).
								</Calm>
							</div>
						) : (
							<Calm>{v.actions.edit.why}</Calm>
						)}
					</div>
				) : null}
				{tab === 'checks' ? (
					<div className="flex flex-col gap-3">
						<CheckList checks={v.checks} />
						{v.actions.submit.allowed ? (
							<div className="flex flex-col gap-2">
								<ReasonField
									value={rationale}
									onChange={setRationale}
									label="Rationale for FP&A (recorded with the submission)"
								/>
								<button
									type="button"
									className={E.limeBtn}
									disabled={busy || rationale.trim().length < 10}
									onClick={() => void submit()}
								>
									Submit revision {v.revision}
								</button>
							</div>
						) : v.actions.edit.allowed ? (
							<Calm>{v.actions.submit.why}</Calm>
						) : null}
						{v.actions.review.allowed || v.actions.return.allowed ? (
							<div className="flex flex-col gap-2 rounded-2xl bg-[var(--ff-surface)] p-3">
								<b className="text-[0.85rem] font-medium">
									FP&A review of revision {v.revision}
								</b>
								<ReasonField
									value={why}
									onChange={setWhy}
									label="Reason (recorded and shown to the owner)"
								/>
								<div className="flex flex-wrap gap-2">
									{v.actions.review.allowed ? (
										<button
											type="button"
											className={E.limeBtn}
											disabled={
												busy || why.trim().length < 10 || !v.summary.ready
											}
											onClick={() => void review('accept')}
										>
											Accept
										</button>
									) : null}
									<button
										type="button"
										className={E.ghostBtn}
										disabled={busy || why.trim().length < 10}
										onClick={() => void review('return')}
									>
										Return for rework
									</button>
									{v.actions.review.allowed ? (
										<button
											type="button"
											className={E.ghostBtn}
											disabled={busy || why.trim().length < 10}
											onClick={() => void review('request_evidence')}
										>
											Request evidence
										</button>
									) : null}
								</div>
							</div>
						) : null}
					</div>
				) : null}
				{tab === 'history' ? (
					<ul className="flex flex-col gap-2 text-[0.82rem]">
						{v.history.map((h) => (
							<li key={h.revision} className="rounded-2xl bg-[var(--ff-surface)] p-3">
								<b className="font-medium">Revision {h.revision}</b> ·{' '}
								<span data-no-translate>{h.by_name}</span> · {h.reason}
								<span className="block text-[var(--ff-fg-muted)]" data-no-translate>
									{shortHash(h.content_hash)}
								</span>
								{h.reviews.map((r, i) => (
									<span key={i} className="block">
										{r.kind === 'SUBMITTED'
											? 'Submitted'
											: r.kind === 'ACCEPTED'
												? 'Accepted'
												: 'Returned'}{' '}
										by <span data-no-translate>{r.by_name}</span>: {r.reason}
									</span>
								))}
							</li>
						))}
						{!v.history.length ? <Calm>No revision yet.</Calm> : null}
					</ul>
				) : null}
			</div>
			<Note msg={msg} />
		</div>
	);
}

// ----------------------------------------------------------------------------------------------- Task Cockpit

export function BudgetTaskCard({ itemId, onDecided }: { itemId: string; onDecided?: () => void }) {
	const [t, setT] = useState<TaskInfo | null>(null);
	const [open, setOpen] = useState(false);
	useEffect(() => {
		call<TaskInfo>(`${API}/tasks/${encodeURIComponent(itemId)}`)
			.then(setT)
			.catch(() => setT({ applies: false }));
	}, [itemId]);
	if (!t || !t.applies) return null;
	if (t.kind === 'approval') return <BudgetApprovalCard itemId={itemId} onDecided={onDecided} />;
	if (t.kind === 'submission' && t.submission_id) {
		return (
			<section
				className={`${E.glassLook} mt-3 rounded-2xl bg-[var(--ff-surface-2)] p-4`}
				aria-label="Budget task"
			>
				<b className="text-[0.95rem]">Your business unit&apos;s budget</b>
				<Calm>
					Enter the monthly budget on your cost centres and accounts, check it against the
					approved targets and submit the exact revision for FP&A review.
				</Calm>
				<button type="button" className={`${E.limeBtn} mt-2`} onClick={() => setOpen(true)}>
					Open the budget editor
				</button>
				{open ? (
					<EditorDialog submissionId={t.submission_id} onClose={() => setOpen(false)} />
				) : null}
			</section>
		);
	}
	if (t.kind === 'cycle') {
		return (
			<section
				className={`${E.glassLook} mt-3 rounded-2xl bg-[var(--ff-surface-2)] p-4`}
				aria-label="Budget cycle"
			>
				{t.cycle_id ? (
					<>
						<b className="text-[0.95rem]">Budget cycle</b>
						<Calm>
							Review the units, decide exceptions, freeze the manifest for G2 or run
							the calculation.
						</Calm>
						<button
							type="button"
							className={`${E.ghostBtn} mt-2`}
							onClick={() => setOpen(true)}
						>
							Open budget cycle
						</button>
						{open ? (
							<CycleDialog cycleId={t.cycle_id} onClose={() => setOpen(false)} />
						) : null}
					</>
				) : t.project_id ? (
					<BudgetCard projectId={t.project_id} />
				) : null}
			</section>
		);
	}
	return null;
}

export function BudgetApprovalCard({
	itemId,
	onDecided,
}: {
	itemId: string;
	onDecided?: () => void;
}) {
	const [v, setV] = useState<ApprovalView | null>(null);
	const [acks, setAcks] = useState<Record<string, boolean>>({});
	const [why, setWhy] = useState('');
	const [msg, setMsg] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const [done, setDone] = useState<string | null>(null);
	const load = useCallback(() => {
		call<ApprovalView>(`${API}/approvals/${encodeURIComponent(itemId)}`)
			.then((x) => {
				moneyIn(x.cycle?.currency);
				setV(x);
			})
			.catch(() => setV({ applies: false }));
	}, [itemId]);
	useEffect(() => {
		load();
	}, [load]);
	if (!v || !v.applies) return null;
	const decide = async (route: string, rework: boolean) => {
		setBusy(true);
		setMsg(null);
		try {
			const res = await fetch(`/api/work/items/${encodeURIComponent(itemId)}/decision`, {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({
					option_key: route,
					rationale: why,
					expected_work_item_version: v.work_item_version,
					expected_candidate_hash: v.expected_candidate_hash,
					acknowledgements: Object.keys(acks).filter((k) => acks[k]),
					idempotency_key: newKey(),
				}),
			});
			const data = await res.json().catch(() => ({}));
			if (!res.ok) {
				const d = (data as { detail?: unknown }).detail;
				throw new Error(
					typeof d === 'string'
						? d
						: d && typeof d === 'object' && 'message' in d
							? String((d as { message: unknown }).message)
							: 'This decision could not be recorded.',
				);
			}
			setDone(
				rework
					? 'Sent back: the analyst reworks it and a new candidate comes to you.'
					: `Recorded. The post-gate review re-checks exactly this candidate. ${v.next_if_approved ?? ''}`,
			);
			onDecided?.();
		} catch (e) {
			setMsg((e as Error).message);
			load();
		} finally {
			setBusy(false);
		}
	};
	const needed = v.acknowledgements ?? [];
	const allAck = needed.every((a) => acks[a.key]);
	return (
		<section
			className={`${E.glassLook} mt-3 flex flex-col gap-3 rounded-2xl bg-[var(--ff-surface-2)] p-4`}
			aria-label={`${v.gate} budget decision`}
		>
			<div className="flex flex-wrap items-center justify-between gap-2">
				<b className="text-[0.95rem]">{v.title}</b>
				{v.cycle ? <Pill>{v.cycle.status_label}</Pill> : null}
			</div>
			{v.note ? <Calm>{v.note}</Calm> : null}
			{v.candidate?.hash ? (
				<p className="text-[0.85rem]">
					FY{v.cycle?.fiscal_year} · candidate{' '}
					<span data-no-translate className="tabular-nums">
						{shortHash(v.candidate.hash)}
					</span>
				</p>
			) : null}
			{v.headline?.length ? (
				<div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
					{v.headline.map((h) => (
						<Kpi
							key={h.label}
							label={h.label}
							value={
								h.format === 'money'
									? money(h.value)
									: h.value === null
										? '—'
										: String(h.value)
							}
						/>
					))}
				</div>
			) : null}
			{v.hard_blockers?.length ? (
				<div className="text-[0.85rem] text-[var(--ff-bad-text)]">
					Hard controls fail — send it back, no approval route:{' '}
					{v.hard_blockers.map((x) => x.title).join('; ')}.
				</div>
			) : null}
			{v.findings?.length ? (
				<ul className="flex flex-col gap-1 text-[0.82rem]">
					{v.findings.map((f) => (
						<li key={f.id}>· {f.detail}</li>
					))}
				</ul>
			) : null}
			{v.controls?.length ? (
				<details className="text-[0.82rem]">
					<summary className="cursor-pointer">
						Controls ({v.controls.filter((c) => c.passed).length} of {v.controls.length}{' '}
						pass)
					</summary>
					<ul className="mt-1 flex flex-col gap-1">
						{v.controls.map((c) => (
							<li key={c.id}>
								{c.passed ? '✓' : '✕'} {c.title} · {c.detail}
							</li>
						))}
					</ul>
				</details>
			) : null}
			{done ? (
				<p className="text-[0.85rem]" role="status">
					{done}
				</p>
			) : v.can_decide ? (
				<div className="flex flex-col gap-2">
					{needed.map((a) => (
						<label key={a.key} className="flex items-start gap-2 text-[0.82rem]">
							<input
								type="checkbox"
								checked={!!acks[a.key]}
								onChange={(e) => setAcks({ ...acks, [a.key]: e.target.checked })}
							/>
							<span>{a.label}</span>
						</label>
					))}
					<ReasonField
						value={why}
						onChange={setWhy}
						label="Rationale (recorded with the decision)"
					/>
					<div className="flex flex-wrap gap-2">
						{(v.allowed_options ?? []).map((o) =>
							o.rework ? (
								<button
									key={o.key}
									type="button"
									className={E.ghostBtn}
									disabled={busy || why.trim().length < 10}
									onClick={() => void decide(o.key, true)}
								>
									{o.title}
								</button>
							) : (
								<button
									key={o.key}
									type="button"
									className={E.limeBtn}
									disabled={
										busy ||
										why.trim().length < 10 ||
										!allAck ||
										!!v.hard_blockers?.length
									}
									onClick={() => void decide(o.key, false)}
								>
									{o.title}
								</button>
							),
						)}
					</div>
				</div>
			) : (
				<Calm>{v.why_not ?? 'You may read this decision but not take it.'}</Calm>
			)}
			<Note msg={msg} />
		</section>
	);
}

// ----------------------------------------------------------------------------------------------- widget pop-up

/** The widget pop-up's extra (budget_inspector): the latest budget cycle the reader may see. */
export function LatestBudgetInspector() {
	const [id, setId] = useState<string | null | undefined>(undefined);
	useEffect(() => {
		call<{ cycle_id: string | null }>(`${API}/latest`)
			.then((x) => setId(x.cycle_id))
			.catch(() => setId(null));
	}, []);
	if (id === undefined) return <Calm>Loading…</Calm>;
	if (!id) return <Calm>No budget cycle you may see yet.</Calm>;
	return <CycleView cycleId={id} />;
}
