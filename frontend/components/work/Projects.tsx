'use client';

/* Projects and processes (spec §3.4): a project is a workspace holding processes, items and decisions; a process is
   one run of a published template, pinned to its version, with each step's state, who has it, and its history. A
   process is started with the New workflow wizard (every organisation), its setup form checked on the server; an
   organisation with Budgeting & FP&A makes its planning workspaces with the FP&A wizard. */

import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { useState } from 'react';
import { NewWorkspaceWizard, WorkflowsCatalogue } from '@/components/fpa/Wizard';
import { WorkspacePanel } from '@/components/fpa/WorkspacePanel';
import type { Context as FpaContext } from '@/components/fpa/types';
import { useFpa } from '@/components/fpa/ui';
import { ProjectSpace } from '@/components/projects/ProjectSpace';
import { ProjectWizard } from '@/components/projects/ProjectWizard';
import { fpaLedgerOn, legacyFpaOn } from '@/lib/tenant/types';
import { useTenant } from '@/lib/tenant/context';
import { workApi, type StartablePlan } from './api';
import { ApprovalFactsView } from './ApprovalPanel';
import { NewWorkflowWizard } from './NewWorkflowWizard';
import { ProjectSpacesBoard } from './ProjectSpaces';
import ps from './projectSpaces.module.css';
import type { AuditEvent, ProcessView } from './types';
import {
	ErrorBox,
	PageHeader,
	ReadinessBadge,
	displayTitle,
	moduleName,
	personName,
	StateBadge,
	VerifyBadge,
	day,
	useLoad,
	when,
	TYPE_LABEL,
} from './ui';
import styles from './work.module.css';

