'use client';

/* A module's workflows in Admin → Modules (owner, 20 Nov 2026: "the workspaces must also be in the modules in Admin,
   here for Budgeting & FP&A; an interactive view of the screens and the whole module UI/UX"). Every published
   process template of the module is one lane: its steps in order, a person's decision drawn as a gate, the role and
   the agent of each step, and how many workspaces run it now. A step opens its screen as the person will see it —
   the form's fields, the decision's options, who prepares it — and Back / Next walk the whole workflow. Read-only:
   templates are changed in Work → Processes, never here. Every value is the template's own row. */

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { Dialog } from '@components/fpa/ui';
import w from './moduleWorkflows.module.css';
import { adminBrowserService } from '@core/services/browser/admin';

type StartableStep = {
	key: string;
	type: string;
	title: string;
	role: string | null;
	role_label: string | null;
	gate: string | null;
	agent_prepares: boolean;
	excludes: string[];
	assignment?: { kind: string; names: string[] };
};
type Startable = {
	id: string;
	name: string;
	module_id: string;
	description: string;
	startable_by_labels: string[];
	stages: { stage: string; steps: StartableStep[] }[];
	/** where the template is edited or adopted */
	href?: string;
};
type DraftStep = {
	key: string;
	type: string;
	title?: string;
	stage?: string;
	description?: string;
	assignee?: { role?: string; from_setup?: string; exclude?: string[] };
	gate?: { id: string; name: string };
	agent?: string;
	due_in_days?: number;
	form?: {
		'x-order'?: string[];
		required?: string[];
		properties?: Record<string, { title?: string; type?: string; format?: string }>;
	};
	routes?: { key: string; title: string }[];
	preparation?: { agent?: string };
};
type ModuleDef = {
	id: string;
	title: string;
	description?: string;
	family?: string;
	template_key?: string;
	startable_by?: string[];
	steps: DraftStep[];
};

const EXCLUDE_WORD: Record<string, string> = {
	started_by: 'Not the person who started it',
	submitters: 'Not a person who submitted',
	deciders: 'Not a person who decided earlier',
};

/** A module's own definition (its processes/*.yaml) in the shape the lanes draw: one stage per screen. */
function fromModule(d: ModuleDef, role: (id: string) => string): Startable {
	const steps = d.steps.filter((x) => !['START', 'END'].includes(x.type));
	return {
		id: d.id,
		name: d.title,
		module_id: '',
		description: d.description ?? '',
		startable_by_labels: (d.startable_by ?? []).map(role),
		href: '/admin/processes',
		stages: steps.map((x) => ({
			stage: x.stage ?? x.title ?? x.key,
			steps: [
				{
					key: x.key,
					type: x.type,
					title: x.title ?? x.key,
					role: x.assignee?.role ?? null,
					role_label: x.assignee?.role
						? role(x.assignee.role)
						: x.assignee?.from_setup
							? 'Named when the workspace starts'
							: null,
					gate: x.gate?.name ?? null,
					agent_prepares: !!x.preparation,
					excludes: (x.assignee?.exclude ?? []).map((e) => EXCLUDE_WORD[e] ?? e),
				},
			],
		})),
	};
}
type Template = { id: string; module_id: string; running?: number; latest_version?: number };

/** One screen of a workflow: the startable step joined with the template's own definition of it. */
type Screen = StartableStep & { no: string; stage: string; def?: DraftStep };

const STEP_KIND: Record<string, string> = {
	HUMAN_FORM: 'A person fills it in',
	HUMAN_DECISION: 'A person decides',
	HUMAN_REVIEW: 'A person reviews',
	AGENT_PREPARE: 'An agent prepares it',
	AGENT_TASK: 'An agent works on it',
	HUMAN_APPROVAL: 'A person approves, returns with a reason, or rejects',
	GATE: 'A rule the platform checks',
};

// a gate is a formal approval that closes a phase; a GATE step is the platform's own rule check, not a person
const isGate = (s: StartableStep) => s.type === 'HUMAN_APPROVAL';

function screensOf(t: Startable, n: number, defs: DraftStep[]): Screen[] {
	const out: Screen[] = [];
	for (const st of t.stages)
		for (const s of st.steps)
			out.push({
				...s,
				no: `${n}.${out.length + 1}`,
				stage: st.stage,
				def: defs.find((d) => d.key === s.key),
			});
	return out;
}

