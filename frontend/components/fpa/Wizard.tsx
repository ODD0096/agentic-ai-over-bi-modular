'use client';

/* New Workspace Wizard (spec v2.0 I1-I4): five quiet steps in one dialog over Projects — type, scope and period,
   steps and people, deadlines, review — and nothing is created before "Create workspace". The server plans every
   step (POST /fpa/workspaces/plan, no writes): data readiness, the stages and gates of the template, the people who
   may own each step (real members holding the role, with a scope covering the workspace), a suggested owner with why
   and its evidence, segregation-of-duties conflicts and deadlines on working days. Create writes the project, the
   process and the workspace in one transaction; a retry with the same key returns the first result. */

import { useMemo, useState } from 'react';
import w from '@/components/work/work.module.css';
import { FpaError, actionKey, post } from './api';
import s from './fpa.module.css';
import { month } from './format';
import type { Context } from './types';
import { Dialog, Loading, Problem, Status, useFpa } from './ui';

type Template = {
	key: string;
	title: string;
	description: string;
	output: string;
	artifact_kind: string;
	data_needs: string[];
	stage_count: number;
	gates: string[];
	stages: {
		stage: string;
		steps: {
			key: string;
			title: string;
			role_label: string | null;
			gate: { id: string } | null;
		}[];
	}[];
};
type PlanStep = {
	key: string;
	type: string;
	title: string;
	role: string | null;
	role_label: string | null;
	gate: { id: string; name: string } | null;
	candidates: { user_id: string; name: string; open_items: number }[];
	suggested_owner: string | null;
	why_suggested: string | null;
	evidence: { kind: string; ref: string }[];
	last_verified: string;
	owner: string | null;
	owner_name: string | null;
	suggested_due: string;
	due: string;
	conflict: { kind: 'hard' | 'advisory'; message: string } | null;
};
type Plan = {
	template: { key: string; title: string; stage_count: number; gates: string[]; output: string };
	cutoff: string;
	actuals_cutoff: string;
	readiness: { entity: string; ok: boolean; rows: number; detail: string | null }[];
	stages: { stage: string; steps: PlanStep[] }[];
	blockers: string[];
	warnings: string[];
	ready_to_create: boolean;
	calendar_note: string;
};
export type WizardInit = {
	template?: string;
	fiscal_year?: number;
	reference_ids?: string[];
	period?: string;
};

const STEPS = ['Type', 'Scope & period', 'Steps & people', 'Deadlines', 'Review'] as const;