export function ProjectsList() {
	const tenant = useTenant();
	// Budgeting & FP&A: the deprecated workspace wizard shows only while the legacy experience is on (fpa/legacy.py)
	const fpaOn = legacyFpaOn(tenant);
	// with the legacy screens off, Budgeting & FP&A projects are made by the canonical project wizard (Step 04)
	const canonical = fpaLedgerOn(tenant) && !fpaOn;
	const sp = useSearchParams();
	const router = useRouter();
	const fpaCtx = useFpa<FpaContext>(fpaOn ? '/fpa/context' : null);
	const deepNew = sp.get('new');
	const [wizard, setWizard] = useState<boolean>(!!deepNew);
	const [catalogue, setCatalogue] = useState(false);
	const [startKey, setStartKey] = useState<string | null>(null);
	// the canonical wizard; an old deep link (/projects?new=W01&fiscal_year=…) opens it with the same context
	const [pw, setPw] = useState<{ template?: string; fiscal_year?: number } | null>(null);
	const [deepDone, setDeepDone] = useState(false);
	const deepFy = sp.get('fiscal_year') ? Number(sp.get('fiscal_year')) : undefined;
	const pwInit =
		pw ??
		(canonical && deepNew && !deepDone ? { template: deepNew, fiscal_year: deepFy } : null);
	const closeWizard = () => {
		setPw(null);
		setDeepDone(true);
		if (deepNew) router.replace('/projects');
	};
	const { data, error } = useLoad(() => workApi.projects(), []);
	const { data: procs } = useLoad(() => workApi.processes(), []);
	// the New workflow wizard (every organisation); with FP&A it starts the templates its own wizard does not make
	const [flow, setFlow] = useState(false);
	// an FP&A workspace template is made by its own wizard: without the legacy one, the canonical project wizard does it
	const startable = ((procs?.startable ?? []) as StartablePlan[]).filter(
		(t) =>
			t.can_start &&
			(fpaOn || (t as { start_via?: string | null }).start_via !== 'fpa_workspace'),
	);
	const loose = (procs?.processes ?? []).filter((p) => !p.project_id);
	return (
		<div className={styles.page}>
			<div className={styles.inner}>
				<PageHeader
					title={
						<>
							<span className={ps.eyebrow}>Work</span>
							Workspaces
						</>
					}
					sub={
						fpaOn
							? 'Where planning work happens together. Coordinate processes, people, tasks and decisions across the planning cycle.'
							: 'Where work happens together. Coordinate processes, people, tasks and decisions.'
					}
					actions={
						<div className={styles.row}>
							{fpaOn ? (
								<button
									type="button"
									className={styles.ghost}
									onClick={() => setCatalogue(true)}
								>
									Workflows
								</button>
							) : null}
							{!fpaOn || startable.length ? (
								<button
									type="button"
									className={styles.ghost}
									onClick={() => setFlow(true)}
								>
									Start a process
								</button>
							) : null}
							<button
								type="button"
								className={styles.solid}
								onClick={() =>
									fpaOn ? setWizard(true) : canonical ? setPw({}) : setFlow(true)
								}
							>
								+ New workspace
							</button>
						</div>
					}
				/>
				<ErrorBox error={error} />
				{data && !data.projects.length && !loose.length && (
					<p className={styles.empty}>
						No workspaces or processes yet. Start a process, or make a workspace to
						group them.
					</p>
				)}
				{data && (data.projects.length > 0 || loose.length > 0) ? (
					<ProjectSpacesBoard projects={data.projects} loose={loose} />
				) : null}
			</div>
			{wizard && fpaCtx.data ? (
				<NewWorkspaceWizard
					ctx={fpaCtx.data}
					init={{
						template: startKey ?? deepNew ?? undefined,
						fiscal_year: sp.get('fiscal_year')
							? Number(sp.get('fiscal_year'))
							: undefined,
						reference_ids: sp.get('transfer')
							? [sp.get('transfer') as string]
							: undefined,
						period: sp.get('period') ?? undefined,
					}}
					onClose={() => {
						setWizard(false);
						if (deepNew) router.replace('/projects');
					}}
					onCreated={(r) => router.push(`/projects/${r.project_id}`)}
				/>
			) : null}
			{catalogue ? (
				<WorkflowsCatalogue
					onClose={() => setCatalogue(false)}
					onStart={(k) => {
						setCatalogue(false);
						setStartKey(k);
						setWizard(true);
					}}
				/>
			) : null}
			{flow ? (
				<NewWorkflowWizard
					allowEmpty={!fpaOn}
					onClose={() => setFlow(false)}
					onFpaWorkspace={(k) => {
						setFlow(false);
						if (fpaOn) {
							setStartKey(k);
							setWizard(true);
						} else setPw({ template: k });
					}}
				/>
			) : null}
			{pwInit ? <ProjectWizard init={pwInit} onClose={closeWizard} /> : null}
		</div>
	);
}

/** One canonical Project Space for every project (Step 04); the old page stays as the rollback path while the
    legacy FP&A experience is switched on (FF_LEGACY_FPA_UI). */
export function ProjectPage({ id }: { id: string }) {
	const fpaOn = legacyFpaOn(useTenant());
	return fpaOn ? <LegacyProjectPage id={id} /> : <ProjectSpace id={id} />;
}