/** The screen a step shows, drawn from its definition: the form's fields, the decision's options. */
function ScreenView({ s }: { s: Screen }) {
	const form = s.def?.form;
	const order = form?.['x-order'] ?? Object.keys(form?.properties ?? {});
	const agent = s.def?.agent ?? s.def?.preparation?.agent ?? null;
	return (
		<div className={w.screen}>
			<div className={w.screenBar} aria-hidden="true">
				<i />
				<i />
				<i />
				<span>{s.stage}</span>
			</div>
			<div className={w.screenBody}>
				<p className={w.eyebrow}>
					Step {s.no} · {STEP_KIND[s.type] ?? s.type.toLowerCase().replace(/_/g, ' ')}
				</p>
				<h4 className={w.screenTitle} data-no-translate>
					{s.title}
				</h4>
				{s.def?.description ? (
					<p className={w.muted} data-no-translate>
						{s.def.description}
					</p>
				) : null}
				{s.agent_prepares || s.type.startsWith('AGENT') ? (
					<p className={w.agentLine}>
						✦ {s.type.startsWith('AGENT') ? 'Done by' : 'Prepared by'}{' '}
						{agent ? <b data-no-translate>{agent.replace(/_/g, ' ')}</b> : 'an agent'}
						{s.type.startsWith('AGENT') ? '' : ', then a person'}
					</p>
				) : null}
				{order.length ? (
					<div className={w.fields}>
						{order.map((k) => {
							const p = form?.properties?.[k];
							return (
								<label key={k} className={w.field}>
									<span>
										{p?.title ?? k}
										{form?.required?.includes(k) ? ' *' : ''}
									</span>
									{p?.format === 'textarea' ? (
										<textarea disabled rows={2} />
									) : (
										<input
											disabled
											type={p?.type === 'number' ? 'number' : 'text'}
										/>
									)}
								</label>
							);
						})}
					</div>
				) : null}
				{s.def?.routes?.length ? (
					<div className={w.routes}>
						{s.def.routes.map((r, i) => (
							<span key={r.key} className={i === 0 ? w.routeMain : w.route}>
								{r.title}
							</span>
						))}
					</div>
				) : null}
				{!order.length &&
				!s.def?.routes?.length &&
				!s.type.startsWith('AGENT') &&
				s.type !== 'GATE' ? (
					<p className={w.muted}>
						The person opens the item, reads its evidence and completes it.
					</p>
				) : null}
			</div>
		</div>
	);
}

function ScreenDialog({
	t,
	screens,
	at,
	onMove,
	onClose,
}: {
	t: Startable;
	screens: Screen[];
	at: number;
	onMove: (i: number) => void;
	onClose: () => void;
}) {
	const s = screens[at]!;
	return (
		<Dialog
			title={`${s.no} · ${s.title}`}
			sub={`${t.name} · screen ${at + 1} of ${screens.length}`}
			onClose={onClose}
			side
		>
			<div className={w.dialog}>
				<ol className={w.miniLane} aria-label="The workflow's screens">
					{screens.map((x, i) => (
						<li key={x.key}>
							<button
								type="button"
								className={`${isGate(x) ? w.miniGate : w.miniStep} ${i === at ? w.miniOn : ''}`}
								aria-current={i === at ? 'step' : undefined}
								aria-label={`${x.no} ${x.title}`}
								onClick={() => onMove(i)}
							>
								{x.no}
							</button>
						</li>
					))}
				</ol>
				<ScreenView s={s} />
				<dl className={w.facts}>
					<div>
						<dt>Who</dt>
						<dd>
							{s.role_label ??
								(s.type.startsWith('AGENT')
									? 'An agent'
									: s.type === 'GATE'
										? 'The platform'
										: 'Not set')}
							{s.assignment?.names?.length ? (
								<span className={w.muted}> · {s.assignment.names.join(', ')}</span>
							) : null}
						</dd>
					</div>
					{s.def?.due_in_days ? (
						<div>
							<dt>Due</dt>
							<dd>{s.def.due_in_days} days after it opens</dd>
						</div>
					) : null}
					{s.excludes.length ? (
						<div>
							<dt>Not allowed</dt>
							<dd>{s.excludes.join(' · ')}</dd>
						</div>
					) : null}
				</dl>
				<div className={w.nav}>
					<button
						type="button"
						className={w.navBtn}
						disabled={at === 0}
						onClick={() => onMove(at - 1)}
					>
						← Back
					</button>
					<Link
						href={t.href ?? `/admin/processes/${encodeURIComponent(t.id)}`}
						className={w.link}
					>
						Edit in Processes
					</Link>
					<button
						type="button"
						className={w.navMain}
						disabled={at === screens.length - 1}
						onClick={() => onMove(at + 1)}
					>
						Next →
					</button>
				</div>
			</div>
		</Dialog>
	);
}

