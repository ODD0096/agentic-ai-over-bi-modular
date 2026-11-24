'use client';

/* The canonical Project Space (Step 04 §2.3–2.4, §5): one page for every project. Active: Overview · Work & people ·
   Artifacts & evidence · Activity & audit. Completed: Audit & outcomes first, the rest read-only. It holds process
   facts, people, references and the ledger — no finance KPI (§5.5): figures live in their governed dashboards.
   Every value is a row the API returned; what is not recorded is said so, never filled in. A task opens in the
   Task Cockpit over this page (?cockpit=<item>). */

import Link from 'next/link';
import { useState } from 'react';
import { BaselineCard } from '@/components/baseline/BaselinePanel';
import { TargetCard } from '@/components/targets/TargetPanel';
import { BudgetCard } from '@/components/budget/BudgetPanel';
import { FinalReviewCard } from './FinalReviewCard';
import { CockpitHost, useCockpit } from '@/components/work/Cockpit';
import { Info } from '@/components/work/InsightCards';
import { StageLine } from '@/components/work/Stages';
import { ErrorBox, ReasonDialog, humanize, useLoad, when } from '@/components/work/ui';
import { projectsApi, type Space, type Tab } from './api';
import s from './projects.module.css';

const TAB_LABEL: Record<Tab, string> = {
	overview: 'Overview',
	work: 'Work & people',
	artifacts: 'Artifacts & evidence',
	audit: 'Activity & audit',
};

function short(h: string | null | undefined): string {
	return h ? `${h.replace(/^sha256:/, '').slice(0, 12)}…` : '—';
}

export function ProjectSpace({ id }: { id: string }) {
	const space = useLoad(() => projectsApi.space(id), [id]);
	const [tab, setTab] = useState<Tab | null>(null);
	const [closing, setClosing] = useState(false);
	const [closeErr, setCloseErr] = useState<unknown>(null);
	const sp = space.data;
	const current: Tab | null = tab ?? sp?.default_tab ?? null;
	const completed = sp?.lifecycle.state === 'completed';
	const label = (t: Tab) => (completed && t === 'audit' ? 'Audit & outcomes' : TAB_LABEL[t]);

	return (
		<div className={s.page}>
			<Link href="/projects" className={s.back}>
				← Workspaces
			</Link>
			<ErrorBox error={space.error} />
			{sp ? (
				<>
					<header className={s.top}>
						<div className={s.grow}>
							<h1 className={s.title} data-no-translate>
								{sp.project.name}
							</h1>
							<p className={s.sub}>
								{sp.process
									? `${sp.process.template.title} · version ${sp.process.template.version}`
									: 'No process yet'}
								{sp.workspace?.fiscal_year
									? ` · FY${sp.workspace.fiscal_year}`
									: ''}{' '}
								· lead <span data-no-translate>{sp.project.lead.name}</span>
								{sp.project.creator.id !== sp.project.lead.id ? (
									<>
										{' '}
										· created by{' '}
										<span data-no-translate>{sp.project.creator.name}</span>
									</>
								) : null}
							</p>
							<p className={s.sub}>
								<span className={s.chip}>{sp.lifecycle.label}</span>
								{sp.data_review_required ? (
									<>
										{' '}
										<span className={s.chip}>
											Data review required{' '}
											<Info
												label="Data review required"
												text="The project started on data that is present but not certified (warehouse-seeded, no released FY2026 outlook). Official baseline sign-off and target approval stay blocked until it is certified."
											/>
										</span>
									</>
								) : null}
							</p>
						</div>
						{sp.can_close ? (
							<button
								type="button"
								className={s.solid}
								onClick={() => setClosing(true)}
							>
								Close project
							</button>
						) : null}
					</header>
					<ErrorBox error={closeErr} />
					<div className={s.tabs} role="tablist" aria-label="Workspace">
						{sp.tabs.map((t) => (
							<button
								key={t}
								type="button"
								role="tab"
								id={`tab-${t}`}
								aria-selected={current === t}
								aria-controls={`panel-${t}`}
								className={`${s.tab} ${current === t ? s.tabOn : ''}`}
								onClick={() => setTab(t)}
							>
								{label(t)}
							</button>
						))}
					</div>
					<div role="tabpanel" id={`panel-${current}`} aria-labelledby={`tab-${current}`}>
						{current === 'overview' ? <Overview sp={sp} /> : null}
						{current === 'work' ? <WorkPeople id={id} readOnly={sp.read_only} /> : null}
						{current === 'artifacts' ? <Artifacts id={id} /> : null}
						{current === 'audit' ? <Audit id={id} completed={completed} /> : null}
					</div>
					{closing ? (
						<ReasonDialog
							title="Close this workspace"
							label="Why is it complete?"
							confirm="Close project"
							onCancel={() => setClosing(false)}
							onConfirm={(r) => {
								setClosing(false);
								projectsApi
									.close(id, r)
									.then(() => {
										setTab(null);
										space.reload();
									})
									.catch(setCloseErr);
							}}
						/>
					) : null}
				</>
			) : null}
			<CockpitHost onChanged={space.reload} />
		</div>
	);
}

