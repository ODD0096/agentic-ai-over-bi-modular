'use client';

/* The canonical project wizard (Step 04 §3): five screens in one centred glass pop-up — type & goal, scope & period,
   people & AI plan, deadlines, review & create. Everything it shows comes from the API's read-only plan
   (POST /projects/plan); nothing is written before Create, which makes the project, the pinned process and the FP&A
   workspace reference in one transaction (POST /projects/create-from-template, idempotent by key). Readiness is
   shown as the server states it: "not verified" is never presented as ready. It replaces the legacy FP&A wizard for
   W01; there is one wizard, not a wizard inside a wizard. */

import { useRouter } from 'next/navigation';
import { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react';
import { Dialog } from '@/components/fpa/ui';
import { WorkError } from '@/components/work/api';
import { Info } from '@/components/work/InsightCards';
import { ErrorBox, humanize, useLoad } from '@/components/work/ui';
import { projectsApi, type Plan, type PlanInput, type ReadinessState } from './api';
import s from './projects.module.css';

const SCREENS = [
	'Type & goal',
	'Scope & period',
	'People & AI plan',
	'Deadlines',
	'Review & create',
] as const;
type Priority = NonNullable<PlanInput['priority']>;
const PRIORITY: Priority[] = ['low', 'normal', 'high', 'urgent'];

export const STATE_WORD: Record<ReadinessState, string> = {
	VERIFIED_READY: 'Verified',
	PARTIAL: 'Partial',
	MISSING: 'Missing',
	STALE: 'Stale',
	NOT_VERIFIED: 'Not verified',
	BLOCKED: 'Blocked',
};

export function stateClass(st: string): string {
	if (st === 'VERIFIED_READY') return `${s.state} ${s.stateOk}`;
	if (st === 'NOT_VERIFIED' || st === 'PARTIAL') return `${s.state} ${s.stateWarn}`;
	return `${s.state} ${s.stateBad}`;
}

function newKey(): string {
	return typeof crypto !== 'undefined' && 'randomUUID' in crypto
		? crypto.randomUUID()
		: `k-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

function dayLabel(d: string | null | undefined): string {
	if (!d) return '—';
	const x = new Date(`${d.slice(0, 10)}T12:00:00Z`);
	return x.toLocaleDateString('en-GB', {
		weekday: 'short',
		day: 'numeric',
		month: 'short',
		year: 'numeric',
		timeZone: 'UTC',
	});
}

export function ProjectWizard({
	init,
	onClose,
}: {
	init?: { template?: string; fiscal_year?: number };
	onClose: () => void;
}) {
	const router = useRouter();
	const uid = useId();
	const tpl = useLoad(() => projectsApi.templates(), []);
	const [step, setStep] = useState(0);
	const [key, setKey] = useState<string>(init?.template ?? 'W01');
	const [fy, setFy] = useState<number>(init?.fiscal_year ?? new Date().getFullYear() + 1);
	const [name, setName] = useState<string | null>(null);
	const [goal, setGoal] = useState('');
	const [priority, setPriority] = useState<Priority>('normal');
	const [entities, setEntities] = useState<string[] | null>(null);
	const [cutoff, setCutoff] = useState<string | null>(null);
	const [owners, setOwners] = useState<Record<string, string>>({});
	const [due, setDue] = useState<Record<string, string>>({});
	const [lead, setLead] = useState('');
	const [accept, setAccept] = useState(false);
	const [plan, setPlan] = useState<Plan | null>(null);
	const [planErr, setPlanErr] = useState<unknown>(null);
	const [planning, setPlanning] = useState(false);
	const [busy, setBusy] = useState(false);
	const [err, setErr] = useState<unknown>(null);
	const [touched, setTouched] = useState(false);
	const idem = useRef<string>(newKey());
	const lock = useRef(false);
	const seq = useRef(0);
	const heading = useRef<HTMLHeadingElement>(null);
	const close = () => {
		if (!lock.current) onClose();
	};

	const list = tpl.data?.templates ?? [];
	const chosen = list.find((t) => t.key === key) ?? null;
	const projectName =
		name ??
		(chosen?.artifact_kind === 'budget_cycle'
			? `Annual budget FY${fy} — Budget submissions`
			: `Annual budget FY${fy} — Set financial targets`);
	const nameOk = projectName.trim().length >= 3 && projectName.trim().length <= 120;

	// until the person changes it, the scope is every entity they cover (named by the server's first plan)
	const derived =
		entities ?? plan?.entities.filter((e) => e.covered).map((e) => e.entity_id) ?? null;
	// stable by content: a new plan with the same entities must not count as a changed input (else re-plan forever)
	const scopeKey = derived ? derived.join('|') : null;
	const scope = useMemo(
		() => (scopeKey === null ? null : scopeKey === '' ? [] : scopeKey.split('|')),
		[scopeKey],
	);
	const input = useMemo<PlanInput>(
		() => ({
			template_key: key,
			name: projectName.trim(),
			goal: goal.trim() || undefined,
			priority,
			fiscal_year: fy,
			entity_scope: scope ?? [],
			actuals_cutoff: cutoff ?? undefined,
			owners,
			due,
			project_lead: lead || undefined,
		}),
		[key, projectName, goal, priority, fy, scope, cutoff, owners, due, lead],
	);

	// the read-only plan, re-asked (debounced) whenever an input changes from screen 2 on
	const replan = useCallback((body: PlanInput) => {
		const n = ++seq.current;
		setPlanning(true);
		projectsApi
			.plan(body)
			.then((p) => {
				if (n !== seq.current) return;
				setPlan(p);
				setPlanErr(null);
			})
			.catch((e: unknown) => n === seq.current && setPlanErr(e))
			.finally(() => n === seq.current && setPlanning(false));
	}, []);
	useEffect(() => {
		if (step < 1 || !chosen?.can_start) return;
		const t = setTimeout(() => replan(input), 300);
		return () => clearTimeout(t);
	}, [input, step, chosen?.can_start, replan]);
	useEffect(() => {
		heading.current?.focus();
	}, [step]);

	const change =
		<T,>(set: (v: T) => void) =>
		(v: T) => {
			set(v);
			setAccept(false);
			setErr(null);
		};
	const toggleEntity = (id: string) => {
		// a scope change invalidates every people and agent suggestion (§3 P4-03)
		setEntities(() => {
			const base = scope ?? [];
			return base.includes(id) ? base.filter((x) => x !== id) : [...base, id].sort();
		});
		setOwners({});
		setLead('');
		setAccept(false);
	};

	const blockers = plan?.blocking_errors ?? [];
	const kinds = (k: string[]) => blockers.filter((b) => k.includes(b.kind));
	const fresh = !!plan && !planning;
	const can = [
		!!chosen?.can_start && nameOk,
		fresh && (scope?.length ?? 0) > 0 && !kinds(['input', 'data']).length,
		fresh && !kinds(['scope', 'assignment']).length,
		fresh && !kinds(['deadline']).length,
		fresh && plan.ready_to_create && accept && !busy,
	][step];

	const next = () => {
		setTouched(true);
		if (!can) return;
		setTouched(false);
		setStep((x) => Math.min(x + 1, SCREENS.length - 1));
	};

	const create = async () => {
		if (lock.current || !plan) return; // a double click creates once
		lock.current = true;
		setBusy(true);
		setErr(null);
		try {
			const out = await projectsApi.create({
				...input,
				template_version_id: plan.template.version_id,
				plan_hash: plan.plan_hash,
				accept_plan: true,
				idempotency_key: idem.current,
			});
			router.push(out.href); // the page changes; the wizard goes with it
		} catch (e) {
			setErr(e);
			lock.current = false;
			setBusy(false);
			if (
				e instanceof WorkError &&
				['PLAN_CHANGED', 'SCOPE_CHANGED', 'TEMPLATE_CHANGED'].includes(e.code ?? '')
			) {
				setAccept(false);
				replan(input);
			}
		}
	};

	const names = new Map(
		(plan?.stages ?? []).flatMap((g) =>
			g.steps.flatMap((st) => st.candidates.map((c) => [c.user_id, c.name] as const)),
		),
	);
	const ent = new Map((plan?.entities ?? []).map((e) => [e.entity_id, e.name]));

	return (
		<Dialog
			title="New project"
			sub="Plan a business process with its people and deadlines"
			onClose={close}
			side
		>
			<div className={s.wiz}>
				<ol className={s.progress} aria-label={`Step ${step + 1} of ${SCREENS.length}`}>
					{SCREENS.map((x, i) => (
						<li
							key={x}
							className={`${s.seg} ${i < step ? s.segDone : ''} ${i === step ? s.segOn : ''}`}
							aria-current={i === step ? 'step' : undefined}
						>
							<span className={s.segLabel}>{x}</span>
						</li>
					))}
				</ol>
				<h3 ref={heading} tabIndex={-1} className={s.h}>
					{step + 1}. {SCREENS[step]}
				</h3>

				{step === 0 ? (
					<>
						<p className={s.helper}>
							Pick the process to run. Nothing is created until the last screen.
						</p>
						<ErrorBox error={tpl.error} />
						<fieldset className={`${s.cards} ${s.bare}`}>
							<legend className={s.srOnly}>Process</legend>
							{list.map((t) => (
								<label
									key={t.key}
									className={`${s.card} ${key === t.key ? s.cardOn : ''} ${t.can_start ? '' : s.cardOff}`}
								>
									<input
										type="radio"
										className={s.radio}
										name={`${uid}-tpl`}
										checked={key === t.key}
										disabled={!t.can_start}
										onChange={() => change(setKey)(t.key)}
									/>
									<span className={s.cardTitle}>{t.title}</span>
									<span className={s.meta}>
										Version {t.version} · {t.stage_count} stages · gates{' '}
										{t.gates.join(', ')}
									</span>
									{t.can_start ? (
										<span className={s.cardText}>{t.deliverable}</span>
									) : (
										<span className={s.cardText}>{t.why_not}</span>
									)}
								</label>
							))}
						</fieldset>
						{chosen?.can_start ? (
							<>
								<p className={s.calm}>
									<b>{chosen.stage_count} stages:</b>{' '}
									{chosen.stages.map((g) => g.stage).join(' → ')}
								</p>
								<div className={s.fields}>
									<label className={s.field}>
										<span className={s.label}>Project name</span>
										<input
											className={s.input}
											value={projectName}
											maxLength={120}
											onChange={(e) => change(setName)(e.target.value)}
										/>
										{touched && !nameOk ? (
											<span className={s.fieldError}>
												3 to 120 characters.
											</span>
										) : null}
									</label>
									<label className={s.field}>
										<span className={s.label}>Fiscal year</span>
										<select
											className={s.select}
											value={fy}
											onChange={(e) => change(setFy)(Number(e.target.value))}
										>
											{[0, 1, 2].map((d) => {
												const y = new Date().getFullYear() + d;
												return (
													<option key={y} value={y}>
														FY{y}
													</option>
												);
											})}
										</select>
									</label>
								</div>
								<label className={s.field}>
									<span className={s.label}>Business goal (optional)</span>
									<textarea
										className={s.textarea}
										value={goal}
										maxLength={2000}
										onChange={(e) => change(setGoal)(e.target.value)}
									/>
									<span className={s.hint}>
										Your own words: kept as stated, not treated as verified
										evidence.
									</span>
								</label>
								<div className={s.field}>
									<span className={s.label} id={`${uid}-prio`}>
										Priority
									</span>
									<div
										className={s.segmented}
										role="radiogroup"
										aria-labelledby={`${uid}-prio`}
									>
										{PRIORITY.map((p) => (
											<button
												key={p}
												type="button"
												role="radio"
												aria-checked={priority === p}
												className={`${s.segOpt} ${priority === p ? s.segOptOn : ''}`}
												onClick={() => change(setPriority)(p)}
											>
												{p[0].toUpperCase() + p.slice(1)}
											</button>
										))}
									</div>
								</div>
							</>
						) : null}
					</>
				) : null}

				{step >= 1 && !plan ? (
					<>
						<ErrorBox error={planErr} />
						{!planErr ? (
							<p className={s.calm}>Checking scope, people and data…</p>
						) : null}
					</>
				) : null}

				{step === 1 && plan ? (
					<>
						<p className={s.helper}>
							{plan.organisation.name} ({plan.organisation.resolved}). Choose the
							entities in scope and the last closed month of actuals.
						</p>
						<div className={s.grid2}>
							<div className={s.field}>
								<span className={s.label}>Legal entities</span>
								<ul className={`${s.wells} ${s.scrollBox}`}>
									{plan.entities.map((e) => (
										<li key={e.entity_id} className={s.well}>
											<label className={s.check}>
												<input
													type="checkbox"
													checked={(scope ?? []).includes(e.entity_id)}
													disabled={!e.covered}
													onChange={() => toggleEntity(e.entity_id)}
												/>
												<span className={s.wellMain}>
													<span className={s.wellTitle}>{e.name}</span>
													<span className={s.wellSub}>
														{e.covered
															? e.entity_id
															: 'Outside your FP&A data scope'}
													</span>
												</span>
											</label>
										</li>
									))}
								</ul>
								<span className={s.hint}>
									Changing the scope clears the people chosen: eligibility is
									checked again.
								</span>
							</div>
							<div className={s.wiz}>
								<div className={s.fields}>
									<label className={s.field}>
										<span className={s.label}>Actuals cutoff</span>
										<select
											className={s.select}
											value={cutoff ?? plan.actuals_cutoff}
											onChange={(e) => change(setCutoff)(e.target.value)}
										>
											{plan.closed_periods.map((p) => (
												<option key={p} value={p}>
													{p} (closed)
												</option>
											))}
										</select>
									</label>
									<div className={s.field}>
										<span className={s.label}>Currency</span>
										<span className={s.calm}>
											{plan.currency ?? '—'} · from the finance data contract
										</span>
									</div>
								</div>
								<ReadinessPanel plan={plan} />
							</div>
						</div>
						<Issues items={kinds(['input', 'data']).map((b) => b.message)} />
					</>
				) : null}

				{step === 2 && plan ? (
					<div className={s.grid2}>
						<div className={s.wiz}>
							<label className={s.field}>
								<span className={s.label}>
									Project lead{' '}
									<Info
										label="How the lead is chosen"
										text="The lead must hold the Head of FP&A, FP&A analyst or CFO role and cover the whole scope. It is recorded apart from you, the creator."
									/>
								</span>
								<select
									className={s.select}
									value={lead}
									onChange={(e) => change(setLead)(e.target.value)}
								>
									<option value="">
										Default
										{plan.lead.name && !lead
											? ` · ${plan.lead.name} (${plan.lead.source === 'default_creator' ? 'you' : 'Head of FP&A'})`
											: ''}
									</option>
									{plan.lead.candidates.map((c) => (
										<option key={c.user_id} value={c.user_id}>
											{c.name} · {c.roles.join(', ')}
										</option>
									))}
								</select>
								{plan.lead.error ? (
									<span className={s.fieldError}>{plan.lead.error.message}</span>
								) : null}
							</label>
							<div className={s.scrollBox}>
								{plan.stages.map((g, gi) => (
									<div key={g.stage}>
										<p className={s.stageHead}>
											{gi + 1}. {g.stage}
										</p>
										<ul className={s.wells}>
											{g.steps.map((st) => (
												<li key={st.key} className={s.well}>
													<span className={s.wellMain}>
														<span className={s.wellTitle}>
															{st.gate ? `${st.gate.id} · ` : ''}
															{st.gate ? st.gate.name : st.title}
														</span>
														<span className={s.wellSub}>
															{st.role_label}
															{st.suggested_owner
																? ` · suggested ${names.get(st.suggested_owner) ?? ''}`
																: ''}
															{st.why_suggested ? (
																<>
																	{' '}
																	<Info
																		label="Why suggested"
																		text={st.why_suggested}
																	/>
																</>
															) : null}
														</span>
														{st.conflict?.kind === 'hard' ? (
															<span className={s.fieldError}>
																{st.conflict.message}
															</span>
														) : st.advisory ? (
															<span className={s.hint}>
																{st.advisory}
															</span>
														) : null}
													</span>
													<label>
														<span className={s.srOnly}>
															Owner of {st.title}
														</span>
														<select
															className={s.select}
															value={owners[st.key] ?? ''}
															onChange={(e) =>
																change(setOwners)({
																	...owners,
																	[st.key]: e.target.value,
																})
															}
														>
															<option value="">
																{st.candidates.length > 1
																	? `Shared queue (${st.candidates.length} eligible)`
																	: st.candidates.length === 1
																		? `${st.candidates[0].name} (only eligible)`
																		: 'Nobody eligible'}
															</option>
															{st.candidates.map((c) => (
																<option
																	key={c.user_id}
																	value={c.user_id}
																>
																	{c.name} · {c.open_items} open
																</option>
															))}
														</select>
													</label>
													{st.ineligible.length ? (
														<Info
															label="Not eligible"
															text={st.ineligible
																.map(
																	(x) =>
																		`${x.name} ${x.why ?? ''}`,
																)
																.join('. ')}
														/>
													) : null}
												</li>
											))}
										</ul>
									</div>
								))}
							</div>
						</div>
						<aside className={s.panel} aria-label="AI plan assistant">
							<h4 className={s.panelTitle}>AI plan assistant</h4>
							<p className={s.calm}>{plan.ai_suggestions.note}</p>
							<p className={s.calm}>
								Agents read and propose; people stay accountable. Each gate gets the{' '}
								<b>workflow review agent</b> after the human decision, and the{' '}
								<b>decision preparer</b> can prepare any task on request.
							</p>
							<p className={s.calm}>
								People are checked against the role and the whole scope now, again
								on Create, and again when each step starts.
							</p>
							{plan.advisory_warnings.length ? (
								<>
									<h4 className={s.panelTitle}>Worth a look</h4>
									<ul className={s.issues}>
										{groupWarnings(plan.advisory_warnings)
											.slice(0, 6)
											.map((w) => (
												<li key={w}>{w}</li>
											))}
									</ul>
								</>
							) : null}
						</aside>
					</div>
				) : null}

				{step === 3 && plan ? (
					<>
						<p className={s.calm}>
							<b>Working days only; holidays are not yet considered.</b> Time zone{' '}
							{plan.calendar.timezone}, deadlines at 18:00 local.{' '}
							<Info label="Calendar" text={plan.calendar.note} />
						</p>
						<div className={s.scrollBox}>
							{plan.stages.map((g, gi) => (
								<div key={g.stage}>
									<p className={s.stageHead}>
										{gi + 1}. {g.stage}
									</p>
									<ul className={s.wells}>
										{g.steps.map((st) => (
											<li key={st.key} className={s.well}>
												<span className={s.wellMain}>
													<span className={s.wellTitle}>
														{st.gate
															? `${st.gate.id} · ${st.gate.name}`
															: st.title}
													</span>
													<span className={s.wellSub}>
														Suggested {dayLabel(st.suggested_due)}
													</span>
													{st.due_conflict ? (
														<span
															className={
																st.due_conflict.kind === 'hard'
																	? s.fieldError
																	: s.hint
															}
														>
															{st.due_conflict.message}
														</span>
													) : null}
												</span>
												<label>
													<span className={s.srOnly}>
														Due date of {st.title}
													</span>
													<input
														type="date"
														className={s.input}
														value={due[st.key] ?? st.due}
														onChange={(e) =>
															change(setDue)({
																...due,
																[st.key]: e.target.value,
															})
														}
													/>
												</label>
											</li>
										))}
									</ul>
								</div>
							))}
						</div>
						<p className={s.calm}>
							Planned completion{' '}
							<b>{dayLabel(plan.stages.at(-1)?.steps.at(-1)?.due)}</b>: a plan from
							the template&apos;s service levels, not a promise. Each step&apos;s real
							task is made when the step starts.
						</p>
					</>
				) : null}

				{step === 4 && plan ? (
					<div className={s.grid2}>
						<dl className={s.manifest}>
							<dt>Process</dt>
							<dd>
								{plan.template.title} · {plan.template.key} version{' '}
								{plan.template.version}{' '}
								<Info label="Pinned version hash" text={plan.template.hash} />
							</dd>
							<dt>Organisation</dt>
							<dd>{plan.organisation.name}</dd>
							<dt>Project</dt>
							<dd>
								{projectName} · FY{fy} · {priority}
							</dd>
							{goal.trim() ? (
								<>
									<dt>Goal</dt>
									<dd>{goal.trim()} (your words)</dd>
								</>
							) : null}
							<dt>Scope</dt>
							<dd>{(scope ?? []).map((e) => ent.get(e) ?? e).join(', ')}</dd>
							<dt>Actuals cutoff</dt>
							<dd>{plan.actuals_cutoff}</dd>
							<dt>Lead</dt>
							<dd>
								{plan.lead.name ?? '—'} · created by {plan.creator.name}
							</dd>
							<dt>Owners</dt>
							<dd>
								<ul className={s.ownerList}>
									{plan.stages
										.flatMap((g) => g.steps)
										.map((st) => (
											<li key={st.key}>
												<b>{st.gate ? st.gate.id : st.title}</b> ·{' '}
												{st.owner_name ??
													(st.candidates.length === 1
														? st.candidates[0].name
														: `${st.role_label} queue`)}{' '}
												· {dayLabel(st.due)}
											</li>
										))}
								</ul>
							</dd>
							<dt>Data</dt>
							<dd>
								{plan.readiness.start.data_review_required
									? 'Data review required: present but not certified'
									: 'Verified'}
								{plan.readiness.report ? (
									<>
										{' · '}
										<span className={s.mono}>{plan.readiness.report.ref}</span>
									</>
								) : null}
							</dd>
							<dt>AI tasks</dt>
							<dd>None accepted</dd>
						</dl>
						<div className={s.panel}>
							<h4 className={s.panelTitle}>On Create</h4>
							<ul className={s.issues}>
								{plan.on_create.map((x) => (
									<li key={x}>{x}</li>
								))}
							</ul>
							<p className={s.calm}>
								Official baseline sign-off and target approval stay blocked until
								the data is certified.{' '}
								<Info
									label="Why"
									text={plan.readiness.certification.reasons.join(' ')}
								/>
							</p>
							<Issues items={blockers.map((b) => b.message)} />
							<label className={s.check}>
								<input
									type="checkbox"
									checked={accept}
									onChange={(e) => setAccept(e.target.checked)}
								/>
								<span className={s.calm}>
									I accept this plan: owners, lead and deadlines as shown.
								</span>
							</label>
						</div>
					</div>
				) : null}

				{step >= 1 ? <ErrorBox error={plan ? planErr : null} /> : null}
				<ErrorBox error={err} />

				<div className={s.foot}>
					<span className={s.hint} aria-live="polite">
						{planning ? 'Re-checking…' : ''}
					</span>
					<div className={s.footRight}>
						{step > 0 ? (
							<button
								type="button"
								className={s.ghost}
								onClick={() => setStep((x) => x - 1)}
								disabled={busy}
							>
								Back
							</button>
						) : (
							<button type="button" className={s.ghost} onClick={close}>
								Cancel
							</button>
						)}
						{step < SCREENS.length - 1 ? (
							<button
								type="button"
								className={s.solid}
								onClick={next}
								disabled={!can}
							>
								Next
							</button>
						) : (
							<button
								type="button"
								className={s.solid}
								onClick={create}
								disabled={!can}
							>
								{busy ? 'Creating…' : 'Create project'}
							</button>
						)}
					</div>
				</div>
			</div>
		</Dialog>
	);
}

function Issues({ items }: { items: string[] }) {
	if (!items.length) return null;
	return (
		<ul className={s.issues} aria-label="To resolve">
			{items.map((m) => (
				<li key={m}>{m}</li>
			))}
		</ul>
	);
}

function ReadinessPanel({ plan }: { plan: Plan }) {
	const r = plan.readiness;
	return (
		<section className={s.panel} aria-label="Data readiness">
			<h4 className={s.panelTitle}>Data readiness</h4>
			<p className={s.calm}>
				{r.start.allowed
					? r.start.data_review_required
						? 'The project can start; the data is present but not certified, so it is marked Data review required.'
						: 'The data is verified for this project.'
					: 'The project cannot start yet: required data is not available.'}{' '}
				<Info label="Start policy" text={r.start.policy.text} />
			</p>
			<div className={s.chips}>
				{r.badges.map((b) => (
					<span key={b.id} className={s.chip}>
						{b.label} <Info label={b.label} text={b.detail} />
					</span>
				))}
			</div>
			<details className={s.details}>
				<summary>
					{r.items.length} data sets ·{' '}
					{r.items.some((i) => i.state === 'VERIFIED_READY')
						? 'see each status'
						: 'none certified yet'}
				</summary>
				<ul className={`${s.wells} ${s.scrollBox}`}>
					{r.items.map((i) => (
						<li key={i.data_need} className={s.well}>
							<span className={s.wellMain}>
								<span className={s.wellTitle}>{humanize(i.data_need)}</span>
								<span className={s.wellSub}>
									{i.rows.toLocaleString('en-GB')} rows
									{i.product ? ` · ${i.product}` : ''}
								</span>
							</span>
							<span className={stateClass(i.state)}>{STATE_WORD[i.state]}</span>
							<Info label={`${humanize(i.data_need)}: why`} text={i.reason} />
						</li>
					))}
				</ul>
			</details>
			<p className={s.calm}>
				Baseline sign-off and target approval: <b>blocked until certified</b>.{' '}
				<Info
					label="Certification"
					text={`${r.certification.reasons.join(' ')} ${r.certification.note}`}
				/>
			</p>
		</section>
	);
}

/** The same advisory repeated per step reads as one line: "No owner chosen … (12 steps)". */
function groupWarnings(ws: string[]): string[] {
	const by = new Map<string, number>();
	for (const w of ws) {
		const i = w.indexOf(': ');
		const msg = i > 0 ? w.slice(i + 2) : w;
		by.set(msg, (by.get(msg) ?? 0) + 1);
	}
	return [...by].map(([msg, n]) => (n > 1 ? `${msg} (${n} steps)` : msg));
}
