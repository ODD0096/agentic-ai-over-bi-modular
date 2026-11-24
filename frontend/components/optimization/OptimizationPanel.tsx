'use client';

/* The Optimization Inspector (spec 02 §9.2–§9.3) inside the centered glass pop-up of the OPT widgets and of the
   Scenario Comparison / Driver Library widgets ("Optimize"). Left: the problem — pinned baseline (and optional
   downside scenario revision), objective, levers, facility cap, entity scope. Right: no action and the independently
   verified options. Every figure is a field of a server result from /api/optimization/v1 (money in the result's own
   currency, entity names, not ids); nothing is computed here. There is no approve or publish control: an option is
   submitted to the decision owner in Work as a draft proposal, and the decision owner records the decision with a
   reason. Long content scrolls inside its own box. */

import { useCallback, useEffect, useMemo, useState } from 'react';
import E from '@/components/eclRiskPage/eclRisk.module.css';
import { getJson, sendJson } from '@/components/packs/tiles';
import { fmt, setMoneySymbol } from '@/components/packs/charts';
import type {
	Brief,
	Catalog,
	Eligibility,
	Evidence,
	OptCandidate,
	OptRun,
	OptState,
	Validation,
} from '@/types/optimization';
import styles from '@/components/widgets/widgets.module.css';
import { plainError } from '@/lib/failText';

const API = '/api/optimization/v1';
const SIM = '/api/simulation/v1';
type Tab = 'options' | 'levers' | 'evidence';
type BaselineLite = {
	id: string;
	base_hash: string;
	label: string;
	status: string;
	basis: string;
	coverage: string;
	reporting_currency: string;
	periods_reported_covered: string[];
};
type ScenarioLite = { scenario_id: string; display_name: string; revision: number };