function Overview({ sp }: { sp: Space }) {
	const cockpit = useCockpit();
	const art = sp.workspace?.artifact;
	return (
		<div className={s.cols}>
			<section className={s.panel} aria-label="Process">
				<h2 className={s.panelTitle}>Process</h2>
				<StageLine stages={sp.stages} />
				<dl className={s.manifest}>
					<dt>Goal</dt>
					<dd>{sp.project.description || '—'} (as written by the creator)</dd>
					{sp.process ? (
						<>
							<dt>Pinned version</dt>
							<dd>
								{sp.process.template.title} v{sp.process.template.version}{' '}
								<span className={s.mono}>{short(sp.process.template.hash)}</span>
							</dd>
						</>
					) : null}
					{sp.workspace ? (
						<>
							<dt>Scope</dt>
							<dd>{sp.workspace.scope.map((e) => e.name).join(', ')}</dd>
							<dt>Actuals cutoff</dt>
							<dd>{sp.workspace.actuals_cutoff}</dd>
						</>
					) : null}
				</dl>
			</section>
			<section className={s.panel} aria-label="Now">
				<h2 className={s.panelTitle}>Now</h2>
				{sp.next ? (
					<div className={s.well}>
						<span className={s.wellMain}>
							<span className={s.wellTitle} data-no-translate>
								{sp.next.title}
							</span>
							<span className={s.wellSub}>
								{sp.next.owner_name ?? `${humanize(sp.next.assignee_role)} queue`} ·
								due {when(sp.next.due_at)}
							</span>
						</span>
						<button
							type="button"
							className={s.ghost}
							onClick={() => cockpit.open(sp.next!.id)}
						>
							Open
						</button>
					</div>
				) : (
					<p className={s.calm}>No open task.</p>
				)}
				{sp.blockers.length ? (
					<ul className={s.issues} aria-label="Blockers">
						{sp.blockers.map((b) => (
							<li key={b.id}>
								<span data-no-translate>{b.title}</span>: {b.blocked_reason}
							</li>
						))}
					</ul>
				) : (
					<p className={s.calm}>No blockers.</p>
				)}
				{art?.ref ? (
					<p className={s.calm}>
						Deliverable: <b>{humanize(art.kind)}</b>{' '}
						<span className={s.mono}>{art.ref}</span> ·{' '}
						{sp.lifecycle.artifact_status ?? 'unknown'}
					</p>
				) : null}
				{!sp.workspace && !sp.read_only ? (
					<Link
						href={`/processes/new?project=${encodeURIComponent(sp.project.id)}`}
						className={s.link}
					>
						Start a process here
					</Link>
				) : null}
				{(sp.workspace || sp.process) && sp.workspace?.artifact?.kind !== 'budget_cycle' ? (
					<BaselineCard projectId={sp.project.id} readOnly={sp.read_only} />
				) : null}
				{sp.workspace?.artifact?.kind === 'budget_cycle' ? (
					<BudgetCard projectId={sp.project.id} readOnly={sp.read_only} />
				) : null}
				{sp.workspace?.artifact?.kind === 'target_package' ? (
					<TargetCard projectId={sp.project.id} readOnly={sp.read_only} />
				) : null}
				{sp.process ? (
					<FinalReviewCard processId={sp.process.id} readOnly={sp.read_only} />
				) : null}
				{sp.certification ? (
					<p className={s.calm}>
						Baseline sign-off and target approval:{' '}
						<b>
							{sp.certification.state === 'CERTIFIED'
								? 'allowed'
								: 'blocked until the baseline is certified and accepted'}
						</b>{' '}
						<Info
							label="Certification"
							text={`${sp.certification.reasons.join(' ')} ${sp.certification.note}`}
						/>
					</p>
				) : null}
			</section>
		</div>
	);
}

