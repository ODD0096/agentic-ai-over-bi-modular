'use client';

/* New workflow wizard, for every organisation: four quiet steps in one sheet — type, details, steps and people,
   review — driven by the organisation's published process templates (GET /processes/startable). Nothing is created
   before Create: then the project (when a new one was chosen), then the process in it (POST /processes, where the
   server checks the setup again). Nobody is assigned here: the runtime assigns each step when it starts. */

import { fpaLedgerOn } from '@/lib/tenant/types';
import Form from '@rjsf/core';
import type { RJSFSchema, UiSchema } from '@rjsf/utils';
import { useRouter } from 'next/navigation';
import {
	useEffect,
	useId,
	useRef,
	useState,
	useSyncExternalStore,
	type KeyboardEvent as ReactKeyboardEvent,
} from 'react';
import { createPortal } from 'react-dom';
import { useTenant } from '@/lib/tenant/context';
import { workApi, type PlanStep, type StartablePlan } from './api';
import { subsetValidator } from './formValidator';
import { ErrorBox, humanize, moduleName, useLoad } from './ui';
import s from './wizard.module.css';
import w from './work.module.css';

const EMPTY = '__empty__';
type Where = 'new' | 'existing' | 'none';
type Project = { id: string; name: string };

const FOCUSABLE =
	'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
const noop = () => () => {};

/** What Tab reaches inside the sheet: of a radio group only the checked radio (or the first, when none is). */
function tabbables(root: HTMLElement): HTMLElement[] {
	return [...root.querySelectorAll<HTMLElement>(FOCUSABLE)].filter((el) => {
		if (!(el instanceof HTMLInputElement) || el.type !== 'radio') return true;
		const group = [
			...root.querySelectorAll<HTMLInputElement>(
				`input[type="radio"][name="${CSS.escape(el.name)}"]:not([disabled])`,
			),
		];
		const on = group.find((x) => x.checked);
		return on ? on === el : group[0] === el;
	});
}

const moduleLabel = moduleName;

/** The project wizard key of a Budgeting & FP&A template: its declared template key ("pp_targets_fy" → "W01"), else
    read from a legacy code ("fpa_w01_annual_budget" → "W01"). */
function fpaKey(code: string, templateKey?: string | null): string | null {
	if (templateKey) return templateKey;
	const m = code.match(/^(?:fpa|pp)_(w\d+)/i);
	return m ? m[1]!.toUpperCase() : null;
}

function plural(n: number, one: string, many = `${one}s`): string {
	return `${n} ${n === 1 ? one : many}`;
}

/* the setup form as StepForm draws it (field order of the module's file, textarea hints), without its own button */
function uiFor(schema: RJSFSchema): UiSchema {
	const ui: UiSchema = {};
	const order = (schema as { 'x-order'?: string[] })['x-order'];
	if (Array.isArray(order) && order.length) ui['ui:order'] = [...order, '*'];
	for (const [k, v] of Object.entries((schema.properties ?? {}) as Record<string, RJSFSchema>)) {
		if (v && typeof v === 'object' && v.format === 'textarea')
			ui[k] = { 'ui:widget': 'textarea' };
	}
	return ui;
}

function clean(schema: RJSFSchema): RJSFSchema {
	const props = Object.fromEntries(
		Object.entries((schema.properties ?? {}) as Record<string, RJSFSchema>).map(([k, v]) => [
			k,
			v && typeof v === 'object' && v.format === 'textarea' ? { ...v, format: undefined } : v,
		]),
	);
	// the step's heading names the form; its own title would repeat it
	const rest = { ...(schema as RJSFSchema & { 'x-order'?: string[] }) };
	delete rest['x-order'];
	delete rest.title;
	return { ...rest, properties: props };
}

function setupLines(schema: Record<string, unknown> | null, data: Record<string, unknown>) {
	const props = ((schema as RJSFSchema | null)?.properties ?? {}) as Record<string, RJSFSchema>;
	return Object.entries(data)
		.filter(([, v]) => v !== undefined && v !== null && v !== '')
		.map(([k, v]) => ({
			key: k,
			label: props[k]?.title ?? k.replace(/_/g, ' '),
			value: typeof v === 'boolean' ? (v ? 'Yes' : 'No') : String(v),
		}));
}

