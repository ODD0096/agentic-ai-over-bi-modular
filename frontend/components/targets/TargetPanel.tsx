'use client';

/* Target Processing (Step 06 §11) in the project, the widget pop-up and the Task Cockpit: the Project Space card
   (status, open, create once the baseline is accepted), the Target Studio in a centered glass pop-up (targets ·
   allocation · assumptions · controls & evidence · revisions) and the G1 approval card the Head of FP&A acts on. It
   computes no figure: every value is a field of the stored revision or of the comparisons the API derives, money in
   the package's currency. Every write names the revision it was made on; a refusal reads as the API's sentence.
   G1 itself is a Work approval bound to the exact content hash — nothing here approves a budget. */

import { useCallback, useEffect, useMemo, useState } from 'react';
import E from '@/components/eclRiskPage/eclRisk.module.css';
import { Dialog, ReasonField } from '@/components/fpa/ui';
import { Bars, fmt, setMoneySymbol, type Row } from '@/components/packs/charts';
import { plainError } from '@/lib/failText';
import type {
	Allocation,
	ApprovalView,
	Assumption,
	Check,
	Comparison,
	ProjectTargets,
	Target,
	TargetPackage,
} from '@/types/targets';

const API = '/api/targets/v1';
const newKey = () => `tp-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;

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
const MONTH = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const monthLabel = (p: string) => `${MONTH[Number(p.slice(5, 7)) - 1] ?? ''} ${p.slice(0, 4)}`;
const shortHash = (h: string) => `${h.replace('sha256:', '').slice(0, 12)}…`;
const moneyIn = (ccy: string | undefined) => {
	if (ccy) setMoneySymbol(`${ccy} `);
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
	s === 'APPROVED_FOR_BUDGET_SUBMISSIONS' || s === 'READY_FOR_REVIEW'
		? 'ok'
		: s === 'CALCULATED' || s === 'STALE'
			? 'bad'
			: s === 'RETURNED_FOR_REWORK' || s === 'SUPERSEDED'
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

// ----------------------------------------------------------------------------------------------- Project Space card

export function TargetCard({
	projectId,
	readOnly = false,
}: {
	projectId: string;
	readOnly?: boolean;
}) {
	const [v, setV] = useState<ProjectTargets | null>(null);
	const [note, setNote] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const [open, setOpen] = useState<string | null>(null);
	const load = useCallback(() => {
		call<ProjectTargets>(`${API}/projects/${encodeURIComponent(projectId)}`)
			.then(setV)
			.catch(() => setV({ project_id: projectId, applies: false }));
	}, [projectId]);
	useEffect(() => {
		load();
	}, [load]);
	if (!v || !v.applies) return null;
	const pkg = v.package;
	const create = async () => {
		setBusy(true);
		setNote(null);
		try {
			const r = await call<TargetPackage>(`${API}/packages`, {
				project_id: projectId,
				idempotency_key: newKey(),
			});
			load();
			setOpen(r.package_id);
		} catch (e) {
			setNote((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	return (
		<div
			className={`${E.glassLook} mt-3 rounded-2xl bg-[var(--ff-surface-2)] p-4`}
			aria-label="Financial targets"
		>
			<div className="flex flex-wrap items-center justify-between gap-2">
				<b className="text-[0.95rem]">Financial targets FY{v.fiscal_year}</b>
				{pkg ? <Pill tone={tone(pkg.status)}>{pkg.status_label}</Pill> : null}
			</div>
			{pkg ? (
				<p className="mt-1 text-[0.85rem] text-[var(--ff-fg-muted)]">
					Revision {pkg.revision} · {pkg.calendar.label} · on the{' '}
					{pkg.baseline.use_class === 'YTD_ONLY' ? 'year-to-date' : 'full-year'} baseline
					· last change by <span data-no-translate>{pkg.created_by_name}</span>
				</p>
			) : v.package_hidden ? (
				<Calm>{v.package_hidden}</Calm>
			) : v.baseline?.accepted ? (
				<Calm>
					No target package yet. It holds the FY{v.fiscal_year} targets, their allocation
					and the checks the Head of FP&A approves at G1.
				</Calm>
			) : (
				<Calm>
					Targets are set once the financial baseline is accepted for targets.{' '}
					{v.baseline?.reason ?? ''}
				</Calm>
			)}
			<Note msg={note} />
			<div className="mt-2 flex flex-wrap gap-2">
				{pkg ? (
					<button
						type="button"
						className={E.ghostBtn}
						onClick={() => setOpen(pkg.package_id)}
					>
						Open target studio
					</button>
				) : null}
				{v.can_create && !readOnly ? (
					<button
						type="button"
						className={E.ghostBtn}
						disabled={busy}
						onClick={() => void create()}
					>
						{busy ? 'Opening…' : 'Set financial targets'}
					</button>
				) : null}
			</div>
			{open ? (
				<TargetStudioDialog
					packageId={open}
					onClose={() => {
						setOpen(null);
						load();
					}}
				/>
			) : null}
		</div>
	);
}

// ----------------------------------------------------------------------------------------------- the studio

type Tab = 'targets' | 'allocation' | 'assumptions' | 'controls' | 'revisions';
const TABS: { id: Tab; label: string }[] = [
	{ id: 'targets', label: 'Targets' },
	{ id: 'allocation', label: 'Allocation' },
	{ id: 'assumptions', label: 'Assumptions' },
	{ id: 'controls', label: 'Controls & evidence' },
	{ id: 'revisions', label: 'Revisions & G1' },
];

export function TargetStudioDialog({
	packageId,
	onClose,
}: {
	packageId: string;
	onClose: () => void;
}) {
	return (
		<Dialog
			title="Target studio"
			sub="Proposed targets until the Head of FP&A approves them at G1"
			onClose={onClose}
			side
		>
			<TargetStudio packageId={packageId} />
		</Dialog>
	);
}

/** The widget pop-up's extra (target_inspector / allocation_inspector): the latest package the reader may see. */
export function LatestTargetInspector({ tab = 'targets' }: { tab?: Tab }) {
	const [id, setId] = useState<string | null | undefined>(undefined);
	useEffect(() => {
		call<{ package_id: string | null }>(`${API}/latest`)
			.then((r) => setId(r.package_id))
			.catch(() => setId(null));
	}, []);
	if (id === undefined) return <Calm>Loading…</Calm>;
	if (id === null)
		return (
			<Calm>
				No target package you can see yet: it is set in the annual budget&apos;s
				target-setting project.
			</Calm>
		);
	return <TargetStudio packageId={id} initialTab={tab} />;
}

export function TargetStudio({
	packageId,
	initialTab = 'targets',
}: {
	packageId: string;
	initialTab?: Tab;
}) {
	const [p, setP] = useState<TargetPackage | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const [tab, setTab] = useState<Tab>(initialTab);
	const load = useCallback(() => {
		call<TargetPackage>(`${API}/packages/${encodeURIComponent(packageId)}`)
			.then((x) => {
				moneyIn(x.currency);
				setP(x);
				setErr(null);
			})
			.catch((e: Error) => setErr(plainError(e)));
	}, [packageId]);
	useEffect(() => {
		load();
	}, [load]);
	if (err) return <Calm>{err}</Calm>;
	if (!p) return <Calm>Loading…</Calm>;
	return (
		<div className={`${E.glassLook} flex min-w-0 flex-col gap-3`}>
			<div className="flex flex-wrap items-center gap-2">
				<Pill tone={tone(p.status)}>{p.status_label}</Pill>
				<Pill>Targets {p.calendar.label}</Pill>
				<Pill tone={p.baseline.use_class === 'YTD_ONLY' ? 'warn' : 'plain'}>
					Baseline {p.baseline.covered_label ?? `to ${monthLabel(p.baseline.cutoff)}`}
					{p.baseline.use_class === 'YTD_ONLY' ? ' · year to date only' : ''}
				</Pill>
				{p.calculation?.financial ? (
					<Pill
						tone={
							p.calculation.financial.status === 'FINANCIALLY_VERIFIED'
								? 'ok'
								: 'warn'
						}
					>
						{p.calculation.financial.label}
					</Pill>
				) : null}
			</div>
			<div
				className="flex gap-1 overflow-x-auto [scrollbar-width:none]"
				role="tablist"
				aria-label="Target studio sections"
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
				{tab === 'targets' ? <Targets p={p} onDone={load} /> : null}
				{tab === 'allocation' ? <Allocations p={p} onDone={load} /> : null}
				{tab === 'assumptions' ? <Assumptions p={p} onDone={load} /> : null}
				{tab === 'controls' ? <Controls p={p} onDone={load} /> : null}
				{tab === 'revisions' ? <Revisions p={p} onDone={load} /> : null}
			</div>
		</div>
	);
}

function firstBasis(c: Comparison | undefined) {
	return c?.rows.find((r) => r.status === 'AVAILABLE' && r.comparable_as_annual) ?? null;
}

export function TargetKpis({ p }: { p: TargetPackage }) {
	const cmp = new Map((p.comparisons ?? []).map((c) => [c.metric_id, c]));
	return (
		<div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
			{p.targets
				.filter((t) => t.headline)
				.map((t) => {
					const b = firstBasis(cmp.get(t.metric_id));
					return (
						<div key={t.metric_id} className="rounded-2xl bg-[var(--ff-surface-2)] p-3">
							<span className="block text-[0.78rem] text-[var(--ff-fg-muted)]">
								{t.label}
							</span>
							<span className="block text-[1.25rem] font-light tabular-nums">
								{t.value === null ? 'Not set' : money(t.value)}
							</span>
							<span className="block text-[0.75rem] text-[var(--ff-fg-muted)]">
								{t.aggregation === 'LAST_STOCK'
									? 'Closing position'
									: 'Annual flow'}
								{b && t.value !== null
									? ` · ${Number(b.delta) >= 0 ? '+' : ''}${money(b.delta)} vs ${b.label}${b.growth_pct !== null ? ` (${b.growth_pct > 0 ? '+' : ''}${b.growth_pct}%)` : ''}`
									: ''}
							</span>
						</div>
					);
				})}
		</div>
	);
}

function Targets({ p, onDone }: { p: TargetPackage; onDone: () => void }) {
	const editable = !!p.actions?.edit.allowed;
	const [vals, setVals] = useState<Record<string, string>>({});
	const [reason, setReason] = useState('');
	const [msg, setMsg] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const settable = p.targets;
	const changed = settable
		.filter((t) => vals[t.metric_id] !== undefined && vals[t.metric_id] !== (t.value ?? ''))
		.map((t) => ({
			metric_id: t.metric_id,
			value: vals[t.metric_id] === '' ? null : vals[t.metric_id],
		}));
	const save = async () => {
		setBusy(true);
		setMsg(null);
		try {
			await call(`${API}/packages/${p.package_id}/targets:save`, {
				expected_revision: p.revision,
				targets: changed,
				reason,
				idempotency_key: newKey(),
			});
			setVals({});
			setReason('');
			setMsg('Saved as a new revision. Calculate it to see its controls.');
			onDone();
		} catch (e) {
			setMsg((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	return (
		<div className="flex flex-col gap-3">
			<TargetKpis p={p} />
			<p className="text-[0.82rem] text-[var(--ff-fg-muted)]">
				{p.derived.ebitda_margin_label}:{' '}
				{p.derived.ebitda_margin_pct === null
					? 'not formed'
					: `${p.derived.ebitda_margin_pct}%`}
			</p>
			<ComparisonList comparisons={p.comparisons ?? []} />
			{editable ? (
				<div className="flex flex-col gap-2 rounded-2xl bg-[var(--ff-surface-2)] p-3">
					<b className="text-[0.88rem]">Change targets (in {p.currency}, to the cent)</b>
					<div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
						{settable.map((t) => (
							<label key={t.metric_id} className="flex flex-col gap-1 text-[0.82rem]">
								<span>{t.label}</span>
								<input
									className="rounded-xl border border-[var(--ff-border,#ddd)] bg-[var(--ff-surface)] px-3 py-2 tabular-nums"
									inputMode="decimal"
									placeholder={t.value === null ? 'Not set' : t.value}
									value={vals[t.metric_id] ?? t.value ?? ''}
									onChange={(e) =>
										setVals({ ...vals, [t.metric_id]: e.target.value.trim() })
									}
								/>
							</label>
						))}
					</div>
					<ReasonField value={reason} onChange={setReason} />
					<button
						type="button"
						className={E.limeBtn}
						disabled={busy || !changed.length || reason.trim().length < 10}
						onClick={() => void save()}
					>
						Save targets
					</button>
				</div>
			) : (
				<Calm>{p.actions?.edit.why ?? 'This revision is read-only.'}</Calm>
			)}
			<Note msg={msg} />
		</div>
	);
}

function ComparisonList({ comparisons }: { comparisons: Comparison[] }) {
	const shown = comparisons.filter((c) => c.rows.length);
	if (!shown.length) return null;
	return (
		<div className="flex flex-col gap-2">
			{shown.map((c) => (
				<div
					key={c.metric_id}
					className="rounded-2xl bg-[var(--ff-surface-2)] p-3 text-[0.82rem]"
				>
					<b>{c.label}</b>
					<ul className="mt-1 flex flex-col gap-1">
						{c.rows.map((r) => (
							<li key={r.basis} className="flex flex-wrap justify-between gap-2">
								<span>
									{r.label}
									{r.note ? (
										<span className="block text-[var(--ff-fg-muted)]">
											{r.note}
										</span>
									) : null}
								</span>
								<span className="tabular-nums">
									{r.status === 'DATA_MISSING' ? 'Missing' : money(r.value)}
									{r.delta !== null ? (
										<span
											className={
												r.favourable === false
													? ' text-[var(--ff-bad-text)]'
													: r.favourable
														? ' text-[var(--ff-ok-text)]'
														: ''
											}
										>
											{' '}
											· {Number(r.delta) >= 0 ? '+' : ''}
											{money(r.delta)}
											{r.growth_pct !== null
												? ` (${r.growth_pct > 0 ? '+' : ''}${r.growth_pct}%)`
												: ''}
										</span>
									) : null}
								</span>
							</li>
						))}
					</ul>
				</div>
			))}
		</div>
	);
}

const METHODS = [
	{ id: 'PRIOR_YTD_SHARE', label: 'Share of closed year-to-date actuals' },
	{ id: 'EQUAL', label: 'Equal split (management choice)' },
	{ id: 'MANUAL_WEIGHTS', label: 'Weights per business unit' },
	{ id: 'MANUAL_AMOUNTS', label: 'Amounts per business unit' },
];

function AllocationView({ a, unitName }: { a: Allocation; unitName: (id: string) => string }) {
	const rows: Row[] = a.children.map((c) => ({
		label: unitName(c.bu_id),
		value: Number(c.value),
	}));
	return (
		<div className="flex flex-col gap-2">
			<p className="text-[0.82rem] text-[var(--ff-fg-muted)]">
				{a.method_label} · sum {money(a.sum_children)}
				{a.group_adjustment ? ` + adjustment ${money(a.group_adjustment.amount)}` : ''} ·
				residual {money(a.residual)}
				{a.rationale ? ` · “${a.rationale}”` : ''}
			</p>
			<Bars rows={rows} f="money" />
			{a.excluded.map((x) => (
				<Calm key={x.bu_id}>
					{x.name} excluded: {x.reason}
				</Calm>
			))}
		</div>
	);
}

function Allocations({ p, onDone }: { p: TargetPackage; onDone: () => void }) {
	const additive = p.targets.filter((t) => t.aggregation === 'SUM_FLOW');
	const [metric, setMetric] = useState(additive[0]?.metric_id ?? 'REV_FY');
	const [method, setMethod] = useState('PRIOR_YTD_SHARE');
	const [per, setPer] = useState<Record<string, string>>({});
	const [rationale, setRationale] = useState('');
	const [reason, setReason] = useState('');
	const [preview, setPreview] = useState<Allocation | null>(null);
	const [msg, setMsg] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const t = additive.find((x) => x.metric_id === metric) as Target | undefined;
	const names = useMemo(
		() => new Map(p.scope.units.map((u) => [u.bu_id, u.name])),
		[p.scope.units],
	);
	const unitName = (id: string) => names.get(id) ?? 'A business unit';
	const body = () => ({
		expected_revision: p.revision,
		metric_id: metric,
		method,
		rationale: rationale || undefined,
		...(method === 'MANUAL_WEIGHTS' ? { weights: per } : {}),
		...(method === 'MANUAL_AMOUNTS' ? { amounts: per } : {}),
	});
	const run = async (save: boolean) => {
		setBusy(true);
		setMsg(null);
		try {
			if (save) {
				await call(`${API}/packages/${p.package_id}/allocations:save`, {
					...body(),
					reason,
					idempotency_key: newKey(),
				});
				setMsg('Allocation saved as a new revision.');
				setPreview(null);
				setReason('');
				onDone();
			} else {
				const r = await call<{ allocation: Allocation }>(
					`${API}/packages/${p.package_id}/allocations:preview`,
					body(),
				);
				setPreview(r.allocation);
			}
		} catch (e) {
			setMsg((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	return (
		<div className="flex flex-col gap-3">
			<label className="flex flex-col gap-1 text-[0.82rem]">
				<span>Target</span>
				<select
					className="rounded-xl bg-[var(--ff-surface)] px-3 py-2"
					value={metric}
					onChange={(e) => {
						setMetric(e.target.value);
						setPreview(null);
					}}
				>
					{additive.map((x) => (
						<option key={x.metric_id} value={x.metric_id}>
							{x.label}
						</option>
					))}
				</select>
			</label>
			{t ? (
				<p className="text-[0.85rem]">
					Group {t.value === null ? 'not set' : money(t.value)} · {t.allocation_state}
				</p>
			) : null}
			{t?.allocation ? (
				<AllocationView a={t.allocation} unitName={unitName} />
			) : (
				<Calm>Not allocated yet.</Calm>
			)}
			<p className="text-[0.78rem] text-[var(--ff-fg-muted)]">
				Closing cash and the EBITDA margin are not split: they follow from the group totals.
			</p>
			{p.actions?.edit.allowed && t && t.value !== null ? (
				<div className="flex flex-col gap-2 rounded-2xl bg-[var(--ff-surface-2)] p-3">
					<b className="text-[0.88rem]">
						Allocate{' '}
						{/^[A-Z]{2}/.test(t.label)
							? t.label
							: t.label.charAt(0).toLowerCase() + t.label.slice(1)}
					</b>
					<select
						className="rounded-xl bg-[var(--ff-surface)] px-3 py-2 text-[0.85rem]"
						value={method}
						onChange={(e) => {
							setMethod(e.target.value);
							setPer({});
							setPreview(null);
						}}
						aria-label="Allocation method"
					>
						{METHODS.map((m) => (
							<option key={m.id} value={m.id}>
								{m.label}
							</option>
						))}
					</select>
					{method === 'MANUAL_WEIGHTS' || method === 'MANUAL_AMOUNTS' ? (
						<div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
							{p.scope.units.map((u) => (
								<label key={u.bu_id} className="flex flex-col gap-1 text-[0.82rem]">
									<span>
										{u.name}
										{method === 'MANUAL_WEIGHTS'
											? ' · weight 0–1'
											: ` · ${p.currency}`}
									</span>
									<input
										className="rounded-xl bg-[var(--ff-surface)] px-3 py-2 tabular-nums"
										inputMode="decimal"
										value={per[u.bu_id] ?? ''}
										onChange={(e) =>
											setPer({ ...per, [u.bu_id]: e.target.value.trim() })
										}
									/>
								</label>
							))}
						</div>
					) : null}
					{method !== 'PRIOR_YTD_SHARE' ? (
						<ReasonField
							value={rationale}
							onChange={setRationale}
							label="Why this split (shown to the Head of FP&A)"
						/>
					) : null}
					<div className="flex flex-wrap gap-2">
						<button
							type="button"
							className={E.ghostBtn}
							disabled={busy}
							onClick={() => void run(false)}
						>
							Preview
						</button>
					</div>
					{preview ? (
						<>
							<AllocationView a={preview} unitName={unitName} />
							<ReasonField value={reason} onChange={setReason} />
							<button
								type="button"
								className={E.limeBtn}
								disabled={busy || reason.trim().length < 10}
								onClick={() => void run(true)}
							>
								Save allocation
							</button>
						</>
					) : null}
				</div>
			) : null}
			<Note msg={msg} />
		</div>
	);
}

function Assumptions({ p, onDone }: { p: TargetPackage; onDone: () => void }) {
	const [draft, setDraft] = useState({
		kind: 'NOTE',
		label: '',
		driver_ref: '',
		unit: '',
		value: '',
		source: '',
	});
	const [reason, setReason] = useState('');
	const [msg, setMsg] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const save = async () => {
		setBusy(true);
		setMsg(null);
		const keep = p.assumptions.map((a: Assumption) => ({
			kind: a.kind,
			label: a.label,
			driver_ref: a.driver_ref ?? undefined,
			entity_id: a.entity_id ?? undefined,
			value: a.value ?? undefined,
			unit: a.unit ?? undefined,
			owner_role: a.owner_role ?? undefined,
			source: a.source ?? undefined,
			rationale: a.rationale ?? undefined,
		}));
		const add = Object.fromEntries(Object.entries(draft).filter(([, v]) => v !== ''));
		try {
			await call(`${API}/packages/${p.package_id}/assumptions:save`, {
				expected_revision: p.revision,
				assumptions: [...keep, add],
				reason,
				idempotency_key: newKey(),
			});
			setDraft({ kind: 'NOTE', label: '', driver_ref: '', unit: '', value: '', source: '' });
			setReason('');
			setMsg('Assumption recorded in a new revision.');
			onDone();
		} catch (e) {
			setMsg((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	return (
		<div className="flex flex-col gap-3">
			{p.assumptions.length ? (
				<ul className="flex flex-col gap-1 text-[0.82rem]">
					{p.assumptions.map((a) => (
						<li key={a.key} className="rounded-xl bg-[var(--ff-surface-2)] px-3 py-2">
							<b>{a.label}</b>
							{a.value !== null ? ` · ${a.value} ${a.unit ?? ''}` : ''}
							<span className="block text-[var(--ff-fg-muted)]">
								Management assumption · no verified numeric impact
								{a.source ? ` · source: ${a.source}` : ''}
							</span>
						</li>
					))}
				</ul>
			) : (
				<Calm>No assumption recorded yet.</Calm>
			)}
			{p.actions?.edit.allowed ? (
				<div className="flex flex-col gap-2 rounded-2xl bg-[var(--ff-surface-2)] p-3 text-[0.82rem]">
					<select
						className="rounded-xl bg-[var(--ff-surface)] px-3 py-2"
						value={draft.kind}
						onChange={(e) => setDraft({ ...draft, kind: e.target.value })}
						aria-label="Kind of assumption"
					>
						<option value="NOTE">Note</option>
						<option value="POLICY">Policy</option>
						<option value="DRIVER">Driver (needs its unit)</option>
					</select>
					{(['label', 'driver_ref', 'value', 'unit', 'source'] as const)
						.filter(
							(k) =>
								draft.kind === 'DRIVER' ||
								!['driver_ref', 'value', 'unit'].includes(k),
						)
						.map((k) => (
							<input
								key={k}
								className="rounded-xl bg-[var(--ff-surface)] px-3 py-2"
								placeholder={
									{
										label: 'What is assumed',
										driver_ref: 'Driver (e.g. crude production)',
										value: 'Value',
										unit: 'Unit (e.g. kbbl/d)',
										source: 'Source',
									}[k]
								}
								value={draft[k]}
								onChange={(e) => setDraft({ ...draft, [k]: e.target.value })}
							/>
						))}
					<ReasonField value={reason} onChange={setReason} />
					<button
						type="button"
						className={E.limeBtn}
						disabled={
							busy || draft.label.trim().length < 3 || reason.trim().length < 10
						}
						onClick={() => void save()}
					>
						Record assumption
					</button>
				</div>
			) : null}
			<Note msg={msg} />
		</div>
	);
}

function CheckList({ checks }: { checks: Check[] }) {
	const order = [...checks].sort(
		(a, b) => (a.severity === 'HARD' ? 0 : 1) - (b.severity === 'HARD' ? 0 : 1),
	);
	return (
		<ul className="flex flex-col gap-1 text-[0.82rem]">
			{order.map((c) => (
				<li key={c.id} className="rounded-xl bg-[var(--ff-surface-2)] px-3 py-2">
					<span
						className={
							c.outcome === 'FAIL'
								? c.severity === 'HARD'
									? 'text-[var(--ff-bad-text)]'
									: 'text-[var(--ff-warn-text)]'
								: ''
						}
					>
						{c.outcome === 'PASS' ? '✓' : c.outcome === 'FAIL' ? '!' : '–'} {c.title}
					</span>
					<span className="block text-[var(--ff-fg-muted)]">
						{c.severity === 'HARD' ? 'Hard control' : 'Advisory'} · {c.detail}
					</span>
				</li>
			))}
		</ul>
	);
}

function Controls({ p, onDone }: { p: TargetPackage; onDone: () => void }) {
	const [msg, setMsg] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const calc = async () => {
		setBusy(true);
		setMsg(null);
		try {
			await call(`${API}/packages/${p.package_id}/calculate`, {
				expected_revision: p.revision,
			});
			onDone();
		} catch (e) {
			setMsg((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	const c = p.calculation;
	return (
		<div className="flex flex-col gap-3">
			<div className="flex flex-wrap items-center justify-between gap-2">
				<span className="text-[0.85rem]">
					{c
						? `Calculation ${c.run_no}: ${c.summary.hard_passed} of ${c.summary.hard_total} hard controls pass`
						: 'Not calculated yet.'}
				</span>
				{p.actions?.calculate.allowed ? (
					<button
						type="button"
						className={E.ghostBtn}
						disabled={busy}
						onClick={() => void calc()}
					>
						{busy ? 'Calculating…' : 'Calculate and check'}
					</button>
				) : null}
			</div>
			{c?.financial ? <Calm>{c.financial.reason}</Calm> : null}
			{c ? <CheckList checks={c.checks} /> : null}
			<div className="rounded-2xl bg-[var(--ff-surface-2)] p-3 text-[0.82rem]">
				<b>Conditions</b>
				<ul className="mt-1 flex flex-col gap-1">
					{p.conditions.map((x) => (
						<li key={x}>· {x}</li>
					))}
				</ul>
				<p className="mt-2 text-[var(--ff-fg-muted)]">
					{p.baseline.label} · bridge{' '}
					{p.calendar.bridge_periods.map(monthLabel).join(', ') || 'none'} listed, not
					filled · content hash <span data-no-translate>{shortHash(p.content_hash)}</span>
				</p>
			</div>
			<Note msg={msg} />
		</div>
	);
}

function Revisions({ p, onDone }: { p: TargetPackage; onDone: () => void }) {
	const [list, setList] = useState<
		| {
				revision: number;
				status_label: string;
				reason: string;
				created_by_name: string;
				content_hash: string;
		  }[]
		| null
	>(null);
	const [note, setNote] = useState('');
	const [msg, setMsg] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	useEffect(() => {
		call<{ revisions: NonNullable<typeof list> }>(`${API}/packages/${p.package_id}/revisions`)
			.then((r) => setList(r.revisions))
			.catch(() => setList([]));
	}, [p.package_id, p.revision]);
	const submit = async () => {
		setBusy(true);
		setMsg(null);
		try {
			const r = await call<{ work_step: { next: string } }>(
				`${API}/packages/${p.package_id}/submit-to-g1`,
				{
					expected_revision: p.revision,
					expected_content_hash: p.content_hash,
					note,
					idempotency_key: newKey(),
				},
			);
			setMsg(r.work_step.next);
			onDone();
		} catch (e) {
			setMsg((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	return (
		<div className="flex flex-col gap-3">
			<ol className="flex flex-col gap-1 text-[0.82rem]">
				{(list ?? []).map((r) => (
					<li key={r.revision} className="rounded-xl bg-[var(--ff-surface-2)] px-3 py-2">
						<b>Revision {r.revision}</b> · {r.status_label} ·{' '}
						<span data-no-translate>{r.created_by_name}</span>
						<span className="block text-[var(--ff-fg-muted)]">
							{r.reason} · <span data-no-translate>{shortHash(r.content_hash)}</span>
						</span>
					</li>
				))}
			</ol>
			{p.actions?.submit.allowed ? (
				<div className="flex flex-col gap-2 rounded-2xl bg-[var(--ff-surface-2)] p-3">
					<p className="text-[0.85rem]">
						Submit exactly revision {p.revision} ({shortHash(p.content_hash)}) to G1.
						The Head of FP&A approves or sends back this content; it cannot change while
						it is with G1.
					</p>
					<ReasonField
						value={note}
						onChange={setNote}
						min={0}
						label="Note for the Head of FP&A"
					/>
					<button
						type="button"
						className={E.limeBtn}
						disabled={busy}
						onClick={() => void submit()}
					>
						Submit to G1
					</button>
				</div>
			) : (
				<Calm>{p.actions?.submit.why ?? 'Submission is not available.'}</Calm>
			)}
			<Note msg={msg} />
		</div>
	);
}

// ----------------------------------------------------------------------------------------------- Task Cockpit (G1)

/** The Head of FP&A's G1 card: the exact candidate, what it is compared with, what must be acknowledged and the two
    routes the process allows. The decision is a Work approval bound to the hash shown here. */
export function TargetApprovalCard({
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
				if (x.package) moneyIn(x.package.currency);
				setV(x);
			})
			.catch(() => setV({ applies: false }));
	}, [itemId]);
	useEffect(() => {
		load();
	}, [load]);
	if (!v || !v.applies) return null;
	const decide = async (route: string) => {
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
				route === 'approve'
					? 'Approval recorded. The post-gate review re-checks exactly this revision; the target set is approved for budget submissions only when it passes.'
					: 'Sent back: the analyst reworks the targets in a new revision.',
			);
			onDecided?.();
		} catch (e) {
			setMsg((e as Error).message);
			load();
		} finally {
			setBusy(false);
		}
	};
	const p = v.package;
	const b = v.brief;
	const needed = v.acknowledgements ?? [];
	const allAck = needed.every((a) => acks[a.key]);
	return (
		<section
			className={`${E.glassLook} mt-3 flex flex-col gap-3 rounded-2xl bg-[var(--ff-surface-2)] p-4`}
			aria-label="G1 target approval"
		>
			<div className="flex flex-wrap items-center justify-between gap-2">
				<b className="text-[0.95rem]">Approve FY{p?.fiscal_year ?? ''} target set</b>
				{p ? <Pill tone={tone(p.status)}>{p.status_label}</Pill> : null}
			</div>
			{v.note ? <Calm>{v.note}</Calm> : null}
			{p && b ? (
				<>
					<p className="text-[0.85rem]">
						Revision {b.revision} · content hash{' '}
						<span data-no-translate className="tabular-nums">
							{shortHash(b.content_hash)}
						</span>{' '}
						· {b.summary}
					</p>
					<TargetKpis p={p} />
					{b.hard_blockers.length ? (
						<div className="text-[0.85rem] text-[var(--ff-bad-text)]">
							Hard controls fail — recommend rework, no approval route:{' '}
							{b.hard_blockers.map((x) => x.title).join('; ')}.
						</div>
					) : null}
					{b.findings.length ? (
						<ul className="flex flex-col gap-1 text-[0.82rem]">
							{b.findings.map((f) => (
								<li key={f.id}>· {f.detail}</li>
							))}
						</ul>
					) : null}
					<Calm>{b.next_if_approved}</Calm>
				</>
			) : null}
			{done ? (
				<p className="text-[0.85rem]" role="status">
					{done}
				</p>
			) : v.can_decide && p ? (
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
						{(b?.allowed_options ?? []).map((o) =>
							o.key === 'approve' ? (
								<button
									key={o.key}
									type="button"
									className={E.limeBtn}
									disabled={
										busy ||
										why.trim().length < 10 ||
										!allAck ||
										!!b?.hard_blockers.length
									}
									onClick={() => void decide(o.key)}
								>
									{o.title}
								</button>
							) : (
								<button
									key={o.key}
									type="button"
									className={E.ghostBtn}
									disabled={busy || why.trim().length < 10}
									onClick={() => void decide(o.key)}
								>
									{o.title}
								</button>
							),
						)}
					</div>
				</div>
			) : (
				<Calm>{v.why_not ?? 'You may read this approval but not decide it.'}</Calm>
			)}
			<Note msg={msg} />
		</section>
	);
}