function WorkPeople({ id, readOnly }: { id: string; readOnly: boolean }) {
	const { data, error } = useLoad(() => projectsApi.people(id), [id]);
	const cockpit = useCockpit();
	return (
		<section className={s.panel} aria-label="Work and people">
			<ErrorBox error={error} />
			{data ? (
				<>
					<p className={s.calm}>
						Lead <b data-no-translate>{data.lead.name}</b> · created by{' '}
						<span data-no-translate>{data.creator.name}</span>{' '}
						<Info label="Accountability" text={data.note} />
					</p>
					<div className={s.hscroll}>
						<div className={s.matrix} role="table" aria-label="Steps, owners and state">
							<div role="row" className={s.contents}>
								{[
									'Stage / task',
									'Accountable',
									'AI preparing',
									'Due',
									'State',
									'Action',
								].map((h) => (
									<span key={h} role="columnheader" className={s.mh}>
										{h}
									</span>
								))}
							</div>
							{data.steps.map((st) => {
								const it = st.items.at(-1);
								return (
									<div
										role="row"
										key={`${st.process_id}-${st.key}`}
										className={s.contents}
									>
										<span role="cell">
											<b>{st.gate ? `${st.gate} · ` : ''}</b>
											{st.title}
											<br />
											<span className={s.wellSub}>{st.stage ?? ''}</span>
										</span>
										<span role="cell">
											{it?.owner?.name ??
												(it?.queue_role
													? `${it.queue_role} queue`
													: null) ??
												st.planned_owner?.name ??
												`${st.role_label ?? 'Role'} (at start)`}
											{st.eligible_now && !st.eligible_now.eligible ? (
												<>
													<br />
													<span className={s.fieldError}>
														No longer eligible:{' '}
														{st.eligible_now.why.join('; ')}
													</span>
												</>
											) : null}
											{it?.assignments.length ? (
												<details className={s.more}>
													<summary>History</summary>
													<ul className={s.issues}>
														{it.assignments.map((a, i) => (
															<li key={i}>
																{a.actor} · {a.responsibility} · by{' '}
																{a.assigned_by}{' '}
																{when(a.assigned_at)}
																{a.revoked_at
																	? ` · ended ${when(a.revoked_at)}`
																	: ''}
																{a.reason ? ` · “${a.reason}”` : ''}
															</li>
														))}
													</ul>
												</details>
											) : null}
										</span>
										<span role="cell">
											{it?.agent
												? humanize(it.agent.run_state)
												: (st.agents[0]?.label ?? '—')}
											{st.post_gate_review.length
												? ` · review ${st.post_gate_review.at(-1)}`
												: ''}
										</span>
										<span role="cell">
											{it?.due_at
												? when(it.due_at)
												: st.planned_due_at
													? when(st.planned_due_at)
													: '—'}
										</span>
										<span role="cell">
											{it ? humanize(it.state.toLowerCase()) : 'Not started'}
											{it?.blocked_reason ? (
												<>
													{' '}
													<Info
														label="Why blocked"
														text={it.blocked_reason}
													/>
												</>
											) : null}
										</span>
										<span role="cell">
											{it &&
											!readOnly &&
											!['COMPLETED', 'CANCELED'].includes(it.state) ? (
												<button
													type="button"
													className={s.link}
													onClick={() => cockpit.open(it.id)}
												>
													Open in Focus mode
												</button>
											) : (
												'—'
											)}
										</span>
									</div>
								);
							})}
						</div>
					</div>
				</>
			) : null}
		</section>
	);
}