export function NewWorkspaceWizard({
	ctx,
	init,
	onClose,
	onCreated,
}: {
	ctx: Context;
	init?: WizardInit;
	onClose: () => void;
	onCreated: (r: { project_id: string; process_id: string; workspace: { id: string } }) => void;
}) {
	const tpl = useFpa<Template[]>('/fpa/workspaces/templates');
	// a deep link that names its workspace type ("Create peer review" → W07) opens on step 2: the type is chosen
	const [step, setStep] = useState(init?.template ? 1 : 0);
	const [key, setKey] = useState<string>(init?.template ?? '');
	const [typedName, setName] = useState('');
	const [goal, setGoal] = useState('');
	const [priority, setPriority] = useState('normal');
	const fyDefault = ctx.cutoff ? Number(ctx.cutoff.slice(0, 4)) + 1 : new Date().getFullYear();
	const [fy, setFy] = useState<number>(init?.fiscal_year ?? fyDefault);
	const [ents, setEnts] = useState<string[]>(
		ctx.scope.all ? ctx.entities.map((e) => e.id) : ctx.scope.entities,
	);
	const [cutoff, setCutoff] = useState<string>(init?.period ?? ctx.cutoff ?? '');
	const [refs, setRefs] = useState<string>((init?.reference_ids ?? []).join(','));
	const [owners, setOwners] = useState<Record<string, string>>({});
	const [due, setDue] = useState<Record<string, string>>({});
	const [target, setTarget] = useState('');
	const [plan, setPlan] = useState<Plan | null>(null);
	const [err, setErr] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	// one key per wizard: a double click or a retry creates one workspace (WS-06)
	const [ikey] = useState(() => actionKey('ws'));
	const chosen = tpl.data?.find((t) => t.key === key) ?? null;
	// the name the type suggests until the person types one (a deep link skips the step where it is typed)
	const name =
		typedName || (chosen ? (chosen.key === 'W01' ? `FY${fy} budget` : chosen.title) : '');
	const closedMonths = useMemo(() => {
		if (!ctx.cutoff) return [] as string[];
		const out: string[] = [];
		let y = Number(ctx.cutoff.slice(0, 4));
		let m = Number(ctx.cutoff.slice(5, 7));
		for (let i = 0; i < 12; i++) {
			out.push(`${y}-${String(m).padStart(2, '0')}`);
			m -= 1;
			if (m === 0) {
				m = 12;
				y -= 1;
			}
		}
		return out;
	}, [ctx.cutoff]);
	const body = () => ({
		template_key: key,
		name,
		goal,
		priority,
		fiscal_year: fy,
		entity_scope: ents,
		actuals_cutoff: cutoff,
		reference_ids: refs
			.split(',')
			.map((x) => x.trim())
			.filter(Boolean),
		owners,
		due,
		target_end_at: target || null,
	});
	const replan = async () => {
		setBusy(true);
		setErr(null);
		try {
			const p = await post<Plan>('/fpa/workspaces/plan', body());
			setPlan(p);
			return p;
		} catch (e) {
			setErr(e instanceof FpaError ? e.message : String(e));
			return null;
		} finally {
			setBusy(false);
		}
	};
	const next = async () => {
		if (step >= 1) {
			const p = await replan();
			if (!p) return;
		}
		setStep((x) => Math.min(x + 1, STEPS.length - 1));
	};
	const create = async () => {
		setBusy(true);
		setErr(null);
		try {
			const r = await post<{
				project_id: string;
				process_id: string;
				workspace: { id: string };
			}>('/fpa/workspaces', {
				...body(),
				idempotency_key: ikey,
			});
			onCreated(r);
		} catch (e) {
			const fe = e instanceof FpaError ? e : null;
			const bl = (fe?.detail?.blockers as string[] | undefined) ?? [];
			setErr(`${fe?.message ?? String(e)}${bl.length ? ` ${bl.join(' · ')}` : ''}`);
		} finally {
			setBusy(false);
		}
	};
	const canNext =
		step === 0
			? !!chosen && name.trim().length >= 3
			: step === 1
				? ents.length > 0 && !!cutoff
				: true;
	return (
		<Dialog
			title="Create workspace"
			label="New workspace wizard"
			sub={
				<div
					className={s.steps}
					aria-label={`Step ${step + 1} of ${STEPS.length}: ${STEPS[step]}`}
				>
					{STEPS.map((x, i) => (
						<span
							key={x}
							className={`${s.stepSeg} ${i < step ? s.stepSegDone : i === step ? s.stepSegOn : ''}`}
							title={x}
						/>
					))}
				</div>
			}
			onClose={onClose}
		>
			<p className={w.small}>
				Step {step + 1} of {STEPS.length} · {STEPS[step]}. Nothing is created before the
				last step.
			</p>
			{tpl.error ? <Problem error={tpl.error} /> : null}
			{step === 0 ? (
				<>
					{!tpl.data && !tpl.error ? <Loading /> : null}
					<div className={s.cards} role="radiogroup" aria-label="Workspace type">
						{tpl.data?.map((t) => (
							<button
								key={t.key}
								type="button"
								role="radio"
								aria-checked={key === t.key}
								className={`${s.pick} ${key === t.key ? s.pickOn : ''}`}
								onClick={() => {
									setKey(t.key);
								}}
							>
								<b>
									{t.key} · {t.title}
								</b>
								<span className={w.small}>{t.description}</span>
								<span className={w.small}>
									{t.stage_count} steps · gates {t.gates.join(', ')}
								</span>
								<span className={w.small}>Output: {t.output}</span>
							</button>
						))}
					</div>
					<div className={s.formGrid}>
						<label className={s.field}>
							<span>Name</span>
							<input
								className={w.input}
								value={name}
								onChange={(e) => setName(e.target.value)}
							/>
						</label>
						<label className={s.field}>
							<span>Priority</span>
							<select
								className={w.select}
								value={priority}
								onChange={(e) => setPriority(e.target.value)}
							>
								<option value="high">High</option>
								<option value="normal">Normal</option>
								<option value="low">Low</option>
							</select>
						</label>
					</div>
					<label className={s.field}>
						<span>Business question or goal</span>
						<textarea
							className={w.textarea}
							rows={2}
							value={goal}
							onChange={(e) => setGoal(e.target.value)}
						/>
					</label>
				</>
			) : null}
			{step === 1 ? (
				<>
					<div className={s.formGrid}>
						<label className={s.field}>
							<span>Fiscal year</span>
							<select
								className={w.select}
								value={fy}
								onChange={(e) => setFy(Number(e.target.value))}
							>
								{[fyDefault - 1, fyDefault, fyDefault + 1].map((y) => (
									<option key={y} value={y}>
										FY{y}
									</option>
								))}
							</select>
						</label>
						<label className={s.field}>
							<span>Actuals cutoff (a closed month)</span>
							<select
								className={w.select}
								value={cutoff}
								onChange={(e) => setCutoff(e.target.value)}
							>
								{closedMonths.map((m) => (
									<option key={m} value={m}>
										{month(m)}
									</option>
								))}
							</select>
						</label>
					</div>
					<fieldset className={s.field}>
						<legend>Legal entities in scope</legend>
						<div className={s.pillRow}>
							{ctx.entities.map((e) => (
								<label key={e.id} className={s.chip}>
									<input
										type="checkbox"
										checked={ents.includes(e.id)}
										onChange={(ev) =>
											setEnts(
												ev.target.checked
													? [...ents, e.id]
													: ents.filter((x) => x !== e.id),
											)
										}
									/>{' '}
									{e.name}
								</label>
							))}
						</div>
					</fieldset>
					{key === 'W03' || key === 'W07' ? (
						<label className={s.field}>
							<span>
								{key === 'W03'
									? 'Transfer request id (from Budget Control)'
									: 'Peer basket id (optional)'}
							</span>
							<input
								className={w.input}
								value={refs}
								onChange={(e) => setRefs(e.target.value)}
							/>
						</label>
					) : null}
					<p className={w.small}>
						Currency and scale come from the organisation&apos;s settings (
						{ctx.currency}
						{ctx.scale ? ` ${ctx.scale}` : ''}); they are not chosen here.
					</p>
				</>
			) : null}
			{step >= 1 && plan ? (
				<details open={step === 1}>
					<summary className={w.small}>
						Data readiness ({plan.readiness.filter((r) => r.ok).length} of{' '}
						{plan.readiness.length} ready)
					</summary>
					<ul className={s.evidence}>
						{plan.readiness.map((r) => (
							<li key={r.entity}>
								<Status value={r.ok ? 'Ready' : 'Needs setup'} /> {r.entity} ·{' '}
								{r.rows} rows{r.detail ? ` — ${r.detail}` : ''}
							</li>
						))}
					</ul>
				</details>
			) : null}
			{step === 2 && plan ? (
				<div className={s.stagePlan}>
					<p className={w.small}>
						Suggested owners are real people holding the step&apos;s role with a data
						scope covering this workspace. Nobody is assigned until you create the
						workspace; change any of them.
					</p>
					{plan.stages.map((g, gi) => (
						<div key={g.stage} className={s.stageBox}>
							<b>
								{gi + 1}. {g.stage}
							</b>
							{g.steps.map((st) => (
								<div key={st.key} className={s.stepLine}>
									<span>
										{st.gate ? (
											<span className={s.statusInfo}>{st.gate.id}</span>
										) : null}{' '}
										{st.title}
										<br />
										<span className={s.why}>{st.role_label}</span>
									</span>
									<label className={s.field}>
										<span className={s.why}>Responsible person</span>
										<select
											className={w.select}
											value={owners[st.key] ?? st.owner ?? ''}
											onChange={(e) =>
												setOwners({ ...owners, [st.key]: e.target.value })
											}
											aria-label={`Owner of ${st.title}`}
										>
											<option value="">
												Unassigned — select responsible person
											</option>
											{st.candidates.map((c) => (
												<option key={c.user_id} value={c.user_id}>
													{c.name} ({c.open_items} open)
												</option>
											))}
										</select>
									</label>
									<span className={s.why}>
										{st.suggested_owner ? (
											<>
												<span className={s.statusWarn}>Suggested</span>{' '}
												{st.why_suggested}
												<br />
												evidence:{' '}
												{st.evidence
													.map((e) => e.kind.replace('_', ' '))
													.join(', ')}{' '}
												· checked {st.last_verified.slice(11, 16)}
											</>
										) : (
											'No suggestion'
										)}
										{st.conflict ? (
											<>
												<br />
												<span
													className={
														st.conflict.kind === 'hard'
															? s.statusFail
															: s.statusWarn
													}
												>
													{st.conflict.kind === 'hard'
														? 'Conflict'
														: 'Advisory'}
												</span>{' '}
												{st.conflict.message}
											</>
										) : null}
									</span>
								</div>
							))}
						</div>
					))}
					<button type="button" className={w.ghost} onClick={replan} disabled={busy}>
						Check the plan again
					</button>
					<p className={w.small}>
						The final agent review after every gate is part of the template and cannot
						be switched off here.
					</p>
				</div>
			) : null}
			{step === 3 && plan ? (
				<div className={s.stagePlan}>
					<label className={s.field}>
						<span>Target end date (optional)</span>
						<input
							className={w.input}
							type="date"
							value={target}
							onChange={(e) => setTarget(e.target.value)}
						/>
					</label>
					{plan.stages.flatMap((g) =>
						g.steps.map((st) => (
							<div key={st.key} className={s.stepLine}>
								<span>
									{g.stage} · {st.title}
								</span>
								<label className={s.field}>
									<span className={s.why}>
										Due (suggested {st.suggested_due})
									</span>
									<input
										className={w.input}
										type="date"
										value={(due[st.key] ?? st.due).slice(0, 10)}
										onChange={(e) =>
											setDue({ ...due, [st.key]: e.target.value })
										}
									/>
								</label>
								<span className={s.why}>{st.conflict?.message ?? ''}</span>
							</div>
						)),
					)}
					<p className={w.small}>{plan.calendar_note}</p>
					<button type="button" className={w.ghost} onClick={replan} disabled={busy}>
						Check the deadlines again
					</button>
				</div>
			) : null}
			{step === 4 && plan ? (
				<div className={s.stagePlan}>
					<ul className={s.evidence}>
						<li>
							{plan.template.key} · {plan.template.title} ·{' '}
							{plan.template.stage_count} steps · gates{' '}
							{plan.template.gates.join(', ')}
						</li>
						<li>
							{name} · FY{fy} · actuals to {month(plan.actuals_cutoff)} ·{' '}
							{ents.length} entit{ents.length === 1 ? 'y' : 'ies'} · {ctx.currency}
						</li>
						<li>Output: {plan.template.output}</li>
						{plan.stages.flatMap((g) =>
							g.steps.map((st) => (
								<li key={st.key}>
									{g.stage} · {st.title}: {st.owner_name ?? 'unassigned'} · due{' '}
									{st.due.slice(0, 10)}
								</li>
							)),
						)}
					</ul>
					{plan.blockers.length ? (
						<div className={w.error} role="alert">
							Not ready to create:
							<ul>
								{plan.blockers.map((b) => (
									<li key={b}>{b}</li>
								))}
							</ul>
						</div>
					) : (
						<p className={w.note}>Ready to create.</p>
					)}
					{plan.warnings.map((x) => (
						<p key={x} className={w.warn}>
							{x}
						</p>
					))}
				</div>
			) : null}
			{err ? <p className={w.error}>{err}</p> : null}
			<div className={w.row}>
				{step > 0 ? (
					<button
						type="button"
						className={w.ghost}
						onClick={() => setStep(step - 1)}
						disabled={busy}
					>
						Back
					</button>
				) : null}
				{step < STEPS.length - 1 ? (
					<button
						type="button"
						className={w.primary}
						onClick={next}
						disabled={!canNext || busy}
					>
						{busy ? 'Checking…' : 'Continue'}
					</button>
				) : (
					<button
						type="button"
						className={w.primary}
						onClick={create}
						disabled={busy || !plan?.ready_to_create}
					>
						{busy ? 'Creating…' : 'Create workspace'}
					</button>
				)}
				<button type="button" className={w.ghost} onClick={onClose}>
					Cancel
				</button>
			</div>
		</Dialog>
	);
}