/** The lanes of a list of workflows, each step opening its screen. */
function Lanes({
	flows,
	tpl,
	defs,
	label,
}: {
	flows: Startable[];
	tpl: Template[];
	defs: Record<string, DraftStep[]>;
	label: string;
}) {
	const [open, setOpen] = useState<{ id: string; at: number } | null>(null);
	const cur = open ? flows.find((f) => f.id === open.id) : null;
	return (
		<div className={w.group} aria-label={label} role="group">
			{flows.map((f, n) => {
				const screens = screensOf(f, n + 1, defs[f.id] ?? []);
				const t = tpl.find((x) => x.id === f.id);
				const gates = screens.filter(isGate).length;
				return (
					<article key={f.id} className={w.flow} aria-label={f.name}>
						<header className={w.flowHead}>
							<h4 data-no-translate>{f.name}</h4>
							<span className={w.muted}>
								{screens.length} screens · {gates} {gates === 1 ? 'gate' : 'gates'}
								{t?.latest_version ? ` · version ${t.latest_version}` : ''}
							</span>
							{t?.running ? (
								<span className={w.active}>{t.running} active</span>
							) : null}
						</header>
						<dl className={w.meta}>
							<div>
								<dt>What it does</dt>
								<dd data-no-translate>{f.description}</dd>
							</div>
							<div>
								<dt>Started by</dt>
								<dd>{f.startable_by_labels.join(', ') || 'Not set'}</dd>
							</div>
						</dl>
						<ol className={w.lane}>
							{screens.map((s, i) => (
								<li key={s.key}>
									<button
										type="button"
										className={isGate(s) ? w.gate : w.step}
										onClick={() => setOpen({ id: f.id, at: i })}
										aria-label={`${s.no} ${s.title}: open the screen`}
									>
										<span className={isGate(s) ? w.gateNo : w.stepNo}>
											{s.no}
										</span>
										<b data-no-translate>{s.title}</b>
										<span className={w.role}>
											{s.role_label ??
												(s.type.startsWith('AGENT')
													? 'Agent'
													: s.type === 'GATE'
														? 'Rule check'
														: '')}
										</span>
										{s.agent_prepares || s.type.startsWith('AGENT') ? (
											<span className={w.agent}>✦ agent</span>
										) : null}
									</button>
								</li>
							))}
						</ol>
					</article>
				);
			})}
			{cur && open ? (
				<ScreenDialog
					t={cur}
					screens={screensOf(cur, flows.indexOf(cur) + 1, defs[cur.id] ?? [])}
					at={open.at}
					onMove={(i) => setOpen({ id: cur.id, at: i })}
					onClose={() => setOpen(null)}
				/>
			) : null}
		</div>
	);
}

export function ModuleWorkflows({ moduleIds }: { moduleIds: string[]; organisation?: string }) {
	// the module's own workspaces (owner, 20 Nov 2026: "these are the Budgeting & FP&A Work Spaces", the same for every
	// organisation with the module); what an organisation adopted and published is in Processes, not repeated here
	const [own, setOwn] = useState<{
		flows: Startable[];
		defs: Record<string, DraftStep[]>;
	} | null>(null);
	const key = moduleIds.join('|');
	useEffect(() => {
		const ids = [...new Set(key.split('|'))];
		Promise.all([
			adminBrowserService
				.listProcessTemplates()
				.then((r) => (r.ok ? r.json() : { roles: [] })),
			Promise.all(
				ids.map((m) =>
					adminBrowserService
						.getModuleWorkflows(m)
						.then((r) => (r.ok ? r.json() : { workflows: [] }))
						.catch(() => ({ workflows: [] })),
				),
			),
		])
			.then(([a, mods]) => {
				const roles = new Map(
					((a.roles ?? []) as { id: string; label: string }[]).map((r) => [
						r.id,
						r.label,
					]),
				);
				const role = (id: string) => roles.get(id) ?? id.replace(/_/g, ' ');
				const ws = (mods as { workflows: { definition: ModuleDef }[] }[])
					.flatMap((m) => m.workflows.map((x) => x.definition))
					.filter((d) => d.family?.endsWith('_workspaces'));
				setOwn({
					flows: ws.map((d) => fromModule(d, role)),
					defs: Object.fromEntries(ws.map((d) => [d.id, d.steps])),
				});
			})
			.catch(() => setOwn({ flows: [], defs: {} }));
	}, [key]);
	if (!own) return null;
	if (!own.flows.length)
		// the same place for every module (owner, 20 Nov 2026: "the placeholder like Budgeting & FP&A for all the other
		// modules"): its workspaces appear here once the module package defines them
		return (
			<section className={w.wrap} aria-label="Workflows of this module">
				<div className={w.placeholder}>
					<b>No workspaces defined yet</b>
					<p className={w.muted}>
						This module&apos;s workspaces appear here once its package defines them:
						each one a lane of screens and gates, a step opening its screen, as for
						Budgeting &amp; FP&amp;A.
					</p>
				</div>
			</section>
		);
	return (
		<section className={w.wrap} aria-label="Workflows of this module">
			<div className={w.head}>
				<h3>Workspaces</h3>
				<p className={w.muted}>
					The workflows a workspace of this module runs. A step opens the screen as the
					person sees it; a gate is a person&apos;s decision that closes a phase.
				</p>
			</div>
			<p className={w.legend}>
				<span className={w.legendStep}>1</span> Screen: work by one role, often prepared by
				an agent
				<span className={w.legendGate}>G</span> Gate: a person approves, returns with a
				reason, or rejects
			</p>
			{own?.flows.length ? (
				<Lanes flows={own.flows} tpl={[]} defs={own.defs} label="The module's workspaces" />
			) : null}
		</section>
	);
}