function Artifacts({ id }: { id: string }) {
	const { data, error } = useLoad(() => projectsApi.artifacts(id), [id]);
	return (
		<section className={s.panel} aria-label="Artifacts and evidence">
			<ErrorBox error={error} />
			{data ? (
				<>
					<p className={s.calm}>{data.note}</p>
					<ul className={`${s.wells} ${s.timeline}`}>
						{data.artifacts.map((a, i) => (
							<li key={`${a.type}-${a.ref ?? i}`} className={s.well}>
								<span className={s.wellMain}>
									<span className={s.wellTitle}>
										{humanize(a.type)}
										{a.title && a.title !== a.ref ? ` · ${a.title}` : ''}
									</span>
									<span className={s.wellSub}>
										{a.empty ??
											[
												a.ref,
												a.hash ? `hash ${short(a.hash)}` : null,
												a.provenance ? `provenance ${a.provenance}` : null,
												a.certification
													? `certification ${a.certification}`
													: null,
												a.published_at
													? `published ${when(a.published_at)}`
													: null,
												a.at ? when(a.at) : null,
											]
												.filter(Boolean)
												.join(' · ')}
									</span>
								</span>
								<span className={s.chip}>{humanize(a.status.toLowerCase())}</span>
								{a.source ? <Info label="Source" text={a.source} /> : null}
							</li>
						))}
					</ul>
				</>
			) : null}
		</section>
	);
}