const newKey = () => `opt-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
const money = (v: number | null | undefined) =>
	v === null || v === undefined ? '—' : fmt(v, 'money');
const sentence = (s: string) => (s ? s.charAt(0) + s.slice(1).toLowerCase().replace(/_/g, ' ') : s);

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

const statusTone = (s: string): 'ok' | 'bad' | 'warn' | 'plain' =>
	s === 'VERIFIED' || s === 'NO_ACTION_REQUIRED' || s === 'PASS'
		? 'ok'
		: s === 'BLOCKED' || s === 'FAIL'
			? 'bad'
			: s === 'NOT_SET' || s === 'NOT_CERTIFIED' || s === 'DUPLICATE'
				? 'warn'
				: 'plain';

export function OptimizationPanel() {
	const [st, setSt] = useState<OptState | null>(null);
	const [cat, setCat] = useState<Catalog | null>(null);
	const [elig, setElig] = useState<Eligibility | null>(null);
	const [baselines, setBaselines] = useState<BaselineLite[]>([]);
	const [baseline, setBaseline] = useState<BaselineLite | null>(null);
	const [scenarios, setScenarios] = useState<ScenarioLite[]>([]);
	const [scenario, setScenario] = useState('');
	const [objective, setObjective] = useState('min_intervention_amount');
	const [levers, setLevers] = useState({ capex: true, opex: true, defer: '3' });
	const [cap, setCap] = useState('');
	const [scope, setScope] = useState<string[]>([]);
	const [provisional, setProvisional] = useState(false);
	const [validation, setValidation] = useState<Validation | null>(null);
	const [run, setRun] = useState<OptRun | null>(null);
	const [selected, setSelected] = useState<string | null>(null);
	const [evidence, setEvidence] = useState<Evidence | null>(null);
	const [brief, setBrief] = useState<Brief | null>(null);
	const [tab, setTab] = useState<Tab>('options');
	const [rationale, setRationale] = useState('');
	const [decision, setDecision] = useState({ reason: '', ack: false });
	const [proposal, setProposal] = useState({
		kind: 'discretionary_opex_reduce',
		entity: '',
		from: '',
		to: '',
		share: '10',
		label: '',
		evidence: '',
		reason: '',
	});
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

	const loadEligibility = useCallback(async () => {
		const el = await getJson<Eligibility>(`${API}/eligibility`);
		setElig(el);
		setScope((s) => (s.length ? s : el.entities.map((e) => e.id)));
	}, []);

	useEffect(() => {
		void act(async () => {
			const [s, c, b] = await Promise.all([
				getJson<OptState>(`${API}/state`),
				getJson<Catalog>(`${API}/catalog`),
				getJson<{ baselines: BaselineLite[] }>(`${SIM}/baselines`),
			]);
			setSt(s);
			setCat(c);
			setMoneySymbol(`${s.currency} `);
			setBaselines(b.baselines);
			setBaseline(b.baselines.find((x) => x.status !== 'BLOCKED') ?? null);
			await loadEligibility();
		});
	}, [act, loadEligibility]);

	useEffect(() => {
		if (!baseline) return;
		setValidation(null);
		getJson<{ scenarios: ScenarioLite[] }>(
			`${SIM}/scenarios?baseline_id=${encodeURIComponent(baseline.id)}`,
		)
			.then((r) => setScenarios(r.scenarios))
			.catch(() => setScenarios([]));
	}, [baseline]);

	const names = useMemo(
		() => Object.fromEntries((elig?.entities ?? []).map((e) => [e.id, e.name])),
		[elig],
	);
	const can = (p: string) => !!st?.permissions.includes(`fpa:optimization:${p}`);

	const problem = () => {
		if (!baseline) throw new Error('Choose the baseline to optimise on.');
		const sc = scenarios.find((x) => x.scenario_id === scenario);
		const ls = [
			...(levers.capex ? [{ kind: 'capex_defer', defer_months: Number(levers.defer) }] : []),
			...(levers.opex ? [{ kind: 'discretionary_opex_reduce' }] : []),
		];
		return {
			baseline_id: baseline.id,
			expected_base_hash: baseline.base_hash,
			...(sc ? { scenario_ref: { scenario_id: sc.scenario_id, revision: sc.revision } } : {}),
			entity_scope: scope,
			objective,
			levers: ls,
			...(cap ? { constraints: { max_facility: Number(cap) } } : {}),
			accept_provisional_bridge: provisional,
		};
	};

	const validate = () =>
		act(async () => {
			setValidation(
				await sendJson<Validation>(`${API}/problems/validate`, 'POST', problem()),
			);
		});

	const solve = () =>
		act(async () => {
			const body = problem();
			const p = await sendJson<{
				problem_id: string;
				revision: number;
				validation: Validation;
			}>(`${API}/problems`, 'POST', {
				...body,
				title: `Liquidity decision · ${baseline?.label ?? ''}`.slice(0, 160),
				rationale: 'Optimization Inspector: keep every entity above its cash floor',
				idempotency_key: newKey(),
			});
			setValidation(p.validation);
			const r = await sendJson<OptRun>(
				`${API}/problems/${p.problem_id}/revisions/${p.revision}/runs`,
				'POST',
				{ alternatives: true, idempotency_key: newKey() },
			);
			setRun(r);
			setMoneySymbol(`${r.currency} `);
			const first =
				r.candidates.find((c) => c.status === 'VERIFIED' && c.primary) ??
				r.candidates.find((c) => c.status === 'VERIFIED') ??
				r.candidates[0];
			setSelected(first?.candidate_id ?? null);
			setEvidence(null);
			setBrief(null);
		});

	const cand: OptCandidate | undefined = run?.candidates.find((c) => c.candidate_id === selected);
	const submission = run?.submissions.find((s) => s.candidate_id === selected);

	useEffect(() => {
		if (!selected || tab !== 'evidence') return;
		getJson<Evidence>(`${API}/candidates/${selected}/evidence`)
			.then(setEvidence)
			.catch((e: Error) => setNote(plainError(e)));
	}, [selected, tab]);

	const explain = () =>
		act(async () => {
			if (!selected) return;
			setBrief(await getJson<Brief>(`${API}/candidates/${selected}/brief`));
		});

	const refreshRun = async () => {
		if (run) setRun(await getJson<OptRun>(`${API}/runs/${run.run_id}`));
	};

	const submit = () =>
		act(async () => {
			if (!selected) return;
			const r = await sendJson<{ work_item_id: string; next: string }>(
				`${API}/candidates/${selected}/submit`,
				'POST',
				{ rationale, idempotency_key: newKey() },
			);
			setNote(
				`Draft proposal sent to the decision owner (task ${r.work_item_id}). ${r.next}`,
			);
			await refreshRun();
		});

	const decide = (route: string) =>
		act(async () => {
			if (!submission) return;
			const r = await sendJson<{ next: string }>(
				`${API}/submissions/${submission.id}/decision`,
				'POST',
				{
					route,
					reason: decision.reason,
					acknowledge_qualifications: decision.ack,
					idempotency_key: newKey(),
				},
			);
			setNote(`Decision recorded: ${sentence(route)}. ${r.next}`);
			await refreshRun();
		});

	const propose = () =>
		act(async () => {
			await sendJson(`${API}/eligibility`, 'POST', {
				lever_kind: proposal.kind,
				entity_id: proposal.entity,
				period_from: proposal.from,
				period_to: proposal.to,
				max_share_pct: Number(proposal.share),
				label: proposal.label,
				evidence_ref: proposal.evidence,
				reason: proposal.reason,
				idempotency_key: newKey(),
			});
			setNote('Proposed: it bounds nothing until the Financial Controller approves it.');
			await loadEligibility();
		});

	const decideRecord = (id: string, verb: 'approve' | 'revoke') =>
		act(async () => {
			await sendJson(`${API}/eligibility/${id}/${verb}`, 'POST', {
				reason: verb === 'approve' ? 'Checked against the evidence' : 'No longer eligible',
			});
			await loadEligibility();
		});

	if (st && !st.v1)
		return <p className={styles.status}>Decision optimization is switched off.</p>;

	const objectives = (cat?.objectives ?? []).filter((o) => o.availability === 'AVAILABLE');
	const months = baseline?.periods_reported_covered ?? [];
	const lastMonth = run?.result.horizon.objective_month;

	return (
		<section
			className="mt-4 rounded-[28px] bg-[var(--ff-surface-3)] p-[clamp(14px,1.4vw,24px)]"
			aria-label="Optimization inspector"
		>
			<div className="flex flex-wrap items-center gap-2">
				<h3 className="m-0 mr-2 text-[1rem] font-[650] text-[var(--ff-title,var(--ff-fg))]">
					Optimize decision
				</h3>
				{baseline ? <Pill>{baseline.label}</Pill> : null}
				{baseline && baseline.coverage !== 'COMPLETE' ? (
					<Pill tone="warn">FY {months.length} of 12 months modelled</Pill>
				) : null}
				{baseline && baseline.basis !== 'APPROVED_OUTLOOK' ? (
					<Pill tone="warn">Conditional — provisional bridge</Pill>
				) : null}
				{run?.freshness.stale ? <Pill tone="bad">Blocked — source changed</Pill> : null}
				<Pill>Simulation · verified candidates only · not official</Pill>
			</div>

			<div className="mt-3 grid gap-[clamp(12px,1.4vw,24px)] lg:grid-cols-[minmax(260px,0.9fr)_1.6fr]">
				{/* LEFT: problem and levers */}
				<div className="max-h-[56vh] overflow-auto rounded-2xl bg-[var(--ff-surface-2)] p-3 text-[0.84rem]">
					<label className={styles.field}>
						Baseline (pinned)
						<select
							value={baseline?.id ?? ''}
							onChange={(e) =>
								setBaseline(baselines.find((b) => b.id === e.target.value) ?? null)
							}
						>
							<option value="">—</option>
							{baselines
								.filter((b) => b.status !== 'BLOCKED')
								.map((b) => (
									<option key={b.id} value={b.id}>
										{b.label} · {sentence(b.status)}
									</option>
								))}
						</select>
					</label>
					<label className={styles.field}>
						Downside scenario (optional)
						<select value={scenario} onChange={(e) => setScenario(e.target.value)}>
							<option value="">None — the baseline itself</option>
							{scenarios.map((s) => (
								<option key={s.scenario_id} value={s.scenario_id}>
									{s.display_name} · revision {s.revision}
								</option>
							))}
						</select>
					</label>
					<fieldset className="mt-2">
						<legend className="mb-1 text-[var(--ff-fg-muted)]">
							Business objective
						</legend>
						{objectives.map((o) => (
							<label key={o.id} className="flex items-start gap-2 py-0.5">
								<input
									type="radio"
									name="objective"
									checked={objective === o.id}
									onChange={() => setObjective(o.id)}
								/>
								<span>
									{o.label}
									<span className="block text-[0.74rem] text-[var(--ff-fg-muted)]">
										{o.meaning}
									</span>
								</span>
							</label>
						))}
					</fieldset>
					<fieldset className="mt-2">
						<legend className="mb-1 text-[var(--ff-fg-muted)]">
							Approved controllable levers
						</legend>
						<label className="flex items-center gap-2">
							<input
								type="checkbox"
								checked={levers.capex}
								onChange={(e) => setLevers({ ...levers, capex: e.target.checked })}
							/>
							Defer capex by
							<select
								value={levers.defer}
								onChange={(e) => setLevers({ ...levers, defer: e.target.value })}
								aria-label="Months of deferral"
							>
								{[1, 2, 3, 4, 6].map((m) => (
									<option key={m} value={m}>
										{m} month{m > 1 ? 's' : ''}
									</option>
								))}
							</select>
						</label>
						<label className="flex items-center gap-2">
							<input
								type="checkbox"
								checked={levers.opex}
								onChange={(e) => setLevers({ ...levers, opex: e.target.checked })}
							/>
							Reduce discretionary opex
						</label>
						<p className="mt-1 text-[0.74rem] text-[var(--ff-fg-muted)]">
							Bounds come from approved eligibility records only (
							{elig?.approved ?? 0} approved). Capex cancellation and other levers are
							not enabled in this release.
						</p>
					</fieldset>
					<fieldset className="mt-2">
						<legend className="mb-1 text-[var(--ff-fg-muted)]">
							Entities whose levers may move
						</legend>
						<div className="flex flex-wrap gap-1.5">
							{(elig?.entities ?? []).map((e) => (
								<label
									key={e.id}
									className="flex items-center gap-1 rounded-full bg-[var(--ff-surface)] px-2.5 py-0.5"
								>
									<input
										type="checkbox"
										checked={scope.includes(e.id)}
										onChange={(ev) =>
											setScope((s) =>
												ev.target.checked
													? [...s, e.id]
													: s.filter((x) => x !== e.id),
											)
										}
									/>
									{e.name}
								</label>
							))}
						</div>
					</fieldset>
					<label className={`${styles.field} mt-2`}>
						Maximum facility use (optional, tightens the treasury limit)
						<input
							value={cap}
							onChange={(e) => setCap(e.target.value)}
							inputMode="decimal"
						/>
					</label>
					<p className="mt-2 text-[0.74rem] text-[var(--ff-fg-muted)]">
						Hard constraints (read-only): cash floor for every entity and month ·
						facility cap · no unfunded shortfall · statement ties · closed months locked
						· deferrals land inside the modelled months.
					</p>
					{baseline && baseline.basis !== 'APPROVED_OUTLOOK' ? (
						<label className="mt-2 flex items-start gap-2">
							<input
								type="checkbox"
								checked={provisional}
								onChange={(e) => setProvisional(e.target.checked)}
							/>
							<span>
								Run as a provisional experiment on the working-estimate bridge (no
								released outlook exists).
							</span>
						</label>
					) : null}
					<div className="mt-3 flex flex-wrap gap-2">
						<button
							type="button"
							className={E.ghostBtn}
							disabled={busy || !baseline}
							onClick={() => void validate()}
						>
							Validate
						</button>
						<button
							type="button"
							className={E.ghostBtn}
							disabled={busy || !baseline || !can('solve')}
							onClick={() => void solve()}
						>
							Run
						</button>
					</div>
					{validation ? (
						<div className="mt-2" aria-live="polite">
							<Pill tone={validation.status === 'BLOCKED' ? 'bad' : 'warn'}>
								{/* the status word only: the reasons are listed below (no message twice) */}
								{validation.label.split(' — ')[0]}
							</Pill>
							<ul className={styles.inspectorList}>
								{validation.hard_blockers.map((b) => (
									<li key={`b-${b.code}-${b.message}`}>
										<strong>{sentence(b.code)}</strong> — {b.message}
									</li>
								))}
								{validation.warnings.map((w) => (
									<li key={`w-${w.code}`}>{w.message}</li>
								))}
							</ul>
						</div>
					) : null}
				</div>

				{/* RIGHT: verified options */}
				<div className="min-w-0">
					<div
						role="tablist"
						aria-label="Optimization sections"
						className="mb-2 flex gap-2"
					>
						{(
							[
								['options', 'Verified options'],
								['levers', 'Levers & eligibility'],
								['evidence', 'Solver & verification'],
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

					{tab === 'options' ? (
						<div role="tabpanel" aria-label="Verified options">
							{!run ? (
								<p className={styles.status}>
									Choose the problem on the left and run it: no action and up to
									three verified options appear here.
								</p>
							) : (
								<>
									<p className={styles.inspectorMeta}>
										{sentence(run.outcome)} ·{' '}
										{sentence(run.business_eligibility)} ·{' '}
										{run.result.horizon.window_label}
									</p>
									<div className="max-h-[24vh] overflow-auto rounded-2xl bg-[var(--ff-surface-2)] p-3">
										<table
											className="w-full border-collapse text-[0.82rem]"
											aria-label="Options"
										>
											<thead>
												<tr className="text-left text-[var(--ff-fg-muted)]">
													<th className="py-1 pr-3 font-medium">
														Option
													</th>
													<th className="py-1 pr-3 font-medium">
														Status
													</th>
													<th className="py-1 pr-3 text-right font-medium">
														Net cash
														{lastMonth ? ` at ${lastMonth}` : ''}
													</th>
													<th className="py-1 pr-3 text-right font-medium">
														EBITDA change
													</th>
													<th className="py-1 pr-3 text-right font-medium">
														Levers moved
													</th>
												</tr>
											</thead>
											<tbody>
												{run.candidates.map((c) => (
													<tr
														key={c.candidate_id}
														className={`cursor-pointer border-t border-[var(--ff-border-subtle)] ${selected === c.candidate_id ? 'bg-[var(--ff-surface)]' : ''}`}
														onClick={() => setSelected(c.candidate_id)}
													>
														<td className="py-1.5 pr-3">
															{c.candidate_key === 'NO_ACTION'
																? 'No action'
																: c.objective_label}
															{c.primary ? ' · asked' : ''}
														</td>
														<td className="py-1.5 pr-3">
															<Pill tone={statusTone(c.status)}>
																{c.label}
															</Pill>
															{c.dominated_by ? (
																<span className="ml-1 text-[0.72rem] text-[var(--ff-fg-muted)]">
																	dominated
																</span>
															) : null}
														</td>
														<td className="py-1.5 pr-3 text-right tabular-nums">
															{money(
																c.verified.objectives
																	.max_net_cash_end?.candidate,
															)}
														</td>
														<td className="py-1.5 pr-3 text-right tabular-nums">
															{money(
																c.verified.objectives
																	.min_ebitda_disruption
																	?.candidate,
															)}
														</td>
														<td className="py-1.5 pr-3 text-right tabular-nums">
															{money(c.verified.lever_totals.total)}
														</td>
													</tr>
												))}
											</tbody>
										</table>
									</div>
									{cand ? (
										<div className="mt-2 grid gap-2 md:grid-cols-2">
											<div className="max-h-[20vh] overflow-auto rounded-2xl bg-[var(--ff-surface-2)] p-3 text-[0.8rem]">
												<p className="m-0 mb-1 font-[650]">
													Constraint headroom
												</p>
												<ul className={styles.inspectorList}>
													{cand.verified.headroom.entities.map((e) => (
														<li key={e.entity_id}>
															{e.entity}:{' '}
															{money(e.candidate.headroom)} above the
															floor at its lowest (
															{e.candidate.worst_period}; no action{' '}
															{money(e.baseline.headroom)})
														</li>
													))}
												</ul>
											</div>
											<div className="max-h-[20vh] overflow-auto rounded-2xl bg-[var(--ff-surface-2)] p-3 text-[0.8rem]">
												<p className="m-0 mb-1 font-[650]">
													Financial impact
												</p>
												<ul className={styles.inspectorList}>
													{cand.verified.kpis
														.filter((k) => k.unit === 'currency')
														.map((k) => (
															<li key={k.kpi}>
																{k.label} ({k.window_label}):{' '}
																{money(k.scenario.covered)} · change{' '}
																{money(k.delta.covered)}
															</li>
														))}
												</ul>
											</div>
										</div>
									) : null}
									{brief ? (
										<div className="mt-2 rounded-2xl bg-[var(--ff-surface-2)] p-3 text-[0.8rem]">
											<p className="m-0 mb-1 font-[650]">AI Insights</p>
											<ol className="m-0 pl-5">
												{brief.output.verified_facts.map((f) => (
													<li key={f.id}>{f.statement} · verified</li>
												))}
												{brief.output.risk_flags.slice(0, 3).map((r) => (
													<li key={r}>{r}</li>
												))}
											</ol>
											<p className={styles.inspectorMeta}>
												{brief.abstention_reason} · {brief.note}
											</p>
										</div>
									) : null}
									{cand && cand.status === 'VERIFIED' ? (
										<div className="mt-2 flex flex-wrap items-end gap-2">
											<button
												type="button"
												className={E.ghostBtn}
												disabled={busy}
												onClick={() => void explain()}
											>
												Explain trade-offs
											</button>
											{!submission &&
											can('submit') &&
											run.outcome !== 'NO_ACTION_REQUIRED' ? (
												<>
													<label
														className={`${styles.field} min-w-[16rem] flex-1`}
													>
														Why this option (for the decision owner)
														<input
															value={rationale}
															onChange={(e) =>
																setRationale(e.target.value)
															}
														/>
													</label>
													<button
														type="button"
														className={E.ghostBtn}
														disabled={
															busy || rationale.trim().length < 10
														}
														onClick={() => void submit()}
													>
														Submit for review
													</button>
												</>
											) : null}
										</div>
									) : null}
									{submission ? (
										<div className="mt-2 rounded-2xl bg-[var(--ff-surface-2)] p-3 text-[0.8rem]">
											<p className="m-0">
												Draft proposal in Work (task{' '}
												{submission.work_item_id}) ·{' '}
												{submission.route
													? `decided: ${sentence(submission.route)}`
													: 'awaiting the decision owner'}{' '}
												·{' '}
												<a
													href={`/home?cockpit=${submission.work_item_id}`}
												>
													Open in the Task Cockpit
												</a>
											</p>
											{!submission.route && can('approve') ? (
												<div className="mt-2 flex flex-wrap items-end gap-2">
													<label
														className={`${styles.field} min-w-[16rem] flex-1`}
													>
														Reason
														<input
															value={decision.reason}
															onChange={(e) =>
																setDecision({
																	...decision,
																	reason: e.target.value,
																})
															}
														/>
													</label>
													{cand?.qualifications.length ? (
														<label className="flex items-center gap-1.5">
															<input
																type="checkbox"
																checked={decision.ack}
																onChange={(e) =>
																	setDecision({
																		...decision,
																		ack: e.target.checked,
																	})
																}
															/>
															I acknowledge:{' '}
															{cand.qualifications
																.map(sentence)
																.join(', ')}
														</label>
													) : null}
													<button
														type="button"
														className={E.ghostBtn}
														disabled={busy}
														onClick={() =>
															void decide('ACCEPT_AS_TARGET_INPUT')
														}
													>
														Accept as target input
													</button>
													<button
														type="button"
														className={E.ghostBtn}
														disabled={busy}
														onClick={() =>
															void decide('REQUEST_REVISION')
														}
													>
														Request revision
													</button>
													<button
														type="button"
														className={E.ghostBtn}
														disabled={busy}
														onClick={() => void decide('REJECT')}
													>
														Reject
													</button>
												</div>
											) : null}
										</div>
									) : null}
								</>
							)}
						</div>
					) : null}

					{tab === 'levers' ? (
						<div role="tabpanel" aria-label="Levers and eligibility">
							{cand?.verified.levers.length ? (
								<div className="mb-2 max-h-[20vh] overflow-auto rounded-2xl bg-[var(--ff-surface-2)] p-3">
									<table
										className="w-full border-collapse text-[0.8rem]"
										aria-label="Lever values"
									>
										<thead>
											<tr className="text-left text-[var(--ff-fg-muted)]">
												<th className="pr-3 font-medium">Lever</th>
												<th className="pr-3 font-medium">Entity</th>
												<th className="pr-3 font-medium">Month</th>
												<th className="pr-3 text-right font-medium">
													Amount
												</th>
												<th className="pr-3 font-medium">Evidence</th>
											</tr>
										</thead>
										<tbody>
											{cand.verified.levers.map((l) => (
												<tr
													key={`${l.kind}-${l.entity_id}-${l.period}`}
													className="border-t border-[var(--ff-border-subtle)]"
												>
													<td className="pr-3">{l.label}</td>
													<td className="pr-3">{l.entity}</td>
													<td className="pr-3">
														{l.period_label}
														{l.target_period
															? ` → ${l.target_period}`
															: ''}
													</td>
													<td className="pr-3 text-right tabular-nums">
														{money(l.amount)}
													</td>
													<td className="pr-3">{l.evidence_ref}</td>
												</tr>
											))}
										</tbody>
									</table>
								</div>
							) : null}
							<div className="max-h-[22vh] overflow-auto rounded-2xl bg-[var(--ff-surface-2)] p-3">
								<p className="m-0 mb-1 text-[0.8rem] text-[var(--ff-fg-muted)]">
									{elig?.rule}
								</p>
								<table
									className="w-full border-collapse text-[0.8rem]"
									aria-label="Eligibility register"
								>
									<tbody>
										{(elig?.records ?? []).map((r) => (
											<tr
												key={r.id}
												className="border-t border-[var(--ff-border-subtle)]"
											>
												<td className="pr-3">{r.label}</td>
												<td className="pr-3">
													{names[r.entity_id] ?? r.entity_id}
												</td>
												<td className="pr-3">
													{r.period_from}–{r.period_to}
												</td>
												<td className="pr-3">
													{r.max_share_pct !== null
														? `${r.max_share_pct}% of plan`
														: money(r.max_amount_per_month)}
												</td>
												<td className="pr-3">
													<Pill
														tone={
															r.state === 'APPROVED' ? 'ok' : 'warn'
														}
													>
														{sentence(r.state)}
													</Pill>
												</td>
												<td>
													{elig?.can_approve && r.state === 'PENDING' ? (
														<button
															type="button"
															className={E.ghostBtn}
															onClick={() =>
																void decideRecord(r.id, 'approve')
															}
														>
															Approve
														</button>
													) : null}
													{elig?.can_approve && r.state === 'APPROVED' ? (
														<button
															type="button"
															className={E.ghostBtn}
															onClick={() =>
																void decideRecord(r.id, 'revoke')
															}
														>
															Revoke
														</button>
													) : null}
												</td>
											</tr>
										))}
									</tbody>
								</table>
							</div>
							{elig?.can_propose ? (
								<div className={`${styles.controls} mt-2`}>
									<label className={styles.field}>
										Lever
										<select
											value={proposal.kind}
											onChange={(e) =>
												setProposal({ ...proposal, kind: e.target.value })
											}
										>
											<option value="discretionary_opex_reduce">
												Discretionary opex
											</option>
											<option value="capex_defer">Deferrable capex</option>
										</select>
									</label>
									<label className={styles.field}>
										Entity
										<select
											value={proposal.entity}
											onChange={(e) =>
												setProposal({ ...proposal, entity: e.target.value })
											}
										>
											<option value="">—</option>
											{(elig?.entities ?? []).map((e) => (
												<option key={e.id} value={e.id}>
													{e.name}
												</option>
											))}
										</select>
									</label>
									<label className={styles.field}>
										From
										<select
											value={proposal.from}
											onChange={(e) =>
												setProposal({ ...proposal, from: e.target.value })
											}
										>
											<option value="">—</option>
											{months.map((m) => (
												<option key={m}>{m}</option>
											))}
										</select>
									</label>
									<label className={styles.field}>
										To
										<select
											value={proposal.to}
											onChange={(e) =>
												setProposal({ ...proposal, to: e.target.value })
											}
										>
											<option value="">—</option>
											{months.map((m) => (
												<option key={m}>{m}</option>
											))}
										</select>
									</label>
									<label className={styles.field}>
										Share of plan (%)
										<input
											value={proposal.share}
											inputMode="decimal"
											onChange={(e) =>
												setProposal({ ...proposal, share: e.target.value })
											}
										/>
									</label>
									<label className={styles.field}>
										Label
										<input
											value={proposal.label}
											onChange={(e) =>
												setProposal({ ...proposal, label: e.target.value })
											}
										/>
									</label>
									<label className={styles.field}>
										Evidence reference
										<input
											value={proposal.evidence}
											onChange={(e) =>
												setProposal({
													...proposal,
													evidence: e.target.value,
												})
											}
										/>
									</label>
									<label className={styles.field}>
										Reason
										<input
											value={proposal.reason}
											onChange={(e) =>
												setProposal({ ...proposal, reason: e.target.value })
											}
										/>
									</label>
									<button
										type="button"
										className={E.ghostBtn}
										disabled={busy}
										onClick={() => void propose()}
									>
										Propose
									</button>
								</div>
							) : null}
						</div>
					) : null}

					{tab === 'evidence' ? (
						<div role="tabpanel" aria-label="Solver and verification">
							{run ? (
								<p className={styles.inspectorMeta}>
									Method {run.disclosure.method} ·{' '}
									{run.solver_build.scipy
										? `scipy ${run.solver_build.scipy}`
										: ''}{' '}
									(HiGHS bundled) · engine {run.engine_version} · solver{' '}
									{sentence(run.solver_status)} · verification{' '}
									{sentence(run.verification_status)} · claim{' '}
									{sentence(run.optimality_claim)} · input{' '}
									{run.input_hash.slice(0, 12)} · result{' '}
									{run.result_hash.slice(0, 12)}
								</p>
							) : null}
							{run ? (
								<ul className={styles.inspectorList}>
									<li>{run.disclosure.optimality}</li>
									<li>{run.disclosure.terminal_obligations}</li>
									<li>{run.disclosure.stress}</li>
									<li>{run.disclosure.operational}</li>
								</ul>
							) : null}
							{evidence ? (
								<div className="max-h-[30vh] overflow-auto rounded-2xl bg-[var(--ff-surface-2)] p-3">
									<table
										className="w-full border-collapse text-[0.8rem]"
										aria-label="Verification controls"
									>
										<tbody>
											{evidence.candidate.receipt.controls.map((c) => (
												<tr
													key={c.id}
													className="border-t border-[var(--ff-border-subtle)]"
												>
													<td className="pr-3">{sentence(c.id)}</td>
													<td className="pr-3">{sentence(c.level)}</td>
													<td className="pr-3">
														<Pill tone={statusTone(c.status)}>
															{sentence(c.status)}
														</Pill>
													</td>
													<td>{c.detail}</td>
												</tr>
											))}
										</tbody>
									</table>
								</div>
							) : (
								<p className={styles.status}>
									Select an option to see its verification receipt.
								</p>
							)}
						</div>
					) : null}
				</div>
			</div>
			{note ? (
				<p className={`${styles.status} mt-2`} role="status">
					{note}
				</p>
			) : null}
		</section>
	);
}

export const isOptimizationInspector = (inspectorId: string): boolean =>
	inspectorId === 'optimization_inspector';
