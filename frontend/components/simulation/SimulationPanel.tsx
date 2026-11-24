'use client';

/* The Scenario Inspector (spec 01 §9.3) inside the widget pop-up of PLAN-02, PLAN-03 and RISK-01: one panel with the
   baseline header and three tabs — Financial impact, Assumptions & drivers, Risks & evidence — over
   /api/simulation/v1. It computes no figure: every value is a field of a server result, money in the baseline's own
   currency. A simulation is labelled as such everywhere; there is no "approve" or "publish" here — "Prepare for target
   review" records a draft candidate in a project, the decision stays in Work. Long content scrolls inside its box. */

import { useCallback, useEffect, useMemo, useState } from 'react';
import E from '@/components/eclRiskPage/eclRisk.module.css';
import { getJson, sendJson } from '@/components/packs/tiles';
import { fmt, setMoneySymbol } from '@/components/packs/charts';
import type {
	Adjustment,
	Baseline,
	Candidate,
	Comparison,
	Driver,
	KpiRow,
	Preview,
	RunOut,
	ScenarioRow,
} from '@/types/simulation';
import styles from '@/components/widgets/widgets.module.css';
import type { ScopeOptions } from '@/types/widgets';
import { plainError } from '@/lib/failText';

const API = '/api/simulation/v1';
type Tab = 'impact' | 'drivers' | 'risks';
export type SimulationKind = 'scenario' | 'driver' | 'sensitivity';