function Audit({ id, completed }: { id: string; completed: boolean }) {
	const oc = useLoad(() => projectsApi.outcomes(id), [id]);
	const [kind, setKind] = useState<'business' | 'agent' | 'all'>('business');
	const [pages, setPages] = useState<number[]>([]);
	const first = useLoad(() => projectsApi.timeline(id, kind), [id, kind]);
	const o = oc.data;
	const outcome = o ? (
		<section className={s.panel} aria-label="Audit and outcomes">
			<h2 className={s.panelTitle}>{completed ? 'Outcome' : 'Audit so far'}</h2>
			<p className={s.calm}>
				{o.lifecycle.label}
				{o.final_outcome.artifact ? (
					<>
						{' · '}
						{humanize(o.final_outcome.artifact.type)}{' '}
						<span className={s.mono}>{o.final_outcome.artifact.ref}</span> ·{' '}
						{o.final_outcome.artifact.status}
						{o.final_outcome.artifact.hash
							? ` · hash ${short(o.final_outcome.artifact.hash)}`
							: ''}
					</>
				) : null}
			</p>
			{o.final_outcome.closed ? (
				<p className={s.calm}>
					Closed {when(o.final_outcome.closed.at)} by {o.final_outcome.closed.by}: “
					{o.final_outcome.closed.reason}”
				</p>
			) : null}
			<ul className={s.wells}>
				{o.milestones.map((m) => (
					<li key={m.key} className={s.well}>
						<span className={s.wellMain}>
							<span className={s.wellTitle}>{m.label}</span>
							<span className={s.wellSub}>
								{m.recorded
									? `${when(m.at)}${m.count && m.count > 1 ? ` · ${m.count} events` : ''}`
									: m.detail}
							</span>
						</span>
						<span className={`${s.state} ${m.recorded ? s.stateOk : ''}`}>
							{m.recorded ? 'Recorded' : 'Not recorded'}
						</span>
					</li>
				))}
			</ul>
			{o.decisions.length ? (
				<>
					<h3 className={s.panelTitle}>Decisions</h3>
					<ul className={s.issues}>
						{o.decisions.map((d) => (
							<li key={d.id}>
								{when(d.decided_at)} · <span data-no-translate>{d.actor}</span>{' '}
								{d.sent_back ? 'sent back' : `chose ${humanize(d.route_key)}`}
								{d.step_key ? ` (${humanize(d.step_key)})` : ''}: “{d.rationale}”
							</li>
						))}
					</ul>
				</>
			) : null}
			{o.agent_runs.length ? (
				<details className={s.more}>
					<summary>Agent runs ({o.agent_runs.length})</summary>
					<ul className={s.issues}>
						{o.agent_runs.map((r) => (
							<li key={r.id}>
								{when(r.created_at)} · {r.title} ·{' '}
								{humanize(r.run_state.toLowerCase())} · model {r.model ?? '—'} ·
								prompt <span className={s.mono}>{short(r.prompt_sha256)}</span>
								{r.on_behalf_of_name ? ` · for ${r.on_behalf_of_name}` : ''}
								{r.error ? ` · ${r.error}` : ''}
							</li>
						))}
					</ul>
				</details>
			) : null}
			{o.failures.length ? (
				<>
					<h3 className={s.panelTitle}>Failures and overrides</h3>
					<ul className={s.issues}>
						{o.failures.map((f) => (
							<li key={f.id}>
								{when(f.at)} · {humanize(f.type)} · {f.actor}
								{f.reason ? `: ${f.reason}` : ''}
							</li>
						))}
					</ul>
				</>
			) : null}
			<p className={s.calm}>
				{o.downstream_note} {o.export.note}
			</p>
		</section>
	) : null;
	return (
		<div className={s.cols}>
			{completed ? outcome : null}
			<section className={s.panel} aria-label="Activity">
				<div className={s.top}>
					<h2 className={s.panelTitle}>Activity</h2>
					<div className={s.segmented} role="radiogroup" aria-label="Which events">
						{(['business', 'agent', 'all'] as const).map((k) => (
							<button
								key={k}
								type="button"
								role="radio"
								aria-checked={kind === k}
								className={`${s.segOpt} ${kind === k ? s.segOptOn : ''}`}
								onClick={() => {
									setKind(k);
									setPages([]);
								}}
							>
								{k === 'business'
									? 'Decisions & events'
									: k === 'agent'
										? 'Agents'
										: 'All'}
							</button>
						))}
					</div>
				</div>
				<ErrorBox error={first.error} />
				{first.data ? (
					<>
						<p className={s.calm}>
							Ledger{' '}
							{first.data.ledger
								? first.data.ledger.ok
									? `verified (${first.data.ledger.events} events in the chain)`
									: `check FAILED at event ${first.data.ledger.broken_at}`
								: 'check unavailable'}
						</p>
						<ul className={s.timeline}>
							{first.data.events.map((e) => (
								<li key={e.id} className={s.well}>
									<span className={s.wellMain}>
										<span className={s.wellTitle}>
											{humanize(e.event_type)}
										</span>
										<span className={s.wellSub}>
											{when(e.occurred_at)} · {e.actor_type}{' '}
											<span data-no-translate>
												{e.actor_name ?? e.actor_id}
											</span>
											{e.actor_role ? ` (${e.actor_role})` : ''}
											{e.reason ? ` · “${e.reason}”` : ''}
										</span>
									</span>
									<span
										className={`${s.state} ${e.ledger === 'verified' ? s.stateOk : s.stateBad}`}
									>
										{e.ledger}
									</span>
								</li>
							))}
							{pages.map((c) => (
								<MoreEvents key={c} id={id} kind={kind} cursor={c} />
							))}
						</ul>
						{first.data.next && !pages.length ? (
							<button
								type="button"
								className={s.ghost}
								onClick={() => setPages([first.data!.next as number])}
							>
								Older events
							</button>
						) : null}
					</>
				) : null}
			</section>
			{!completed ? outcome : null}
		</div>
	);
}

function MoreEvents({ id, kind, cursor }: { id: string; kind: string; cursor: number }) {
	const { data } = useLoad(() => projectsApi.timeline(id, kind, cursor), [id, kind, cursor]);
	const [more, setMore] = useState(false);
	if (!data) return null;
	return (
		<>
			{data.events.map((e) => (
				<li key={e.id} className={s.well}>
					<span className={s.wellMain}>
						<span className={s.wellTitle}>{humanize(e.event_type)}</span>
						<span className={s.wellSub}>
							{when(e.occurred_at)} · {e.actor_type}{' '}
							<span data-no-translate>{e.actor_name ?? e.actor_id}</span>
						</span>
					</span>
					<span
						className={`${s.state} ${e.ledger === 'verified' ? s.stateOk : s.stateBad}`}
					>
						{e.ledger}
					</span>
				</li>
			))}
			{data.next ? (
				more ? (
					<MoreEvents id={id} kind={kind} cursor={data.next} />
				) : (
					<li>
						<button type="button" className={s.ghost} onClick={() => setMore(true)}>
							Older events
						</button>
					</li>
				)
			) : null}
		</>
	);
}