/** Who would get a step now, in words; `warn` when nobody can take it yet. */
function whoDoes(st: PlanStep): { text: string; warn?: string } {
	const role = st.role_label ?? 'A person';
	const a = st.assignment;
	switch (a.kind) {
		case 'person':
			return { text: `${role} · ${a.names[0]}` };
		case 'queue':
			return { text: `${role} · shared by ${a.names.join(', ')}` };
		case 'nobody':
			return { text: role, warn: 'Nobody holds this role yet' };
		case 'excluded':
			return {
				text: role,
				warn: 'Only you hold this role, and the person who starts it may not take this step',
			};
		case 'starter':
			return { text: 'You, as the person who starts it' };
		case 'setup':
			return { text: `The person named in “${a.setup_field ?? 'the setup'}”` };
		case 'agent':
			return { text: 'The agent' };
		default:
			return { text: 'A system check' };
	}
}

/** Who may start a template now, by name (for a card the person may not start). */
function starters(t: StartablePlan): string {
	const names = [...new Set(t.startable_by.flatMap((r) => t.role_holders[r] ?? []))];
	return names.length ? ` Held now by ${names.join(', ')}.` : '';
}

function gaps(t: StartablePlan): number {
	return t.stages
		.flatMap((g) => g.steps)
		.filter(
			(x) =>
				!x.conditional &&
				(x.assignment.kind === 'nobody' || x.assignment.kind === 'excluded'),
		).length;
}