const newKey = () => `sim-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
const val = (v: number | null | undefined, unit: string) =>
	v === null || v === undefined ? '—' : unit === 'percent' ? `${v.toFixed(1)}%` : fmt(v, 'money');
const KINDS = ['CONSERVATIVE', 'BASE', 'STRETCH', 'CUSTOM'];
const sentence = (s: string) => s.charAt(0) + s.slice(1).toLowerCase();

function Pill({
	children,
	tone = 'plain',
}: {
	children: React.ReactNode;
	tone?: 'plain' | 'warn' | 'bad';
}) {
	const cls =
		tone === 'bad'
			? 'bg-[var(--ff-bad-soft)] text-[var(--ff-bad-text)]'
			: tone === 'warn'
				? 'bg-[var(--ff-warn-soft)] text-[var(--ff-warn-text)]'
				: 'bg-[var(--ff-surface)] text-[var(--ff-fg)]';
	return (
		<span className={`inline-flex items-center rounded-full px-3 py-1 text-[0.78rem] ${cls}`}>
			{children}
		</span>
	);
}

function KpiTable({ rows, cols }: { rows: { label: string; kpis: KpiRow[] }[]; cols?: string }) {
	if (!rows.length) return null;
	const keys = rows[0].kpis.map((k) => k.kpi);
	return (
		<div className="max-h-[38vh] overflow-auto rounded-2xl bg-[var(--ff-surface-2)] p-3">
			<table className="w-full border-collapse text-[0.82rem]" aria-label={cols ?? 'Figures'}>
				<thead>
					<tr className="text-left text-[var(--ff-fg-muted)]">
						<th className="py-1 pr-3 font-medium">Figure</th>
						{rows.map((r) => (
							<th key={r.label} className="py-1 pr-3 text-right font-medium">
								{r.label}
							</th>
						))}
					</tr>
				</thead>
				<tbody>
					{keys.map((k, i) => {
						const head = rows[0].kpis[i];
						return (
							<tr
								key={k}
								className="border-t border-[var(--ff-border-subtle)] align-top"
							>
								<td className="py-1.5 pr-3">
									<span className="font-medium">{head.label}</span>
									<span className="block text-[0.72rem] text-[var(--ff-fg-muted)]">
										{head.window_label}
										{head.status === 'UNAVAILABLE'
											? ' · full year unavailable'
											: ''}
									</span>
								</td>
								{rows.map((r, j) => {
									const x = r.kpis[i];
									const main = x.scenario ?? x.baseline;
									return (
										<td
											key={r.label}
											className="py-1.5 pr-3 text-right tabular-nums"
										>
											{val(main.covered, x.unit)}
											{j > 0 && x.delta ? (
												<span
													className={`block text-[0.72rem] ${(x.delta.covered ?? 0) < 0 ? 'text-[var(--ff-bad-text)]' : 'text-[var(--ff-ok-text)]'}`}
												>
													{(x.delta.covered ?? 0) >= 0 ? '+' : ''}
													{val(x.delta.covered, x.unit)}
												</span>
											) : null}
										</td>
									);
								})}
							</tr>
						);
					})}
				</tbody>
			</table>
		</div>
	);
}

type Stored = Omit<Adjustment, 'value' | 'profile'> & {
	value?: number;
	profile?: Record<string, unknown>;
	physical_unit?: unknown;
	binding?: string;
	group_wide?: boolean;
	unit?: string | null;
};

/** A stored, normalised adjustment as a request item again (server-added fields dropped, the profile kept whole). */
const strip = (a: Stored): Adjustment => {
	const out: Record<string, unknown> = {
		driver_ref: a.driver_ref,
		entity_id: a.entity_id,
		period_from: a.period_from,
		method: a.method,
		reason: a.reason,
	};
	if (a.value !== undefined && a.value !== null) out.value = a.value;
	if (a.period_to) out.period_to = a.period_to;
	if (a.profile && a.profile.kind !== 'PERMANENT') out.profile = a.profile;
	return out as Adjustment;
};

export function SimulationPanel({ kind }: { kind: SimulationKind }) {
	// entity names for display (the reader's own scope options); ids stay the values sent to the API
	const [names, setNames] = useState<Record<string, string>>({});
	useEffect(() => {
		getJson<ScopeOptions>('/api/widgets/scope-options')
			.then((o) => setNames(Object.fromEntries(o.entities.map((e) => [e.value, e.label]))))
			.catch(() => setNames({}));
	}, []);
	const ent = (id: string | null | undefined) => (id ? (names[id] ?? id) : 'all');
	const [baselines, setBaselines] = useState<Baseline[]>([]);
	const [candidates, setCandidates] = useState<Candidate[]>([]);
	const [baseline, setBaseline] = useState<Baseline | null>(null);
	const [plan, setPlan] = useState('');
	const [tab, setTab] = useState<Tab>(
		kind === 'driver' ? 'drivers' : kind === 'sensitivity' ? 'risks' : 'impact',
	);
	const [scenarios, setScenarios] = useState<ScenarioRow[]>([]);
	const [picked, setPicked] = useState<string[]>([]);
	const [cmp, setCmp] = useState<Comparison | null>(null);
	const [drivers, setDrivers] = useState<Driver[]>([]);
	const [draft, setDraft] = useState<Adjustment[]>([]);
	const [form, setForm] = useState({
		ref: '',
		entity: '',
		method: 'PCT_CHANGE',
		value: '-10',
		from: '',
		to: '',
	});
	const [preview, setPreview] = useState<Preview | null>(null);
	const [editing, setEditing] = useState<ScenarioRow | null>(null);
	const [save, setSave] = useState({ name: '', kind: 'CONSERVATIVE', rationale: '' });
	const [sens, setSens] = useState<RunOut | null>(null);
	const [mc, setMc] = useState<RunOut | null>(null);
	const [mcForm, setMcForm] = useState({
		driver: 'price',
		std: '8',
		iterations: '500',
		seed: '20261112',
	});
	const [projects, setProjects] = useState<{ id: string; name: string }[]>([]);
	const [target, setTarget] = useState({ project: '', rationale: '' });
	const [busy, setBusy] = useState(false);
	const [note, setNote] = useState<string | null>(null);

	const act = useCallback(async (fn: () => Promise<void>) => {
		setBusy(true);
		setNote(null);
		try {
			await fn();
		} catch (e) {
			setNote(plainError(e));
		} finally {
			setBusy(false);
		}
	}, []);

	useEffect(() => {
		void act(async () => {
			const [b, c] = await Promise.all([
				getJson<{ baselines: Baseline[] }>(`${API}/baselines`),
				getJson<{ candidates: Candidate[] }>(`${API}/baselines/candidates`),
			]);
			setBaselines(b.baselines);
			setCandidates(c.candidates);
			const usable = b.baselines.find((x) => x.status !== 'BLOCKED');
			if (usable) setBaseline(usable);
			getJson<{ projects: { id: string; name: string }[] }>('/api/projects')
				.then((p) => setProjects(p.projects ?? []))
				.catch(() => setProjects([]));
		});
	}, [act]);

	const loadBaseline = useCallback(async (b: Baseline) => {
		setMoneySymbol(`${b.reporting_currency} `);
		const [full, sc, cat] = await Promise.all([
			getJson<Baseline>(`${API}/baselines/${b.id}`),
			getJson<{ scenarios: ScenarioRow[] }>(
				`${API}/scenarios?baseline_id=${encodeURIComponent(b.id)}`,
			),
			b.status === 'BLOCKED'
				? Promise.resolve({ drivers: [] as Driver[] })
				: getJson<{ drivers: Driver[] }>(
						`${API}/catalog/drivers?baseline_id=${encodeURIComponent(b.id)}`,
					),
		]);
		setBaseline(full);
		setScenarios(sc.scenarios);
		setPicked(sc.scenarios.slice(0, 3).map((x) => x.scenario_id));
		setDrivers(cat.drivers);
		setCmp(null);
		setPreview(null);
		const first = full.periods_reported_covered[0] ?? full.periods_calculated[0] ?? '';
		setForm((f) => ({ ...f, from: f.from || first }));
	}, []);

	useEffect(() => {
		if (baseline?.id) void act(() => loadBaseline(baseline));
		// eslint-disable-next-line react-hooks/exhaustive-deps -- reload only when the chosen baseline changes
	}, [baseline?.id]);

	const bound = useMemo(() => drivers.filter((d) => d.binding_status === 'BOUND'), [drivers]);
	const unbound = useMemo(() => drivers.filter((d) => d.binding_status === 'UNBOUND'), [drivers]);
	const refs = useMemo(() => Array.from(new Set(bound.map((d) => d.driver_ref))), [bound]);
	const chosen = bound.find(
		(d) => d.driver_ref === form.ref && (d.entity_id ?? '') === form.entity,
	);
	const months = baseline?.periods_calculated ?? [];

	const freeze = () =>
		act(async () => {
			if (!plan) throw new Error('Choose the version the baseline is built from.');
			const b = await sendJson<Baseline>(`${API}/baselines`, 'POST', {
				plan_id: plan,
				fiscal_year: 2027,
			});
			setBaselines((l) => [b, ...l.filter((x) => x.id !== b.id)]);
			setBaseline(b);
			setNote(
				b.status === 'BLOCKED'
					? `Baseline ${b.id} is blocked: ${b.blockers[0]?.message ?? ''}`
					: `Baseline ${b.id} frozen.`,
			);
		});

	const compare = () =>
		act(async () => {
			if (!baseline || !picked.length) throw new Error('Pick at least one scenario.');
			setCmp(
				await sendJson<Comparison>(`${API}/scenarios/compare`, 'POST', {
					items: picked.map((scenario_id) => ({ scenario_id })),
					baseline_id: baseline.id,
				}),
			);
		});

	const add = () => {
		const v = Number(form.value);
		if (!form.ref || !form.from || !Number.isFinite(v)) {
			setNote('Choose a bound driver, a month and a number.');
			return;
		}
		setDraft((d) => [
			...d,
			{
				driver_ref: form.ref,
				entity_id: form.entity || null,
				period_from: form.from,
				...(form.to ? { period_to: form.to, profile: { kind: 'TEMPORARY' } } : {}),
				method: form.method,
				value: v,
				reason: 'what-if',
			},
		]);
	};

	const runPreview = () =>
		act(async () => {
			if (!baseline) return;
			const url = editing
				? `${API}/scenarios/${editing.scenario_id}/preview`
				: `${API}/preview`;
			setPreview(
				await sendJson<Preview>(url, 'POST', {
					...(editing ? {} : { baseline_id: baseline.id }),
					assumptions: draft,
				}),
			);
		});

	const saveScenario = () =>
		act(async () => {
			if (!baseline) return;
			if (editing) {
				const r = await sendJson<{ revision: number }>(
					`${API}/scenarios/${editing.scenario_id}/revisions`,
					'POST',
					{
						assumptions: [...editing.assumptions.map(strip), ...draft],
						rationale: save.rationale,
						expected_revision: editing.revision,
						idempotency_key: newKey(),
					},
				);
				setNote(`Saved revision ${r.revision} of ${editing.display_name}.`);
			} else {
				const r = await sendJson<{ scenario_id: string }>(`${API}/scenarios`, 'POST', {
					baseline_id: baseline.id,
					display_name: save.name,
					scenario_kind: save.kind,
					assumptions: draft,
					rationale: save.rationale,
					expected_baseline_hash: baseline.base_hash,
					idempotency_key: newKey(),
				});
				setNote(`Saved ${save.name} as ${r.scenario_id} (a draft simulation).`);
			}
			setDraft([]);
			setEditing(null);
			await loadBaseline(baseline);
		});

	const sensitivity = () =>
		act(async () => {
			if (!baseline) return;
			const ids = refs.filter((r) =>
				['price', 'volume', 'other_opex', 'cogs_pct', 'dso_days'].includes(r),
			);
			setSens(
				await sendJson<RunOut>(`${API}/sensitivity`, 'POST', {
					baseline_id: baseline.id,
					kind: 'ONE_WAY',
					driver_refs: ids.length ? ids : refs.slice(0, 5),
					pct: 10,
					idempotency_key: newKey(),
				}),
			);
		});

	const monteCarlo = () =>
		act(async () => {
			if (!baseline) return;
			setMc(
				await sendJson<RunOut>(`${API}/monte-carlo`, 'POST', {
					baseline_id: baseline.id,
					distributions: {
						[mcForm.driver]: { kind: 'normal', mean: 0, std: Number(mcForm.std) },
					},
					iterations: Number(mcForm.iterations),
					seed: Number(mcForm.seed),
					idempotency_key: newKey(),
				}),
			);
		});

	const prepare = () =>
		act(async () => {
			const s = scenarios.find((x) => x.scenario_id === picked[0]);
			if (!s || !target.project) throw new Error('Pick one scenario and the project.');
			const run = await sendJson<{ run_id: string }>(
				`${API}/scenarios/${s.scenario_id}/runs`,
				'POST',
				{
					idempotency_key: newKey(),
				},
			);
			await sendJson(`${API}/scenarios/${s.scenario_id}/select-for-target`, 'POST', {
				project_id: target.project,
				run_id: run.run_id,
				rationale: target.rationale,
				idempotency_key: newKey(),
			});
			setNote(
				`${s.display_name} r${s.revision} is the draft candidate for ${target.project}: a reference for the target review, not an approval.`,
			);
		});

	const groupRows = (p: Preview) =>
		p.result.group
			? [{ label: 'Group', kpis: p.result.group.kpis }]
			: Object.entries(p.result.entities).map(([e, v]) => ({ label: e, kpis: v.kpis }));

	return (
		<section
			className="mt-4 rounded-[28px] bg-[var(--ff-surface-3)] p-[clamp(14px,1.4vw,24px)]"
			aria-label="Scenario inspector"
		>
			<div className="flex flex-wrap items-center gap-2">
				<h3 className="m-0 mr-2 text-[1rem] font-[650] text-[var(--ff-title,var(--ff-fg))]">
					Scenario inspector
				</h3>
				{baseline ? (
					<>
						<Pill>{baseline.label}</Pill>
						<Pill>{baseline.actuals_label}</Pill>
						<Pill tone={baseline.coverage === 'COMPLETE' ? 'plain' : 'warn'}>
							FY{baseline.fiscal_year}{' '}
							{baseline.coverage === 'COMPLETE'
								? 'complete'
								: `${baseline.periods_reported_covered.length} of 12 months covered`}
						</Pill>
						<Pill tone={baseline.status === 'BLOCKED' ? 'bad' : 'plain'}>
							{sentence(baseline.status)}
						</Pill>
						{baseline.staleness?.stale ? <Pill tone="bad">Stale: rebase</Pill> : null}
						<Pill>Simulation · not an approved forecast</Pill>
					</>
				) : (
					<span className={styles.status}>No baseline frozen yet.</span>
				)}
			</div>
			<div className={`${styles.controls} mt-3`}>
				<label className={styles.field}>
					Baseline
					<select
						value={baseline?.id ?? ''}
						onChange={(e) =>
							setBaseline(baselines.find((b) => b.id === e.target.value) ?? null)
						}
					>
						<option value="">—</option>
						{baselines.map((b) => (
							<option key={b.id} value={b.id}>
								{b.id} · {b.source_plan_id} · {sentence(b.status)}
							</option>
						))}
					</select>
				</label>
				<label className={styles.field}>
					Freeze a new baseline from
					<select value={plan} onChange={(e) => setPlan(e.target.value)}>
						<option value="">Choose a version…</option>
						{candidates.map((c) => (
							<option key={c.plan_id} value={c.plan_id}>
								{c.name} ({c.status}) · {c.label}
							</option>
						))}
					</select>
				</label>
				<button
					type="button"
					className={E.ghostBtn}
					disabled={busy || !plan}
					onClick={() => void freeze()}
				>
					Freeze baseline
				</button>
			</div>
			{baseline?.limitations.length ? (
				<details className="mb-3 text-[0.8rem]">
					<summary className="cursor-pointer text-[var(--ff-fg-muted)]">
						{baseline.limitations.length} limitations of this baseline
					</summary>
					<ul className={styles.inspectorList}>
						{baseline.limitations.map((l) => (
							<li key={l}>{l}</li>
						))}
					</ul>
				</details>
			) : null}
			<div role="tablist" aria-label="Inspector sections" className="mb-3 flex gap-2">
				{(
					[
						['impact', 'Financial impact'],
						['drivers', 'Assumptions & drivers'],
						['risks', 'Risks & evidence'],
					] as [Tab, string][]
				).map(([k, l]) => (
					<button
						key={k}
						type="button"
						role="tab"
						aria-selected={tab === k}
						onClick={() => setTab(k)}
						className={`rounded-full px-4 py-1.5 text-[0.84rem] ${tab === k ? 'bg-[var(--ff-solid)] text-[var(--ff-on-solid)]' : 'bg-[var(--ff-surface)]'}`}
					>
						{l}
					</button>
				))}
			</div>

			{tab === 'impact' ? (
				<div role="tabpanel" aria-label="Financial impact">
					{scenarios.length ? (
						<div className="mb-3 flex max-h-[18vh] flex-wrap gap-2 overflow-auto">
							{scenarios.map((s) => (
								<label
									key={s.scenario_id}
									className="flex items-center gap-1.5 rounded-full bg-[var(--ff-surface)] px-3 py-1 text-[0.8rem]"
								>
									<input
										type="checkbox"
										checked={picked.includes(s.scenario_id)}
										onChange={(e) =>
											setPicked((p) =>
												e.target.checked
													? [...p, s.scenario_id].slice(0, 6)
													: p.filter((x) => x !== s.scenario_id),
											)
										}
									/>
									{s.display_name} · r{s.revision}
									{s.stale.stale ? ' · stale' : ''}
								</label>
							))}
						</div>
					) : (
						<p className={styles.status}>
							No scenario on this baseline yet: build one under Assumptions & drivers.
						</p>
					)}
					{cmp ? (
						<>
							<KpiTable
								cols="Scenario comparison"
								rows={cmp.columns.map((c) => ({ label: c.label, kpis: c.kpis }))}
							/>
							<p className={styles.inspectorMeta}>
								{cmp.window_label} ·{' '}
								{cmp.scope === 'group' ? 'group' : ent(cmp.entity_id)} ·{' '}
								{cmp.ranking_note}
								{cmp.columns
									.filter((c) => c.breaches?.length)
									.map((c) => ` · ${c.label} breaches ${c.breaches!.join(', ')}`)
									.join('')}
							</p>
						</>
					) : null}
				</div>
			) : null}

			{tab === 'drivers' ? (
				<div role="tabpanel" aria-label="Assumptions and drivers">
					<div className="max-h-[22vh] overflow-auto rounded-2xl bg-[var(--ff-surface-2)] p-3 text-[0.8rem]">
						<table className="w-full border-collapse">
							<thead>
								<tr className="text-left text-[var(--ff-fg-muted)]">
									<th className="pr-3 font-medium">Driver</th>
									<th className="pr-3 font-medium">Entity</th>
									<th className="pr-3 text-right font-medium">
										{months[2] ?? ''}
									</th>
									<th className="pr-3 font-medium">Unit</th>
									<th className="pr-3 font-medium">Valid range</th>
								</tr>
							</thead>
							<tbody>
								{bound.map((d) => (
									<tr
										key={`${d.driver_ref}:${d.entity_id}`}
										className="cursor-pointer border-t border-[var(--ff-border-subtle)] hover:bg-[var(--ff-hover-bg)]"
										onClick={() =>
											setForm((f) => ({
												...f,
												ref: d.driver_ref,
												entity: d.entity_id ?? '',
											}))
										}
									>
										<td className="pr-3">{d.business_name}</td>
										<td className="pr-3">{ent(d.entity_id)}</td>
										<td className="pr-3 text-right tabular-nums">
											{fmt(
												d.baseline_values[months[2] ?? ''] ?? null,
												'number2',
											)}
										</td>
										<td className="pr-3">{d.physical_unit}</td>
										<td className="pr-3">
											{d.range.min ?? '−∞'} – {d.range.max ?? '∞'}
										</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
					{unbound.length ? (
						<p className={styles.inspectorMeta}>
							{unbound.length} register-only drivers (e.g.{' '}
							{Array.from(new Set(unbound.map((d) => d.business_name)))
								.slice(0, 4)
								.join(', ')}
							) have no engine path: they cannot be simulated directly.
						</p>
					) : null}
					<div className={`${styles.controls} mt-3`}>
						<label className={styles.field}>
							Driver
							<select
								value={form.ref}
								onChange={(e) => setForm({ ...form, ref: e.target.value })}
							>
								<option value="">—</option>
								{refs.map((r) => (
									<option key={r} value={r}>
										{bound.find((d) => d.driver_ref === r)?.business_name ?? r}
									</option>
								))}
							</select>
						</label>
						<label className={styles.field}>
							Entity
							<select
								value={form.entity}
								onChange={(e) => setForm({ ...form, entity: e.target.value })}
							>
								<option value="">Every entity (group scope)</option>
								{bound
									.filter((d) => d.driver_ref === form.ref && d.entity_id)
									.map((d) => (
										<option key={d.entity_id!} value={d.entity_id!}>
											{ent(d.entity_id)}
										</option>
									))}
							</select>
						</label>
						<label className={styles.field}>
							Change
							<select
								value={form.method}
								onChange={(e) => setForm({ ...form, method: e.target.value })}
							>
								{(chosen?.methods ?? ['PCT_CHANGE', 'SET_VALUE', 'ABS_CHANGE']).map(
									(m) => (
										<option key={m} value={m}>
											{{
												PCT_CHANGE: 'by %',
												SET_VALUE: 'set to',
												ABS_CHANGE: 'add',
												PP_CHANGE: 'add points',
											}[m] ?? m}
										</option>
									),
								)}
							</select>
						</label>
						<label className={styles.field}>
							Value{' '}
							{chosen
								? `(${form.method === 'PCT_CHANGE' ? '%' : chosen.physical_unit})`
								: ''}
							<input
								inputMode="decimal"
								value={form.value}
								onChange={(e) => setForm({ ...form, value: e.target.value })}
								className="w-24"
							/>
						</label>
						<label className={styles.field}>
							From
							<select
								value={form.from}
								onChange={(e) => setForm({ ...form, from: e.target.value })}
							>
								{months.map((m) => (
									<option key={m} value={m}>
										{m}
									</option>
								))}
							</select>
						</label>
						<label className={styles.field}>
							Until
							<select
								value={form.to}
								onChange={(e) => setForm({ ...form, to: e.target.value })}
							>
								<option value="">end of the window</option>
								{months
									.filter((m) => m >= form.from)
									.map((m) => (
										<option key={m} value={m}>
											{m}
										</option>
									))}
							</select>
						</label>
						<button type="button" className={E.ghostBtn} onClick={add} disabled={busy}>
							Add change
						</button>
					</div>
					<div className="flex flex-wrap items-center gap-2 text-[0.8rem]">
						<label className={styles.field}>
							Start from
							<select
								value={editing?.scenario_id ?? ''}
								onChange={(e) =>
									setEditing(
										scenarios.find((s) => s.scenario_id === e.target.value) ??
											null,
									)
								}
							>
								<option value="">the baseline (new scenario)</option>
								{scenarios.map((s) => (
									<option key={s.scenario_id} value={s.scenario_id}>
										{s.display_name} · r{s.revision}
									</option>
								))}
							</select>
						</label>
						{draft.map((a, i) => (
							<Pill key={`${a.driver_ref}-${i}`}>
								{a.driver_ref} {ent(a.entity_id)}{' '}
								{a.method === 'PCT_CHANGE' ? `${a.value}%` : a.value} from{' '}
								{a.period_from}
								{a.period_to ? ` to ${a.period_to}` : ''}
								<button
									type="button"
									aria-label="Remove change"
									className="ml-1"
									onClick={() => setDraft((d) => d.filter((_, j) => j !== i))}
								>
									×
								</button>
							</Pill>
						))}
					</div>
					{preview ? (
						<div className="mt-3">
							<KpiTable cols="Preview" rows={groupRows(preview)} />
							<p className={styles.inspectorMeta}>
								{sentence(preview.status)} · engine checks{' '}
								{preview.result.engine_valid ? 'pass' : 'FAIL'} · constraints{' '}
								{preview.result.constraint_feasible === null
									? 'need a group scope'
									: preview.result.constraint_feasible
										? 'met'
										: 'breached (a valid analysis, not a feasible plan)'}{' '}
								· result {preview.result_hash.slice(0, 12)}
							</p>
						</div>
					) : null}
					<div className={`${styles.controls} mt-3`}>
						{!editing ? (
							<>
								<label className={styles.field}>
									Name
									<input
										value={save.name}
										onChange={(e) => setSave({ ...save, name: e.target.value })}
									/>
								</label>
								<label className={styles.field}>
									Kind
									<select
										value={save.kind}
										onChange={(e) => setSave({ ...save, kind: e.target.value })}
									>
										{KINDS.map((k) => (
											<option key={k} value={k}>
												{sentence(k)}
											</option>
										))}
									</select>
								</label>
							</>
						) : null}
						<label className={`${styles.field} min-w-[260px] flex-1`}>
							Rationale
							<input
								value={save.rationale}
								onChange={(e) => setSave({ ...save, rationale: e.target.value })}
								placeholder="Why this assumption (at least 10 characters)"
							/>
						</label>
					</div>
				</div>
			) : null}

			{tab === 'risks' ? (
				<div
					role="tabpanel"
					aria-label="Risks and evidence"
					className="grid gap-3 md:grid-cols-2"
				>
					<div className="rounded-2xl bg-[var(--ff-surface-2)] p-3 text-[0.82rem]">
						<h4 className={styles.inspectorH}>
							Sensitivity (±10 %, one driver at a time)
						</h4>
						{sens ? (
							<ul className={styles.inspectorList}>
								{(
									(sens.result.rows as {
										driver_id: string;
										kpis: Record<
											string,
											{ impact_low: number; impact_high: number }
										>;
									}[]) ?? []
								).map((r) => (
									<li key={r.driver_id}>
										<b>{r.driver_id}</b>: EBITDA{' '}
										{fmt(r.kpis.ebitda?.impact_low, 'money')} /{' '}
										{fmt(r.kpis.ebitda?.impact_high, 'money')}
									</li>
								))}
							</ul>
						) : (
							<p className={styles.inspectorText}>Not run yet on this baseline.</p>
						)}
						<p className={styles.inspectorMeta}>
							{sens ? `${sens.window_label} · run ${sens.run_id}` : ''}
						</p>
						<button
							type="button"
							className={E.ghostBtn}
							disabled={busy || !baseline}
							onClick={() => void sensitivity()}
						>
							Run sensitivity
						</button>
					</div>
					<div className="rounded-2xl bg-[var(--ff-surface-2)] p-3 text-[0.82rem]">
						<h4 className={styles.inspectorH}>Monte Carlo (seeded)</h4>
						<div className={styles.controls}>
							<label className={styles.field}>
								Driver
								<select
									value={mcForm.driver}
									onChange={(e) =>
										setMcForm({ ...mcForm, driver: e.target.value })
									}
								>
									{refs.map((r) => (
										<option key={r} value={r}>
											{r}
										</option>
									))}
								</select>
							</label>
							<label className={styles.field}>
								Std dev (%)
								<input
									className="w-16"
									value={mcForm.std}
									onChange={(e) => setMcForm({ ...mcForm, std: e.target.value })}
								/>
							</label>
							<label className={styles.field}>
								Iterations
								<input
									className="w-20"
									value={mcForm.iterations}
									onChange={(e) =>
										setMcForm({ ...mcForm, iterations: e.target.value })
									}
								/>
							</label>
							<label className={styles.field}>
								Seed
								<input
									className="w-24"
									value={mcForm.seed}
									onChange={(e) => setMcForm({ ...mcForm, seed: e.target.value })}
								/>
							</label>
						</div>
						{mc ? (
							<ul className={styles.inspectorList}>
								{Object.entries(
									(mc.result.kpis as Record<
										string,
										{ p5: number; p50: number; p95: number }
									>) ?? {},
								).map(([k, s]) => (
									<li key={k}>
										<b>{k.replace(/_/g, ' ')}</b>: P5 {fmt(s.p5, 'money')} · P50{' '}
										{fmt(s.p50, 'money')} · P95 {fmt(s.p95, 'money')}
									</li>
								))}
								<li>
									Cash-floor breach in{' '}
									{(Number(mc.result.prob_cash_floor_breach ?? 0) * 100).toFixed(
										1,
									)}
									% of the simulated paths
								</li>
							</ul>
						) : null}
						<p className={styles.inspectorMeta}>
							Percentiles of simulated outcomes under the assumed distribution — not
							confidence intervals.
						</p>
						<button
							type="button"
							className={E.ghostBtn}
							disabled={busy || !baseline}
							onClick={() => void monteCarlo()}
						>
							Run Monte Carlo
						</button>
					</div>
					<div className="rounded-2xl bg-[var(--ff-surface-2)] p-3 text-[0.82rem] md:col-span-2">
						<h4 className={styles.inspectorH}>Checks and evidence</h4>
						<ul className={styles.inspectorList}>
							{(baseline?.checks ?? []).map((c) => (
								<li key={c.control_id}>
									{c.control_id.replace(/_/g, ' ')}: {c.status}
								</li>
							))}
							<li>
								Base hash {baseline?.base_hash?.slice(0, 16) ?? '—'} · version{' '}
								{baseline?.source_plan_id} ({baseline?.source_plan_status})
							</li>
						</ul>
					</div>
				</div>
			) : null}

			<div className={styles.inspectorActions}>
				<button
					type="button"
					className={E.limeBtn}
					disabled={busy || !baseline || baseline.status === 'BLOCKED'}
					onClick={() => void (tab === 'drivers' ? runPreview() : compare())}
				>
					{tab === 'drivers' ? 'Run preview' : 'Compare'}
				</button>
				<button
					type="button"
					className={E.ghostBtn}
					disabled={busy || !baseline || tab !== 'drivers'}
					onClick={() => void saveScenario()}
				>
					{editing ? 'Save new revision' : 'Save as scenario'}
				</button>
				<label className={styles.field}>
					Project
					<select
						value={target.project}
						onChange={(e) => setTarget({ ...target, project: e.target.value })}
					>
						<option value="">—</option>
						{projects.map((p) => (
							<option key={p.id} value={p.id}>
								{p.name} ({p.id})
							</option>
						))}
					</select>
				</label>
				<input
					aria-label="Why this scenario"
					placeholder="Why this scenario"
					value={target.rationale}
					onChange={(e) => setTarget({ ...target, rationale: e.target.value })}
					className="rounded-full bg-[var(--ff-surface)] px-3 py-1.5 text-[0.84rem]"
				/>
				<button
					type="button"
					className={E.ghostBtn}
					disabled={busy || !picked.length || !target.project}
					onClick={() => void prepare()}
				>
					Prepare for target review
				</button>
			</div>
			{note ? (
				<p className={styles.inspectorNote} role="status">
					{note}
				</p>
			) : null}
		</section>
	);
}

export const simulationKind = (inspectorId: string): SimulationKind | null =>
	inspectorId === 'scenario_inspector'
		? 'scenario'
		: inspectorId === 'driver_inspector'
			? 'driver'
			: inspectorId === 'sensitivity_inspector'
				? 'sensitivity'
				: null;