function LegacyProjectPage({ id }: { id: string }) {
	const { data, error } = useLoad(() => workApi.project(id), [id]);
	const fpaOn = true;
	return (
		<div className={styles.page}>
			<div className={styles.inner}>
				<Link href="/projects" className={styles.link}>
					← Workspaces
				</Link>
				<ErrorBox error={error} />
				{data && (
					<>
						<header className={styles.top}>
							<div>
								<h1 className={styles.pageTitle} data-no-translate>
									{data.project.name}
								</h1>
								<p className={styles.sub} data-no-translate>
									{data.project.description || 'No description.'} · owner{' '}
									{personName(data.project.owner, 'someone')}
								</p>
							</div>
							<Link href={`/processes/new?project=${id}`} className={styles.primary}>
								Start a process here
							</Link>
						</header>
						{data.processes
							.filter(
								(p) =>
									fpaOn &&
									(p as { module_id?: string }).module_id === 'budgeting_fpa',
							)
							.map((p) => (
								<WorkspacePanel key={p.id} processId={p.id} />
							))}
						<div className={styles.grid}>
							<section className={styles.tile}>
								<h2 className={styles.h2}>Processes</h2>
								{data.processes.length ? (
									<ul className={styles.list}>
										{data.processes.map((p) => (
											<li key={p.id}>
												<Link
													href={`/processes/${p.id}`}
													className={styles.listRow}
												>
													<span className={styles.listMain}>
														<span
															className={styles.listTitle}
															data-no-translate
														>
															{p.title}
														</span>
														<span className={styles.small}>
															{p.template_title} v{p.version} ·{' '}
															{p.status}
															{p.current_step
																? ` · now: ${p.current_step.step_key.replace(/_/g, ' ')}`
																: ''}
														</span>
													</span>
												</Link>
											</li>
										))}
									</ul>
								) : (
									<p className={styles.empty}>No processes in this workspace.</p>
								)}
							</section>
							<section className={styles.tile}>
								<h2 className={styles.h2}>Work</h2>
								{data.items.length ? (
									<ul className={styles.list}>
										{data.items.map((it) => (
											<li key={it.id}>
												<Link
													href={`/work/items/${encodeURIComponent(it.id)}`}
													className={styles.listRow}
												>
													<span className={styles.listMain}>
														<span
															className={styles.listTitle}
															data-no-translate
														>
															{displayTitle(it.title)}
														</span>
														<span className={styles.row}>
															<StateBadge item={it} />
															<ReadinessBadge
																readiness={it.readiness}
															/>
														</span>
														{/* the same approval as on Home and Work: one item, decided where it opens */}
														{it.approval &&
														it.state === 'AWAITING_APPROVAL' ? (
															<ApprovalFactsView
																a={it.approval}
																compact
															/>
														) : null}
													</span>
												</Link>
											</li>
										))}
									</ul>
								) : (
									<p className={styles.empty}>No work items.</p>
								)}
							</section>
						</div>
						<section className={styles.tile}>
							<h2 className={styles.h2}>Decisions</h2>
							{data.decisions.length ? (
								<ul className={styles.list}>
									{data.decisions.map((d) => (
										<li key={d.id} className={styles.small}>
											{when(d.decided_at)} ·{' '}
											<b data-no-translate>{d.actor_name ?? d.actor_id}</b>
											{d.actor_role ? ` (${d.actor_role})` : ''} chose{' '}
											<b>{d.route_key.replace(/_/g, ' ')}</b>: “{d.rationale}”
										</li>
									))}
								</ul>
							) : (
								<p className={styles.muted}>No decisions yet.</p>
							)}
						</section>
					</>
				)}
			</div>
		</div>
	);
}

const TL: Record<string, string> = {
	completed: styles.tlDone,
	active: styles.tlActive,
	waiting: styles.tlActive,
	failed: styles.tlFailed,
};

