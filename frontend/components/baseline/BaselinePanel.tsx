'use client';

/* The Financial Baseline (Step 05 §9–§10) in the project and the Task Cockpit: one card in the Project Space overview
   (prepare, status, open), the Baseline Inspector in a centered glass pop-up (overview · figures · bridge · diagnostics
   · controls · evidence · review) and the review card a Financial Controller or the Head of FP&A acts on in the Task
   Cockpit. It computes no figure: every value is a field of the stored package, money in the package's currency.
   Every human act asks for a reason, is re-checked by the API on the exact content hash, and a failed hard control
   offers no approve route. Not-ready states are calm text. Long content scrolls inside its own box. */

import { useCallback, useEffect, useMemo, useState } from 'react';
import E from '@/components/eclRiskPage/eclRisk.module.css';
import { Dialog, ReasonField } from '@/components/fpa/ui';
import { LineChart, Waterfall, fmt, setMoneySymbol, type Row } from '@/components/packs/charts';
import { plainError } from '@/lib/failText';
import type {
	Action,
	Baseline,
	BaselineListItem,
	Control,
	Finding,
	Lineage,
} from '@/types/baseline';

const API = '/api/finance/baselines';
const newKey = () => `bl-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;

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

const money = (v: number | null | undefined) =>
	v === null || v === undefined ? '—' : fmt(v, 'money');
const sentence = (s: string) =>
	s ? (s.charAt(0) + s.slice(1).toLowerCase().replace(/_/g, ' ')).replace(/\bytd\b/gi, 'YTD') : s;
const MONTH = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const monthLabel = (p: string) => `${MONTH[Number(p.slice(5, 7)) - 1] ?? ''} ${p.slice(0, 4)}`;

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

const statusTone = (s: string): 'plain' | 'warn' | 'bad' | 'ok' =>
	s === 'BLOCKED_HARD' || s === 'REJECTED'
		? 'bad'
		: s === 'ACCEPTED_FOR_TARGETS' || s === 'CERTIFIED'
			? 'ok'
			: s === 'NEEDS_REVIEW' || s === 'SENT_BACK' || s === 'SUPERSEDED'
				? 'warn'
				: 'plain';

function Calm({ children }: { children: React.ReactNode }) {
	return <p className="text-[0.85rem] text-[var(--ff-fg-muted)]">{children}</p>;
}

// ----------------------------------------------------------------------------------------------- Project Space card

export function BaselineCard({
	projectId,
	readOnly = false,
}: {
	projectId: string;
	readOnly?: boolean;
}) {
	const [list, setList] = useState<BaselineListItem[] | null>(null);
	const [canPrepare, setCanPrepare] = useState(false);
	const [note, setNote] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const [open, setOpen] = useState<string | null>(null);

	const load = useCallback(() => {
		call<{ baselines: BaselineListItem[] }>(
			`${API}?project_id=${encodeURIComponent(projectId)}`,
		)
			.then((r) => setList(r.baselines))
			.catch((e: Error) => {
				setList([]);
				setNote(plainError(e));
			});
		call<{ can_prepare: boolean }>(`${API}/options?project_id=${encodeURIComponent(projectId)}`)
			.then((o) => setCanPrepare(o.can_prepare))
			.catch(() => setCanPrepare(false));
	}, [projectId]);
	useEffect(() => {
		load();
	}, [load]);

	const prepare = async () => {
		setBusy(true);
		setNote(null);
		try {
			const r = await call<{ baseline_id: string; existing: boolean; status_label?: string }>(
				`${API}/prepare`,
				{
					project_id: projectId,
					idempotency_key: newKey(),
				},
			);
			setNote(r.existing ? 'The same baseline was prepared before: it is opened.' : null);
			load();
			setOpen(r.baseline_id);
		} catch (e) {
			setNote((e as Error).message);
		} finally {
			setBusy(false);
		}
	};

	const cur = list?.[0];
	return (
		<div
			className={`${E.glassLook} mt-3 rounded-2xl bg-[var(--ff-surface-2)] p-4`}
			aria-label="Financial baseline"
		>
			<div className="flex flex-wrap items-center justify-between gap-2">
				<b className="text-[0.95rem]">Financial baseline</b>
				{cur ? <Pill tone={statusTone(cur.status)}>{cur.status_label}</Pill> : null}
			</div>
			{list === null ? (
				<Calm>Loading…</Calm>
			) : cur ? (
				<p className="mt-1 text-[0.85rem] text-[var(--ff-fg-muted)]">
					Actuals to {cur.cutoff_label} · {sentence(cur.allowed_use_class)} · hard
					controls {cur.control_summary.hard_passed} of {cur.control_summary.hard_total}{' '}
					pass
					{cur.staleness.stale ? ' · baseline requires refresh' : ''} · prepared by{' '}
					<span data-no-translate>{cur.created_by_name}</span>
				</p>
			) : (
				<Calm>
					No financial baseline yet. It fixes what happened up to the closed cutoff before
					targets are set.
				</Calm>
			)}
			{note ? <Calm>{note}</Calm> : null}
			<div className="mt-2 flex flex-wrap gap-2">
				{cur ? (
					<button
						type="button"
						className={E.ghostBtn}
						onClick={() => setOpen(cur.baseline_id)}
					>
						Open baseline
					</button>
				) : null}
				{canPrepare && !readOnly ? (
					<button
						type="button"
						className={E.ghostBtn}
						disabled={busy}
						onClick={() => void prepare()}
					>
						{busy ? 'Preparing…' : cur ? 'Prepare again' : 'Prepare financial baseline'}
					</button>
				) : null}
			</div>
			{open ? (
				<BaselineDialog
					baselineId={open}
					onClose={() => {
						setOpen(null);
						load();
					}}
				/>
			) : null}
		</div>
	);
}

// ----------------------------------------------------------------------------------------------- the inspector

type Tab = 'overview' | 'figures' | 'bridge' | 'diagnostics' | 'controls' | 'evidence' | 'review';
const TABS: { id: Tab; label: string }[] = [
	{ id: 'overview', label: 'Overview' },
	{ id: 'figures', label: 'Figures' },
	{ id: 'bridge', label: 'EBITDA bridge' },
	{ id: 'diagnostics', label: 'Diagnostics' },
	{ id: 'controls', label: 'Controls' },
	{ id: 'evidence', label: 'Evidence & lineage' },
	{ id: 'review', label: 'Review' },
];

export function BaselineDialog({
	baselineId,
	onClose,
}: {
	baselineId: string;
	onClose: () => void;
}) {
	return (
		<Dialog
			title="Financial baseline"
			sub="Closed actuals, checked and versioned"
			onClose={onClose}
			side
		>
			<BaselineInspector baselineId={baselineId} />
		</Dialog>
	);
}

/** The widget pop-up's extra (inspector id baseline_inspector): the organisation's latest package you may see. */
export function LatestBaselineInspector() {
	const [id, setId] = useState<string | null | undefined>(undefined);
	useEffect(() => {
		call<{ baseline_id: string | null }>(`${API}/latest`)
			.then((r) => setId(r.baseline_id))
			.catch(() => setId(null));
	}, []);
	if (id === undefined) return <Calm>Loading…</Calm>;
	if (id === null)
		return (
			<Calm>
				No financial baseline you can see yet: it is prepared from the annual budget
				project.
			</Calm>
		);
	return <BaselineInspector baselineId={id} />;
}

export function BaselineInspector({
	baselineId,
	initialTab = 'overview',
}: {
	baselineId: string;
	initialTab?: Tab;
}) {
	const [b, setB] = useState<Baseline | null>(null);
	const [lineage, setLineage] = useState<Lineage | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const [tab, setTab] = useState<Tab>(initialTab);
	const load = useCallback(() => {
		call<Baseline>(`${API}/${encodeURIComponent(baselineId)}`)
			.then((x) => {
				setMoneySymbol(x.currency);
				setB(x);
			})
			.catch((e: Error) => setErr(plainError(e)));
	}, [baselineId]);
	useEffect(() => {
		load();
	}, [load]);
	useEffect(() => {
		if (tab === 'evidence' && !lineage)
			call<{ lineage: Lineage }>(`${API}/${encodeURIComponent(baselineId)}/lineage`)
				.then((r) => setLineage(r.lineage))
				.catch(() => setLineage([]));
	}, [tab, lineage, baselineId]);

	if (err) return <Calm>{err}</Calm>;
	if (!b) return <Calm>Loading…</Calm>;
	return (
		<div className={`${E.glassLook} flex min-w-0 flex-col gap-3`}>
			<div className="flex flex-wrap items-center gap-2">
				<Pill tone={statusTone(b.status)}>{b.status_label}</Pill>
				<Pill>Actual · closed to {b.cutoff_label}</Pill>
				<Pill tone="warn">
					{b.outlook.status === 'RELEASED'
						? 'Released outlook'
						: 'No approved year-end outlook'}
				</Pill>
				<Pill>{b.provenance.label}</Pill>
				{b.staleness.stale ? <Pill tone="warn">{b.staleness.label}</Pill> : null}
			</div>
			<div
				className="flex gap-1 overflow-x-auto [scrollbar-width:none]"
				role="tablist"
				aria-label="Baseline sections"
			>
				{TABS.map((t) => (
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
			<div className="max-h-[56vh] min-w-0 overflow-auto pr-1" role="tabpanel">
				{tab === 'overview' ? <Overview b={b} /> : null}
				{tab === 'figures' ? <Figures b={b} /> : null}
				{tab === 'bridge' ? <Bridge b={b} /> : null}
				{tab === 'diagnostics' ? (
					<Diagnostics findings={b.diagnostics.findings} method={b.diagnostics.method} />
				) : null}
				{tab === 'controls' ? <Controls controls={b.controls} b={b} /> : null}
				{tab === 'evidence' ? <Evidence b={b} lineage={lineage} /> : null}
				{tab === 'review' ? <Review b={b} onDone={load} /> : null}
			</div>
		</div>
	);
}

function Overview({ b }: { b: Baseline }) {
	const k = Object.fromEntries(b.results.kpis.map((x) => [x.kpi, x]));
	const head = ['revenue', 'ebitda', 'operating_costs', 'net_profit']
		.map((x) => k[x])
		.filter(Boolean);
	const cash = b.results.positions.find((p) => p.kpi === 'cash');
	return (
		<div className="flex flex-col gap-3">
			<p className="text-[0.88rem]">
				{b.scope.entities.length}{' '}
				{b.scope_kind === 'GROUP'
					? 'legal entities (sum, no eliminations)'
					: 'entities you may see'}{' '}
				· {String(b.periods.current_ytd.length)} closed months (
				{monthLabel(b.periods.current_ytd[0])} –{' '}
				{monthLabel(b.periods.current_ytd[b.periods.current_ytd.length - 1])}) compared with
				the same months a year earlier
				{b.comparison_versions.approved_budget
					? ` and the ${b.comparison_versions.approved_budget.name}`
					: ''}
				.
			</p>
			<div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-5">
				{head.map((x) => (
					<div key={x.kpi} className="rounded-2xl bg-[var(--ff-surface-2)] p-3">
						<span className="block text-[0.78rem] text-[var(--ff-fg-muted)]">
							{x.label}
						</span>
						<span className="block text-[1.25rem] font-light tabular-nums">
							{money(x.value)}
						</span>
						{x.vs_budget ? (
							<span
								className={`block text-[0.75rem] ${x.vs_budget.favourable === false ? 'text-[var(--ff-bad-text)]' : 'text-[var(--ff-ok-text)]'}`}
							>
								{(x.vs_budget.delta ?? 0) >= 0 ? '+' : ''}
								{money(x.vs_budget.delta)} vs budget
							</span>
						) : null}
					</div>
				))}
				{cash ? (
					<div className="rounded-2xl bg-[var(--ff-surface-2)] p-3">
						<span className="block text-[0.78rem] text-[var(--ff-fg-muted)]">
							{cash.label}
						</span>
						<span className="block text-[1.25rem] font-light tabular-nums">
							{money(cash.value)}
						</span>
						<span className="block text-[0.75rem] text-[var(--ff-fg-muted)]">
							Balance-sheet position
						</span>
					</div>
				) : null}
			</div>
			<ul className="flex flex-col gap-1 text-[0.82rem] text-[var(--ff-fg-muted)]">
				{b.limitations.map((l) => (
					<li key={l}>· {l}</li>
				))}
				{b.results.unavailable.map((u) => (
					<li key={u.kpi}>
						· {u.label}: {u.reason}
					</li>
				))}
			</ul>
			{b.control_summary.next_issue ? (
				<p className="text-[0.85rem] text-[var(--ff-bad-text)]">
					{b.control_summary.next_issue.title}: {b.control_summary.next_issue.detail}
				</p>
			) : null}
		</div>
	);
}

function Figures({ b }: { b: Baseline }) {
	const rows = useMemo(() => {
		const out: Row[] = [];
		const t = b.results.trend;
		t.periods.forEach((p, i) => {
			const a = t.ebitda.actual[i];
			const bu = t.ebitda.budget[i];
			const py = t.ebitda.prior_year[i];
			if (a !== null && a !== undefined)
				out.push({ x: p, series: 'Actual EBITDA', value: a });
			if (bu !== null && bu !== undefined)
				out.push({ x: p, series: 'Approved budget', value: bu });
			if (py !== null && py !== undefined)
				out.push({ x: p, series: 'Same month last year', value: py });
		});
		return out;
	}, [b]);
	return (
		<div className="flex flex-col gap-3">
			<div className="rounded-2xl bg-[var(--ff-surface-2)] p-3">
				<b className="text-[0.88rem]">EBITDA by month</b>
				<p className="text-[0.75rem] text-[var(--ff-fg-muted)]">
					Closed months only; {b.periods.missing_outlook.map(monthLabel).join(' and ')}{' '}
					have no approved outlook and are not drawn.
				</p>
				<LineChart
					rows={rows}
					f="money"
					order={['Actual EBITDA', 'Approved budget', 'Same month last year']}
					dashed={['Approved budget']}
				/>
			</div>
			<div className="overflow-x-auto rounded-2xl bg-[var(--ff-surface-2)] p-3">
				<table
					className="w-full border-collapse text-[0.82rem]"
					aria-label="Baseline figures"
				>
					<thead>
						<tr className="text-left text-[var(--ff-fg-muted)]">
							<th className="py-1 pr-3 font-medium">Figure</th>
							<th className="py-1 pr-3 text-right font-medium">FY YTD actual</th>
							<th className="py-1 pr-3 text-right font-medium">Approved budget</th>
							<th className="py-1 pr-3 text-right font-medium">
								Last year, same months
							</th>
							<th className="py-1 pr-3 text-right font-medium">Full year</th>
						</tr>
					</thead>
					<tbody>
						{b.results.kpis.map((k) => {
							const pct = k.unit === 'percent';
							const v = (x: number | null) =>
								x === null ? '—' : pct ? `${x.toFixed(1)}%` : money(x);
							return (
								<tr
									key={k.kpi}
									className="border-t border-[var(--ff-border-subtle)] align-top"
								>
									<td className="py-1.5 pr-3">
										<span className="font-medium">{k.label}</span>
										<span className="block text-[0.72rem] text-[var(--ff-fg-muted)]">
											{k.formula}
										</span>
									</td>
									<td className="py-1.5 pr-3 text-right tabular-nums">
										{v(k.value)}
									</td>
									<td className="py-1.5 pr-3 text-right tabular-nums">
										{v(k.budget_ytd)}
									</td>
									<td className="py-1.5 pr-3 text-right tabular-nums">
										{v(k.prior_ytd)}
									</td>
									<td className="py-1.5 pr-3 text-right text-[var(--ff-fg-muted)]">
										Not available
									</td>
								</tr>
							);
						})}
					</tbody>
				</table>
			</div>
		</div>
	);
}

function Bridge({ b }: { b: Baseline }) {
	const br = b.results.bridge;
	const pv = b.results.price_volume;
	return (
		<div className="flex flex-col gap-3">
			<div className="rounded-2xl bg-[var(--ff-surface-2)] p-3">
				<b className="text-[0.88rem]">Approved budget to actual EBITDA, by P&L line</b>
				{br.steps ? (
					<>
						<Waterfall
							rows={br.steps.map((s) => ({
								step: s.step,
								label: s.step,
								value: s.value,
								kind: s.kind,
							}))}
							f="money"
						/>
						<p className="text-[0.75rem] text-[var(--ff-fg-muted)]">
							Each step is actual − budget in its effect on profit (positive is
							favourable). Ties to actual EBITDA within 0.01 (
							{br.status === 'TIED' ? 'tied' : 'not tied'}).
						</p>
					</>
				) : (
					<Calm>{br.reason}</Calm>
				)}
			</div>
			<div className="rounded-2xl bg-[var(--ff-surface-2)] p-3">
				<b className="text-[0.88rem]">Revenue: volume and price against last year</b>
				<Calm>{pv.vs_budget.reason}</Calm>
				<ul className="mt-1 flex flex-col gap-1 text-[0.82rem]">
					{pv.vs_prior_ytd.map((x) => (
						<li key={x.entity_name} data-no-translate>
							<b>{x.entity_name}</b>:{' '}
							{x.status === 'AVAILABLE'
								? `change ${money(x.revenue_change)} = volume ${money(x.volume_effect)} + price ${money(x.price_effect)} + residual ${money(x.residual)}`
								: `not split (${x.reason})`}
						</li>
					))}
				</ul>
			</div>
			<div className="overflow-x-auto rounded-2xl bg-[var(--ff-surface-2)] p-3">
				<b className="text-[0.88rem]">EBITDA by business unit</b>
				<table className="mt-1 w-full text-[0.82rem]" aria-label="EBITDA by business unit">
					<thead>
						<tr className="text-left text-[var(--ff-fg-muted)]">
							<th className="py-1 pr-3 font-medium">Business unit</th>
							<th className="py-1 pr-3 text-right font-medium">Actual</th>
							<th className="py-1 pr-3 text-right font-medium">Budget</th>
							<th className="py-1 pr-3 text-right font-medium">Last year</th>
						</tr>
					</thead>
					<tbody>
						{b.results.by_bu.map((r) => (
							<tr key={r.bu_id} className="border-t border-[var(--ff-border-subtle)]">
								<td className="py-1 pr-3" data-no-translate>
									{r.bu_name}
								</td>
								<td className="py-1 pr-3 text-right tabular-nums">
									{money(r.ebitda)}
								</td>
								<td className="py-1 pr-3 text-right tabular-nums">
									{money(r.ebitda_budget)}
								</td>
								<td className="py-1 pr-3 text-right tabular-nums">
									{money(r.ebitda_prior)}
								</td>
							</tr>
						))}
					</tbody>
				</table>
			</div>
		</div>
	);
}

const CLASS_LABEL: Record<string, string> = {
	VERIFIED_CALCULATION: 'Verified calculation',
	VERIFIED_SOURCE_FACT: 'Source fact',
	HYPOTHESIS: 'AI hypothesis · needs verification',
};

function Diagnostics({ findings, method }: { findings: Finding[]; method: string }) {
	if (!findings.length)
		return <Calm>No finding: nothing material moved and every control passed.</Calm>;
	return (
		<div className="flex flex-col gap-2">
			<p className="text-[0.75rem] text-[var(--ff-fg-muted)]">{method}</p>
			<ol className="flex flex-col gap-2">
				{findings.map((f, i) => (
					<li
						key={f.id}
						className="rounded-2xl bg-[var(--ff-surface-2)] p-3 text-[0.84rem]"
					>
						<div className="flex flex-wrap items-center gap-2">
							<b>
								{i + 1}. {f.title}
							</b>
							<Pill tone={f.severity === 'hard' ? 'bad' : 'plain'}>
								{CLASS_LABEL[f.classification] ?? f.classification}
							</Pill>
						</div>
						<p className="mt-1">{f.statement}</p>
						{f.hypotheses.map((h) => (
							<p key={h} className="mt-1 text-[var(--ff-fg-muted)]">
								Hypothesis: {h}
							</p>
						))}
						{f.method ? (
							<p className="mt-1 text-[0.75rem] text-[var(--ff-fg-muted)]">
								{f.method}
							</p>
						) : null}
						<p className="mt-1 text-[0.75rem] text-[var(--ff-fg-muted)]">
							{f.suggested_owner_role} · {f.suggested_next_action}
							{f.needed_evidence.length
								? ` · needs: ${f.needed_evidence.join('; ')}`
								: ''}
						</p>
					</li>
				))}
			</ol>
		</div>
	);
}

const OUTCOME: Record<string, string> = {
	PASS: 'Passed',
	FAILED: 'Failed',
	WARN: 'Warning',
	NOT_AVAILABLE: 'Not available',
	NOT_APPLICABLE: 'Not applicable',
};

function Controls({ controls, b }: { controls: Control[]; b: Baseline }) {
	return (
		<div className="flex flex-col gap-2">
			<p className="text-[0.85rem]">
				{b.control_summary.hard_passed} of {b.control_summary.hard_total} hard controls
				pass. A failed hard control has no approve route for anybody; a disclosed absence is
				a limitation, not a pass.
			</p>
			<ul className="flex flex-col gap-1">
				{controls.map((c) => (
					<li
						key={c.id}
						className="rounded-xl bg-[var(--ff-surface-2)] px-3 py-2 text-[0.82rem]"
					>
						<div className="flex flex-wrap items-center gap-2">
							<b>{c.title}</b>
							<Pill
								tone={
									c.outcome === 'FAILED'
										? 'bad'
										: c.outcome === 'PASS'
											? 'ok'
											: 'plain'
								}
							>
								{OUTCOME[c.outcome]}
							</Pill>
							<span className="text-[0.72rem] text-[var(--ff-fg-muted)]">
								{sentence(c.severity)}
							</span>
						</div>
						<p className="mt-0.5 text-[var(--ff-fg-muted)]">{c.detail}</p>
						{c.affected.length ? (
							<p
								className="mt-0.5 text-[0.75rem] text-[var(--ff-bad-text)]"
								data-no-translate
							>
								{c.affected.slice(0, 6).join(' · ')}
							</p>
						) : null}
					</li>
				))}
			</ul>
		</div>
	);
}

function Evidence({ b, lineage }: { b: Baseline; lineage: Lineage | null }) {
	return (
		<div className="flex flex-col gap-2 text-[0.82rem]">
			<ol className="flex flex-col gap-1">
				{(lineage ?? []).map((l, i) => (
					<li
						key={`${l.step}-${i}`}
						className="rounded-xl bg-[var(--ff-surface-2)] px-3 py-2"
					>
						<b>{l.step}</b> · {l.label}
						{l.detail ? (
							<span className="block text-[var(--ff-fg-muted)]">{l.detail}</span>
						) : null}
					</li>
				))}
			</ol>
			<p className="text-[var(--ff-fg-muted)]">
				Package {b.baseline_id} · content {b.content_hash.slice(7, 19)} · sources{' '}
				{b.source_hash.slice(7, 19)} · prepared by{' '}
				<span data-no-translate>{b.created_by_name}</span>
			</p>
			<ul className="flex flex-col gap-1">
				{b.control_runs.map((r) => (
					<li key={r.id} className="text-[var(--ff-fg-muted)]">
						Control run {r.run_no} ({sentence(r.trigger)}): {sentence(r.verdict)} ·{' '}
						{r.source_current ? 'sources current' : 'sources changed'}
					</li>
				))}
			</ul>
		</div>
	);
}

// ----------------------------------------------------------------------------------------------- the human acts

function Review({ b, onDone }: { b: Baseline; onDone: () => void }) {
	return (
		<div className="flex flex-col gap-3">
			<ol className="flex flex-col gap-1 text-[0.82rem]">
				{b.decisions.length ? (
					b.decisions.map((d) => (
						<li key={d.id} className="rounded-xl bg-[var(--ff-surface-2)] px-3 py-2">
							<b>{sentence(d.kind)}</b> by{' '}
							<span data-no-translate>{d.actor_name}</span>
							{d.reason.replace(/\.$/, '').toLowerCase() ===
							sentence(d.kind).toLowerCase()
								? null
								: ` · ${d.reason}`}
							{d.decision_owner_name ? (
								<span className="block text-[var(--ff-fg-muted)]">
									Next: <span data-no-translate>{d.decision_owner_name}</span>
								</span>
							) : null}
						</li>
					))
				) : (
					<Calm>No review yet.</Calm>
				)}
			</ol>
			<ReviewActions b={b} onDone={onDone} />
		</div>
	);
}

/** The acts this reader may take now (the API decides; the screen shows only what it allows). */
export function ReviewActions({ b, onDone }: { b: Baseline; onDone: () => void }) {
	const [reason, setReason] = useState('');
	const [ack, setAck] = useState(false);
	const [msg, setMsg] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const act = (k: string) => b.actions[k] as Action | undefined;
	const go = async (path: string, body: Record<string, unknown>) => {
		setBusy(true);
		setMsg(null);
		try {
			const r = await call<{ next?: string }>(`${API}/${b.baseline_id}/${path}`, {
				...body,
				expected_content_hash: b.content_hash,
				idempotency_key: newKey(),
			});
			setMsg(r.next ?? 'Recorded.');
			setReason('');
			onDone();
		} catch (e) {
			setMsg((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	const ytd = b.allowed_use_class === 'YTD_ONLY';
	const short = reason.trim().length < 10;
	const submit = act('submit');
	const certify = act('certify');
	const accept = act('accept');
	return (
		<div className="flex flex-col gap-2 rounded-2xl bg-[var(--ff-surface-2)] p-3">
			{b.status === 'BLOCKED_HARD' ? (
				<p className="text-[0.85rem] text-[var(--ff-bad-text)]">
					Financial reconciliation blocked: acceptance is unavailable. Request a
					correction from the data owner and prepare again.
				</p>
			) : null}
			{submit?.allowed ? (
				<button
					type="button"
					className={E.limeBtn}
					disabled={busy}
					onClick={() => void go('submit-review', {})}
				>
					Submit for certification
				</button>
			) : null}
			{certify?.allowed || accept?.allowed ? (
				<>
					<ReasonField value={reason} onChange={setReason} />
					{accept?.allowed && ytd ? (
						<label className="flex items-start gap-2 text-[0.82rem]">
							<input
								type="checkbox"
								checked={ack}
								onChange={(e) => setAck(e.target.checked)}
							/>
							<span>
								I accept a YTD-only reference:{' '}
								{b.outlook.missing_periods.map(monthLabel).join(' and ')} stay
								explicit gaps and no FY{b.fiscal_year} full-year figure is formed.
							</span>
						</label>
					) : null}
					<div className="flex flex-wrap gap-2">
						{certify?.allowed ? (
							<>
								<button
									type="button"
									className={E.limeBtn}
									disabled={busy || short}
									onClick={() =>
										void go('certification', {
											route: 'CERTIFY',
											reason,
											acknowledge_findings: true,
										})
									}
								>
									Certify actuals
								</button>
								<button
									type="button"
									className={E.ghostBtn}
									disabled={busy || short}
									onClick={() =>
										void go('certification', { route: 'SEND_BACK', reason })
									}
								>
									Send back
								</button>
							</>
						) : null}
						{accept?.allowed ? (
							<>
								<button
									type="button"
									className={E.limeBtn}
									disabled={busy || short || (ytd && !ack)}
									onClick={() =>
										void go('decision', {
											route: 'ACCEPT_FOR_TARGETS',
											reason,
											acknowledge_ytd_only: ytd ? ack : false,
										})
									}
								>
									Accept for targets
								</button>
								<button
									type="button"
									className={E.ghostBtn}
									disabled={busy || short}
									onClick={() =>
										void go('decision', { route: 'SEND_BACK', reason })
									}
								>
									Send back
								</button>
								<button
									type="button"
									className={E.ghostBtn}
									disabled={busy || short}
									onClick={() => void go('decision', { route: 'REJECT', reason })}
								>
									Reject
								</button>
							</>
						) : null}
					</div>
				</>
			) : null}
			{!submit?.allowed && !certify?.allowed && !accept?.allowed ? (
				<Calm>
					{b.status === 'ACCEPTED_FOR_TARGETS'
						? 'Accepted for targets: target setting may use this exact version. No target or budget is approved here.'
						: (certify?.reason ??
							accept?.reason ??
							'Nothing for you to do on this baseline now.')}
				</Calm>
			) : null}
			{msg && b.status !== 'ACCEPTED_FOR_TARGETS' ? (
				<p className="text-[0.85rem]" role="status">
					{msg}
				</p>
			) : null}
		</div>
	);
}

/** In the Task Cockpit: the baseline a certification or acceptance task is about, with its acts. */
export function BaselineTaskCard({ baselineId }: { baselineId: string }) {
	const [open, setOpen] = useState(false);
	return (
		<div className={`${E.glassLook} mt-3 rounded-2xl bg-[var(--ff-surface-2)] p-3`}>
			<div className="flex flex-wrap items-center justify-between gap-2">
				<b className="text-[0.9rem]">Financial baseline under review</b>
				<button type="button" className={E.ghostBtn} onClick={() => setOpen(true)}>
					Open baseline
				</button>
			</div>
			<BaselineInspector baselineId={baselineId} initialTab="review" />
			{open ? (
				<BaselineDialog baselineId={baselineId} onClose={() => setOpen(false)} />
			) : null}
		</div>
	);
}