export function NewWorkflowWizard({
	projectId,
	allowEmpty = true,
	onClose,
	onCreated,
	onFpaWorkspace,
}: {
	/** a project to start the workflow in (preselected) */
	projectId?: string;
	/** offer "Empty project" (a project with no workflow yet) */
	allowEmpty?: boolean;
	onClose: () => void;
	/** where to go after Create; the default navigates there */
	onCreated?: (href: string) => void;
	/** a Budgeting & FP&A workspace was chosen: hand over to its own wizard (default: Projects opens it, ?new=W0x) */
	onFpaWorkspace?: (templateKey: string) => void;
}) {
	const router = useRouter();
	const uid = useId();
	const tpl = useLoad(() => workApi.startable(), []);
	const projects = useLoad(() => workApi.projects(), []);
	const [step, setStep] = useState(0);
	const [choice, setChoice] = useState('');
	const [title, setTitle] = useState('');
	const [goal, setGoal] = useState('');
	const [where, setWhere] = useState<Where>(projectId ? 'existing' : 'new');
	const [projName, setProjName] = useState<string | null>(null);
	const [existing, setExisting] = useState(projectId ?? '');
	const [setup, setSetup] = useState<Record<string, unknown>>({});
	// the chosen template's setup form, prepared once when it is picked
	const [form, setForm] = useState<{ schema: RJSFSchema; ui: UiSchema } | null>(null);
	const [touched, setTouched] = useState(false);
	const [busy, setBusy] = useState(false);
	const [done, setDone] = useState(false);
	const [err, setErr] = useState<unknown>(null);
	// a project made by an earlier Create whose workflow did not start: a retry reuses it, never makes a second
	const [made, setMade] = useState<Project | null>(null);
	const madeRef = useRef<Project | null>(null);
	const lock = useRef(false);
	const formRef = useRef<Form>(null);
	const sheet = useRef<HTMLDivElement>(null);
	const heading = useRef<HTMLHeadingElement>(null);
	const back = useRef<Element | null>(null);
	const mounted = useSyncExternalStore(
		noop,
		() => true,
		() => false,
	);

	const all = tpl.data?.startable ?? [];
	// one wizard to start from (audit PR2, N1): the Budgeting & FP&A workspaces are offered here too, and choosing one
	// hands over to the FP&A wizard that makes them (the API refuses to start them as a plain process)
	const list = [...all.filter((t) => t.can_start), ...all.filter((t) => !t.can_start)];
	const chosen = list.find((t) => t.id === choice) ?? null;
	const viaFpa =
		chosen?.start_via === 'fpa_workspace' ? fpaKey(chosen.code, chosen.template_key) : null;
	const isEmpty = choice === EMPTY;
	const steps = isEmpty
		? (['Type', 'Details', 'Review'] as const)
		: (['Type', 'Details', 'Steps & people', 'Review'] as const);
	const current = steps[Math.min(step, steps.length - 1)];
	const projectName = projName ?? title;
	const projectList = projects.data?.projects ?? [];
	const titleOk = title.trim().length >= 3 && title.trim().length <= (isEmpty ? 120 : 160);
	const projectOk =
		isEmpty ||
		(where === 'new'
			? projectName.trim().length >= 3 && projectName.trim().length <= 120
			: where === 'existing'
				? !!existing
				: true);
	const canNext = current === 'Type' ? isEmpty || !!chosen?.can_start : true;

	// focus: into the sheet on open, back to where it came from on close
	useEffect(() => {
		back.current = document.activeElement;
		const html = document.documentElement;
		const prev = html.style.overflow;
		html.style.overflow = 'hidden';
		return () => {
			html.style.overflow = prev;
			(back.current as HTMLElement | null)?.focus?.();
		};
	}, []);
	// each step's title takes the focus, so it is read out and Tab starts at the top of the step
	useEffect(() => {
		if (mounted) heading.current?.focus();
	}, [mounted, step]);
	useEffect(() => {
		if (!mounted) return;
		const onKey = (e: KeyboardEvent) => {
			if (e.key === 'Escape') {
				e.stopPropagation();
				if (!busy && !done) onClose();
			}
			if (e.key === 'Tab' && sheet.current) {
				const els = tabbables(sheet.current);
				if (!els.length) return;
				const a = els[0];
				const z = els[els.length - 1];
				if (e.shiftKey && document.activeElement === a) {
					e.preventDefault();
					z.focus();
				} else if (!e.shiftKey && document.activeElement === z) {
					e.preventDefault();
					a.focus();
				}
			}
		};
		document.addEventListener('keydown', onKey, true);
		return () => document.removeEventListener('keydown', onKey, true);
	}, [mounted, busy, done, onClose]);

	const pick = (id: string) => {
		if (id === choice) return;
		const sf = list.find((t) => t.id === id)?.setup_form as RJSFSchema | null | undefined;
		setChoice(id);
		setSetup({});
		setForm(sf ? { schema: clean(sf), ui: uiFor(sf) } : null);
		setErr(null);
	};
	const next = () => {
		setErr(null);
		if (current === 'Type' && viaFpa) {
			if (onFpaWorkspace) onFpaWorkspace(viaFpa);
			else router.push(`/projects?new=${encodeURIComponent(viaFpa)}`);
			return;
		}
		if (current === 'Details') {
			setTouched(true);
			if (!titleOk || !projectOk) return;
			if (form && formRef.current && !formRef.current.validateForm()) return;
		}
		if (!canNext) return;
		setStep((x) => Math.min(x + 1, steps.length - 1));
	};
	const onEnter = (e: ReactKeyboardEvent<HTMLInputElement>) => {
		if (e.key === 'Enter') {
			e.preventDefault();
			next();
		}
	};
	const finish = (href: string) => {
		setDone(true);
		if (onCreated) onCreated(href);
		else router.push(href);
	};
	const create = async () => {
		if (lock.current) return; // a double click creates once
		lock.current = true;
		setBusy(true);
		setErr(null);
		try {
			let pid: string | null = !isEmpty && where === 'existing' ? existing : null;
			if (isEmpty || where === 'new') {
				let p = madeRef.current;
				if (!p) {
					const r = await workApi.createProject({
						name: projectName.trim(),
						description: goal.trim(),
						module_refs: chosen ? [chosen.module_id] : [],
					});
					p = { id: r.id, name: r.name };
					madeRef.current = p;
					setMade(p);
				}
				pid = p.id;
			}
			if (isEmpty || !chosen) {
				finish(`/projects/${pid}`);
				return;
			}
			const proc = await workApi.startProcess({
				template_id: chosen.id,
				title: title.trim(),
				setup,
				project_id: pid,
			});
			finish(pid ? `/projects/${pid}` : `/processes/${proc.id}`);
		} catch (e) {
			setErr(e);
			lock.current = false;
			setBusy(false);
		}
	};

	if (!mounted) return null;
	const livesIn =
		isEmpty || where === 'new'
			? `A new project: ${made?.name ?? projectName.trim()}`
			: where === 'existing'
				? `Project: ${projectList.find((p) => p.id === existing)?.name ?? existing}`
				: 'No project';
	const lines = chosen ? setupLines(chosen.setup_form, setup) : [];
	const missing = chosen ? gaps(chosen) : 0;

	return createPortal(
		<div
			className={s.scrim}
			role="presentation"
			onMouseDown={(e) => {
				if (e.target === e.currentTarget && !busy && !done) onClose();
			}}
		>
			<div
				ref={sheet}
				className={s.sheet}
				role="dialog"
				aria-modal="true"
				aria-label="New workflow"
			>
				<div className={s.head}>
					<div className={s.headRow}>
						<span className={s.kicker}>
							Step {step + 1} of {steps.length} · {current}
						</span>
						<button
							type="button"
							className={`${s.textBtn} ${s.quiet}`}
							onClick={onClose}
							disabled={busy || done}
						>
							Cancel
						</button>
					</div>
					<ol className={s.progress} aria-hidden="true">
						{steps.map((x, i) => (
							<li
								key={x}
								className={`${s.seg} ${i < step ? s.segDone : i === step ? s.segOn : ''}`}
							/>
						))}
					</ol>
				</div>

				<div className={s.body}>
					{current === 'Type' ? (
						<>
							<div>
								<h2 ref={heading} tabIndex={-1} className={s.title}>
									What do you want to start?
								</h2>
								<p className={s.helper}>
									Pick one of your organisation&apos;s published workflows.
									Nothing is created until the last step.
								</p>
							</div>
							<ErrorBox error={tpl.error} />
							{tpl.loading && !tpl.data ? (
								<p className={s.footnote}>Loading the workflows…</p>
							) : null}
							<fieldset className={s.choices}>
								<legend className={s.srOnly}>Workflow</legend>
								{list.length ? (
									<div className={s.cards}>
										{list.map((t) => (
											<label
												key={t.id}
												className={`${s.card} ${choice === t.id ? s.cardOn : ''} ${t.can_start ? '' : s.cardOff}`}
											>
												<input
													type="radio"
													name={`${uid}-type`}
													className={s.radio}
													value={t.id}
													checked={choice === t.id}
													disabled={!t.can_start}
													onChange={() => pick(t.id)}
												/>
												<span className={s.check} aria-hidden="true" />
												<span className={s.module}>
													{moduleLabel(t.module_id)}
												</span>
												<span className={s.cardTitle} data-no-translate>
													{/^[a-z0-9_]+$/.test(t.name)
														? humanize(t.name)
														: t.name}
												</span>
												{t.description ? (
													<span className={s.cardText}>
														{t.description}
													</span>
												) : null}
												<span className={s.cardMeta}>
													{plural(t.stage_count, 'stage')}
													{t.gates.length
														? ` · ${t.gates.length === 1 ? 'gate' : 'gates'} ${t.gates.map((g) => g.id).join(', ')}`
														: ''}{' '}
													· version {t.version}
													{t.start_via === 'fpa_workspace'
														? ' · set up in the planning workspace wizard'
														: ''}
												</span>
												{!t.can_start && t.why_not ? (
													<span className={s.cardWhy}>
														{t.why_not}
														{starters(t)}
													</span>
												) : null}
											</label>
										))}
									</div>
								) : tpl.data ? (
									<p className={s.footnote}>
										No workflow is published for your organisation yet. An
										administrator publishes them in Admin → Processes
										{allowEmpty
											? '; meanwhile you can make an empty project.'
											: '.'}
									</p>
								) : null}
								{allowEmpty ? (
									<label
										className={`${s.card} ${s.cardQuiet} ${isEmpty ? s.cardOn : ''}`}
									>
										<input
											type="radio"
											name={`${uid}-type`}
											className={s.radio}
											value={EMPTY}
											checked={isEmpty}
											onChange={() => pick(EMPTY)}
										/>
										<span className={s.check} aria-hidden="true" />
										<span className={s.cardTitle}>Empty project</span>
										<span className={s.cardText}>
											A project with no workflow yet; start one in it later.
										</span>
									</label>
								) : null}
							</fieldset>
						</>
					) : null}

					{current === 'Details' ? (
						<>
							<div>
								<h2 ref={heading} tabIndex={-1} className={s.title}>
									{isEmpty
										? 'Name your project'
										: 'Name it and choose where it lives'}
								</h2>
								<p className={s.helper}>
									{isEmpty
										? 'A short name people will recognise.'
										: `A short title for this run of ${chosen?.name ?? 'the workflow'}.`}
								</p>
							</div>
							<label className={s.field}>
								<span className={s.fieldLabel}>
									{isEmpty ? 'Project name' : 'Title'}
								</span>
								<input
									className={`${w.input} ${s.big}`}
									value={title}
									maxLength={isEmpty ? 120 : 160}
									onChange={(e) => setTitle(e.target.value)}
									onKeyDown={onEnter}
									aria-invalid={touched && !titleOk}
									placeholder={
										isEmpty
											? 'e.g. Q1 planning'
											: `e.g. ${chosen?.name ?? ''} — November`
									}
								/>
								{touched && !titleOk ? (
									<span className={s.fieldError}>At least 3 characters.</span>
								) : null}
							</label>
							{!isEmpty ? (
								<fieldset className={s.choices}>
									<legend className={s.fieldLabel}>Where it lives</legend>
									<div className={s.segmented}>
										{(
											[
												['new', 'New project'],
												['existing', 'Existing project'],
												['none', 'No project'],
											] as const
										).map(([k, label]) => (
											<label
												key={k}
												className={`${s.segOpt} ${where === k ? s.segOptOn : ''}`}
											>
												<input
													type="radio"
													name={`${uid}-where`}
													className={s.radio}
													checked={where === k}
													onChange={() => setWhere(k)}
												/>
												{label}
											</label>
										))}
									</div>
								</fieldset>
							) : null}
							{!isEmpty && where === 'new' ? (
								<label className={s.field}>
									<span className={s.fieldLabel}>Project name</span>
									<input
										className={w.input}
										value={projectName}
										maxLength={120}
										onChange={(e) => setProjName(e.target.value)}
										onKeyDown={onEnter}
										aria-invalid={touched && !projectOk}
									/>
									{touched && !projectOk ? (
										<span className={s.fieldError}>At least 3 characters.</span>
									) : (
										<span className={s.fieldHint}>
											The title, unless you change it.
										</span>
									)}
								</label>
							) : null}
							{!isEmpty && where === 'existing' ? (
								<label className={s.field}>
									<span className={s.fieldLabel}>Project</span>
									<select
										className={w.select}
										value={existing}
										onChange={(e) => setExisting(e.target.value)}
										aria-invalid={touched && !projectOk}
									>
										<option value="">Choose a project</option>
										{existing && !projectList.some((p) => p.id === existing) ? (
											<option value={existing}>This project</option>
										) : null}
										{projectList.map((p) => (
											<option key={p.id} value={p.id}>
												{p.name}
											</option>
										))}
									</select>
									{touched && !projectOk ? (
										<span className={s.fieldError}>Choose a project.</span>
									) : null}
								</label>
							) : null}
							{!isEmpty && where === 'none' ? (
								<p className={s.footnote}>
									It runs on its own and is listed under Projects, as a process
									outside a project.
								</p>
							) : null}
							{isEmpty || where === 'new' ? (
								<label className={s.field}>
									<span className={s.fieldLabel}>Goal (optional)</span>
									<textarea
										className={w.textarea}
										rows={2}
										value={goal}
										maxLength={2000}
										onChange={(e) => setGoal(e.target.value)}
									/>
									<span className={s.fieldHint}>
										Kept as the project&apos;s description.
									</span>
								</label>
							) : null}
							{chosen && form ? (
								<section className={s.setup} aria-label="Setup">
									<div>
										<h3 className={s.subTitle}>Setup</h3>
										<p className={s.fieldHint}>
											What this workflow needs to start. It is checked again
											when it starts.
										</p>
									</div>
									<Form
										ref={formRef}
										schema={form.schema}
										uiSchema={form.ui}
										validator={subsetValidator}
										formData={setup}
										idPrefix={`${uid}-setup`}
										onChange={(e) =>
											setSetup((e.formData ?? {}) as Record<string, unknown>)
										}
										onSubmit={() => next()}
										onError={() => undefined}
										focusOnFirstError
										showErrorList={false}
										noHtml5Validate
										liveValidate={false}
									>
										<></>
									</Form>
								</section>
							) : null}
						</>
					) : null}

					{current === 'Steps & people' && chosen ? (
						<>
							<div>
								<h2 ref={heading} tabIndex={-1} className={s.title}>
									Steps and people
								</h2>
								<p className={s.helper}>
									{chosen.name}, version {chosen.version}, as published. Each step
									is assigned by the organisation&apos;s assignment policy when it
									starts; nobody is assigned now.
								</p>
							</div>
							{missing > 0 ? (
								<p className={s.notice}>
									{plural(missing, 'step')} {missing === 1 ? 'has' : 'have'}{' '}
									nobody who can take {missing === 1 ? 'it' : 'them'} yet. The
									workflow can start; such a step waits, blocked, until an
									administrator gives someone the role.
								</p>
							) : null}
							{chosen.stages.length ? (
								<ol className={s.stages}>
									{chosen.stages.map((g, gi) => (
										<li
											key={`${g.stage}-${gi}`}
											className={`${s.stage} ${g.conditional ? s.stageMaybe : ''}`}
										>
											<span className={s.num} aria-hidden="true">
												{gi + 1}
											</span>
											<div className={s.stageBody}>
												<span className={s.stageTitle}>
													{g.stage}
													{g.conditional ? (
														<span className={s.tag}>
															Only when needed
														</span>
													) : null}
												</span>
												<ul className={s.steps}>
													{g.steps.map((st) => {
														const who = whoDoes(st);
														return (
															<li key={st.key} className={s.step}>
																{g.steps.length > 1 ||
																st.title !== g.stage ? (
																	<span className={s.stepTitle}>
																		{st.title}
																	</span>
																) : null}
																<span className={s.stepWho}>
																	{who.text}
																</span>
																<span className={s.tags}>
																	{who.warn ? (
																		<span
																			className={`${s.tag} ${s.tagWarn}`}
																		>
																			{who.warn}
																		</span>
																	) : null}
																	{st.gate ? (
																		<span
																			className={`${s.tag} ${s.tagGate}`}
																		>
																			Gate {st.gate.id} ·{' '}
																			{st.gate.name}
																		</span>
																	) : null}
																	{st.agent_prepares ? (
																		<span
																			className={`${s.tag} ${s.tagAgent}`}
																		>
																			The agent prepares it
																		</span>
																	) : null}
																	{st.conditional &&
																	!g.conditional ? (
																		<span className={s.tag}>
																			Only when needed
																		</span>
																	) : null}
																	{st.excludes.map((x) => (
																		<span
																			key={x}
																			className={s.tag}
																		>
																			{x}
																		</span>
																	))}
																</span>
															</li>
														);
													})}
												</ul>
											</div>
										</li>
									))}
								</ol>
							) : (
								<p className={s.footnote}>This workflow has no steps to show.</p>
							)}
							<p className={s.footnote}>
								When a step starts: if one person holds its role, they get it; if
								several do, it waits in their shared queue until one takes it; if
								nobody does, it is blocked and an administrator is told. A step
								marked “only when needed” runs on another branch, for example after
								a failed check or a decision that sends work back.
							</p>
						</>
					) : null}

					{current === 'Review' ? (
						<>
							<div>
								<h2 ref={heading} tabIndex={-1} className={s.title}>
									Ready to create
								</h2>
								<p className={s.helper}>
									{isEmpty
										? 'Create makes the project.'
										: where === 'new'
											? 'Create makes the project, then starts the workflow in it.'
											: 'Create starts the workflow.'}
								</p>
							</div>
							<dl className={s.summary}>
								{chosen && !isEmpty ? (
									<>
										<dt>Workflow</dt>
										<dd data-no-translate>
											{chosen.name} · version {chosen.version}
										</dd>
										<dt>Title</dt>
										<dd data-no-translate>{title.trim()}</dd>
									</>
								) : null}
								<dt>{isEmpty ? 'Project' : 'Lives in'}</dt>
								<dd data-no-translate>
									{isEmpty ? (made?.name ?? title.trim()) : livesIn}
								</dd>
								{(isEmpty || where === 'new') && goal.trim() ? (
									<>
										<dt>Goal</dt>
										<dd data-no-translate>{goal.trim()}</dd>
									</>
								) : null}
								{lines.length ? (
									<>
										<dt>Setup</dt>
										<dd>
											<ul className={s.plain}>
												{lines.map((l) => (
													<li key={l.key}>
														{l.label}:{' '}
														<span data-no-translate>{l.value}</span>
													</li>
												))}
											</ul>
										</dd>
									</>
								) : null}
								{chosen && !isEmpty ? (
									<>
										<dt>Stages</dt>
										<dd>
											{plural(chosen.stage_count, 'stage')}
											{chosen.gates.length
												? ` · ${chosen.gates.length === 1 ? 'gate' : 'gates'} ${chosen.gates.map((g) => g.id).join(', ')}`
												: ''}
										</dd>
										<dt>People</dt>
										<dd>
											{missing
												? `${plural(missing, 'step')} without anyone to take ${missing === 1 ? 'it' : 'them'} yet`
												: 'Every step has someone who can take it'}
										</dd>
									</>
								) : null}
							</dl>
							{made && err ? (
								<p className={s.notice}>
									The project “{made.name}” was created; the workflow has not
									started yet. Create again to start it in that project.
								</p>
							) : null}
						</>
					) : null}
					{current !== 'Type' ? <ErrorBox error={err} /> : null}
				</div>

				<div className={s.foot}>
					{step > 0 ? (
						<button
							type="button"
							className={s.textBtn}
							onClick={() => {
								setErr(null);
								setStep((x) => Math.max(0, x - 1));
							}}
							disabled={busy || done}
						>
							Back
						</button>
					) : (
						<span />
					)}
					{current === 'Review' ? (
						<button
							type="button"
							className={`${w.primary} ${s.cta}`}
							onClick={() => void create()}
							disabled={busy || done}
						>
							{done ? 'Opening…' : busy ? 'Creating…' : 'Create'}
						</button>
					) : (
						<button
							type="button"
							className={`${w.primary} ${s.cta}`}
							onClick={next}
							disabled={!canNext}
						>
							{viaFpa && current === 'Type'
								? 'Continue to the workspace'
								: 'Continue'}
						</button>
					)}
				</div>
			</div>
		</div>,
		document.body,
	);
}

/** /processes/new: the wizard on its own page (the project page's "Start a process here" preselects the project). */
export function NewWorkflowPage({ projectId }: { projectId?: string }) {
	const router = useRouter();
	const tenant = useTenant();
	// the FP&A workspaces read Budgeting & FP&A's ledger part (lib/tenant/types.ts fpaLedgerOn)
	const fpaOn = fpaLedgerOn(tenant);
	return (
		<div className={s.page}>
			<NewWorkflowWizard
				projectId={projectId}
				allowEmpty={!fpaOn && !projectId}
				onClose={() => router.push(projectId ? `/projects/${projectId}` : '/projects')}
			/>
		</div>
	);
}