export function ProcessPage({ id }: { id: string }) {
	const { data: v, error } = useLoad<ProcessView>(() => workApi.process(id), [id]);
	const fpaOn = legacyFpaOn(useTenant());
	return (
		<div className={styles.page}>
			<div className={styles.inner}>
				<Link href="/projects" className={styles.link}>
					← Workspaces
				</Link>
				<ErrorBox error={error} />
				{v && (
					<>
						<header className={styles.top}>
							<div>
								<h1 className={styles.pageTitle} data-no-translate>
									{v.process.title}
								</h1>
								<p className={styles.sub}>
									{v.template.title} v{v.template.version} ·{' '}
									{moduleName(v.template.module_id)} · {v.process.status} ·
									started by{' '}
									<span data-no-translate>
										{personName(v.started_by, 'someone')}
									</span>{' '}
									{day(v.process.started_at)}
									{v.project ? (
										<>
											{' · '}
											<Link href={`/projects/${v.project.id}`}>
												{v.project.name}
											</Link>
										</>
									) : null}
								</p>
								<p className={styles.small}>
									Runs under template hash {v.template.hash.slice(0, 12)}; later
									edits of the template do not change it.
								</p>
							</div>
						</header>
						{fpaOn && v.template.module_id === 'budgeting_fpa' ? (
							<WorkspacePanel processId={id} />
						) : null}
						<div className={styles.grid}>
							<section className={styles.tile} aria-label="Steps">
								<h2 className={styles.h2}>Steps</h2>
								<ol className={styles.timeline}>
									{v.graph.map((s) => (
										<li key={s.key} className={styles.tlItem}>
											<span
												className={`${styles.tlDot} ${TL[s.status] ?? ''}`}
												aria-hidden
											/>
											<span className={styles.listMain}>
												<span className={styles.listTitle}>
													{s.title}
													{s.iteration > 1
														? ` · round ${s.iteration}`
														: ''}
												</span>
												<span className={styles.small}>
													{s.type.replace(/_/g, ' ').toLowerCase()}
													{s.role_label
														? ` · ${s.role_label}`
														: ''} · {s.status.replace(/_/g, ' ')}
												</span>
											</span>
										</li>
									))}
								</ol>
							</section>
							<section className={styles.tile} aria-label="Work in this process">
								<h2 className={styles.h2}>Work in this process</h2>
								<ul className={styles.list}>
									{v.items.map((it) => (
										<li key={it.id}>
											<Link
												href={`/work/items/${encodeURIComponent(it.id)}`}
												className={styles.listRow}
											>
												<span className={styles.listMain}>
													<span
														className={styles.listTitle}
														data-no-translate
													>
														{displayTitle(it.title)}
													</span>
													<span className={styles.row}>
														<span className={styles.small}>
															{TYPE_LABEL[it.type] ?? it.type}
														</span>
														<StateBadge item={it} />
														<ReadinessBadge readiness={it.readiness} />
														{it.owner && (
															<span className={styles.small}>
																{personName(it.owner)}
															</span>
														)}
													</span>
												</span>
											</Link>
										</li>
									))}
								</ul>
								{v.decisions.length > 0 && (
									<>
										<h2 className={styles.h2}>Decisions</h2>
										<ul className={styles.list}>
											{v.decisions.map((d) => (
												<li key={d.id} className={styles.small}>
													{when(d.decided_at)} ·{' '}
													<b data-no-translate>
														{d.actor_name ?? d.actor_id}
													</b>
													{d.actor_role ? ` (${d.actor_role})` : ''} chose{' '}
													<b>{d.route_key.replace(/_/g, ' ')}</b>: “
													{d.rationale}”
												</li>
											))}
										</ul>
									</>
								)}
							</section>
						</div>
						{(v.evidence?.length ?? 0) > 0 && (
							<section className={styles.tile} aria-label="Baseline evidence">
								<h2 className={styles.h2}>Baseline evidence</h2>
								<ul className={styles.list}>
									{v.evidence!.map((e) => (
										<li key={e.id} className={styles.listRow}>
											<span className={styles.listMain}>
												<span data-no-translate>
													{e.statement ?? 'Restricted source'}
												</span>
												<span className={styles.row}>
													<VerifyBadge state={e.current_state} />
													<span className={styles.small}>
														{e.id} ·{' '}
														{e.source_type
															.replace(/_/g, ' ')
															.toLowerCase()}
														{e.as_of ? ` · ${e.as_of}` : ''}
													</span>
												</span>
											</span>
										</li>
									))}
								</ul>
							</section>
						)}
						<section className={styles.tile} aria-label="Process history">
							<h2 className={styles.h2}>History (read-only)</h2>
							<ul className={styles.list}>
								{(v.history ?? []).map((e: AuditEvent) => (
									<li key={e.id} className={styles.small}>
										{when(e.occurred_at)} ·{' '}
										<b>{e.event_type.replace(/_/g, ' ')}</b> · {e.actor_type}{' '}
										<span data-no-translate>{e.actor_name ?? e.actor_id}</span>
										{e.reason ? ` · “${e.reason}”` : ''}
									</li>
								))}
							</ul>
						</section>
					</>
				)}
			</div>
		</div>
	);
}