/** The workspace types as a read-only catalogue (Projects → Workflows): steps, gates and output of each template;
    changing a template is an administrator's job in Admin → Processes. */
export function WorkflowsCatalogue({
	onClose,
	onStart,
}: {
	onClose: () => void;
	onStart?: (key: string) => void;
}) {
	const tpl = useFpa<Template[]>('/fpa/workspaces/templates');
	return (
		<Dialog
			title="Workflows"
			sub="The workspace types of Budgeting & FP&A; a final agent review follows every gate."
			onClose={onClose}
		>
			{tpl.error ? <Problem error={tpl.error} /> : null}
			{!tpl.data && !tpl.error ? <Loading /> : null}
			{tpl.data?.map((t) => (
				<section key={t.key} className={s.stageBox} aria-label={t.title}>
					<div className={s.cardHead}>
						<b>
							{t.key} · {t.title} · {t.stage_count} steps
						</b>
						{onStart ? (
							<button
								type="button"
								className={w.ghost}
								onClick={() => onStart(t.key)}
							>
								Create workspace
							</button>
						) : null}
					</div>
					<p className={w.small}>{t.description}</p>
					<ol className={s.evidence}>
						{t.stages.map((g) => (
							<li key={g.stage}>
								<b>{g.stage}</b> —{' '}
								{g.steps
									.map(
										(x) =>
											`${x.gate ? `${x.gate.id} ` : ''}${x.title}${x.role_label ? ` (${x.role_label})` : ''}`,
									)
									.join(' → ')}
							</li>
						))}
					</ol>
					<p className={w.small}>Output: {t.output}</p>
				</section>
			))}
		</Dialog>
	);
}
