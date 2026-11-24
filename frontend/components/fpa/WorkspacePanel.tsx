'use client';

/* The FP&A part of a workspace (spec v2.0 F2, G4, H2): the workspace state, the version controls (Input complete →
   Calculated → Reconciled → Reviewed → Approved → Published — controls, not workflow steps), every gate's final agent
   review with its drawer, and what the FP&A Head (or the decider) may do about a finding: accept an advisory,
   override a business blocker with a reason, send the gate back, retry an unavailable review, reopen a passed gate.
   A hard control is never overridable and the buttons say so. */

import Link from 'next/link';
import { useMemo, useState } from 'react';
import { StageLine } from '@/components/work/Stages';
import type { Stage } from '@/components/work/types';
import w from '@/components/work/work.module.css';
import { FpaError, actionKey, post } from './api';
import s from './fpa.module.css';
import { month } from './format';
import type { Context, Review } from './types';
import { Dialog, Loading, Problem, ReasonField, Section, Status, useFpa } from './ui';

type WsView = {
	workspace: {
		id: string;
		template_key: string;
		title: string;
		fiscal_year: number | null;
		actuals_cutoff: string | null;
		entity_scope: string[];
		artifact: { kind: string; ref: string | null };
		project_id: string;
		process_id: string;
	};
	state: string;
	artifact_status: string | null;
	stages: Stage[];
	reviews: Review[];
	process: { id: string; status: string; title: string };
};

const STATE_LABEL: Record<string, string> = {
	active: 'Active',
	blocked: 'Blocked',
	awaiting_human_gate: 'Awaiting a gate decision',
	postgate_agent_review: 'Final agent review running',
	needs_rework: 'Needs rework',
	approved_pending_publish: 'Approved · pending publication',
	published: 'Published',
	completed: 'Completed',
	cancelled: 'Cancelled',
};
const ARTIFACT_LINK: Record<string, string> = {
	budget_plan: '/dashboards/planning?tab=budget',
	forecast_plan: '/dashboards/planning?tab=forecast',
	workforce_plan: '/dashboards/planning?tab=workforce',
	transfer: '/dashboards/budget-control',
	monthly_pack: '/dashboards/actuals-variance',
	peer_basket: '/dashboards/peer-benchmarking',
};

function controlsOf(ws: WsView): { label: string; done: boolean }[] {
	const passed = new Set(
		ws.reviews
			.filter(
				(r) =>
					r.status === 'done' &&
					(r.review?.status === 'PASS' ||
						r.resolutions.some(
							(x) =>
								x.action === 'accept_advisory' || x.action === 'override_business',
						)),
			)
			.map((r) => r.gate_id),
	);
	const k = ws.workspace.template_key;
	const g = (id: string) => passed.has(id);
	if (k === 'W01')
		return [
			{ label: 'Input complete', done: g('G1') && g('G2') },
			{ label: 'Calculated', done: g('G3') },
			{ label: 'Reconciled', done: g('G3') },
			{ label: 'Reviewed', done: g('G4') },
			{
				label: 'Approved',
				done:
					g('G5') ||
					ws.artifact_status === 'approved' ||
					ws.artifact_status === 'published',
			},
			{ label: 'Published', done: ws.artifact_status === 'published' },
		];
	if (k === 'W02')
		return [
			{ label: 'Input complete', done: g('G1') },
			{ label: 'Calculated', done: g('G2') },
			{ label: 'Reconciled', done: g('G3') },
			{ label: 'Reviewed', done: g('G3') },
			{ label: 'Approved', done: g('G4') },
			{ label: 'Published', done: ws.artifact_status === 'published' },
		];
	return [];
}

export function WorkspacePanel({ processId }: { processId: string }) {
	const list = useFpa<{ id: string; process_id: string }[]>('/fpa/workspaces');
	const wsId = useMemo(
		() => list.data?.find((x) => x.process_id === processId)?.id ?? null,
		[list.data, processId],
	);
	const v = useFpa<WsView>(wsId ? `/fpa/workspaces/${wsId}` : null);
	const ctx = useFpa<Context>('/fpa/context');
	const [open, setOpen] = useState<Review | null>(null);
	const [reopen, setReopen] = useState<string | null>(null);
	if (list.error) return <Problem error={list.error} />;
	if (!wsId) return null;
	if (v.error) return <Problem error={v.error} />;
	if (!v.data) return <Loading />;
	const d = v.data;
	const perms = new Set(ctx.data?.scope.permissions ?? []);
	const controls = controlsOf(d);
	// the newest review of each gate first; the earlier ones are history, one click away
	const seen = new Set<string>();
	const latest: Review[] = [];
	const earlier: Review[] = [];
	for (const r of d.reviews) {
		if (seen.has(r.gate_id)) earlier.push(r);
		else {
			seen.add(r.gate_id);
			latest.push(r);
		}
	}
	const passedGates = d.stages.flatMap((st) =>
		(st.steps ?? [st])
			.filter((x) => x.gate && x.state === 'done')
			.map((x) => ({ key: x.key, gate: x.gate! })),
	);
	return (
		<section className={w.tile} aria-label="FP&A workspace">
			<div className={s.cardHead}>
				<h2 className={s.workspaceTitle}>Workspace {d.workspace.template_key}</h2>
				<Status value={STATE_LABEL[d.state] ?? d.state} />
			</div>
			<p className={w.small}>
				{d.workspace.fiscal_year ? `FY${d.workspace.fiscal_year} · ` : ''}actuals to{' '}
				{d.workspace.actuals_cutoff ? month(d.workspace.actuals_cutoff) : '—'} · works on
				the {d.workspace.artifact.kind.replace(/_/g, ' ')}
				{d.artifact_status ? ` (${d.artifact_status})` : ''} ·{' '}
				<Link
					className={w.link}
					href={ARTIFACT_LINK[d.workspace.artifact.kind] ?? '/dashboards'}
				>
					Open the dashboard
				</Link>
			</p>
			<StageLine stages={d.stages} />
			{controls.length ? (
				<div className={s.pillRow} aria-label="Version controls">
					{controls.map((c) => (
						<span key={c.label} className={c.done ? s.statusPass : s.statusInfo}>
							{c.done ? '✓ ' : ''}
							{c.label}
						</span>
					))}
				</div>
			) : null}
			<h3 className={s.sectionTitle}>Agent reviews after each gate</h3>
			<ul className={w.list}>
				{latest.map((r) => (
					<ReviewRow key={r.id} r={r} onOpen={() => setOpen(r)} />
				))}
				{!d.reviews.length ? <li className={w.muted}>No gate decided yet.</li> : null}
			</ul>
			{earlier.length ? (
				<details className={s.quietMore}>
					<summary>Earlier reviews ({earlier.length})</summary>
					<ul className={w.list}>
						{earlier.map((r) => (
							<ReviewRow key={r.id} r={r} onOpen={() => setOpen(r)} />
						))}
					</ul>
				</details>
			) : null}
			{perms.has('fpa:gate:reopen:any') && passedGates.length ? (
				<details className={s.quietMore}>
					<summary>Reopen a passed gate</summary>
					<div className={w.row}>
						{passedGates.map((g) => (
							<button
								key={g.key}
								type="button"
								className={w.ghost}
								onClick={() => setReopen(g.key)}
							>
								Reopen {g.gate.id}
							</button>
						))}
					</div>
				</details>
			) : null}
			{open ? (
				<ReviewDrawer
					review={open}
					perms={perms}
					onClose={() => setOpen(null)}
					onDone={() => {
						setOpen(null);
						v.reload();
					}}
				/>
			) : null}
			{reopen ? (
				<ReopenDialog
					processId={processId}
					stepKey={reopen}
					onClose={() => setReopen(null)}
					onDone={() => {
						setReopen(null);
						v.reload();
					}}
				/>
			) : null}
		</section>
	);
}

const when = (iso: string) =>
	new Date(iso).toLocaleString('en-GB', {
		day: 'numeric',
		month: 'short',
		hour: '2-digit',
		minute: '2-digit',
	});

function ReviewRow({ r, onOpen }: { r: Review; onOpen: () => void }) {
	return (
		<li className={w.listRow}>
			<span className={w.listMain}>
				<span>
					<b>{r.gate_id}</b> {r.gate_name}
				</span>
				<span className={w.small}>
					{r.label}
					{r.mode === 'override' ? ' after an override' : ''} ·{' '}
					{when(String(r.created_at))}
				</span>
			</span>
			<button
				type="button"
				className={w.ghost}
				onClick={onOpen}
				aria-label={`Open review ${r.gate_id} ${r.gate_name}`}
			>
				Open
			</button>
		</li>
	);
}

function ReviewDrawer({
	review,
	perms,
	onClose,
	onDone,
}: {
	review: Review;
	perms: Set<string>;
	onClose: () => void;
	onDone: () => void;
}) {
	const [all, setAll] = useState(false);
	const [action, setAction] = useState<
		null | 'accept_advisory' | 'override_business' | 'send_back' | 'retry'
	>(null);
	const [reason, setReason] = useState('');
	const [err, setErr] = useState<string | null>(null);
	const rv = review.review;
	const head = perms.has('fpa:gate:override:business');
	const findings = rv?.findings ?? [];
	const act = async () => {
		if (!action) return;
		setErr(null);
		try {
			await post(`/work/reviews/${review.id}/resolve`, {
				action,
				reason,
				idempotency_key: actionKey('gate'),
			});
			onDone();
		} catch (e) {
			setErr(e instanceof FpaError ? e.message : String(e));
		}
	};
	return (
		<Dialog
			title={`Agent final review · ${review.gate_id}`}
			sub={review.label}
			onClose={onClose}
			side
		>
			<Section title="Version reviewed">
				<p className={s.mono}>
					{review.candidate.kind} {review.candidate.ref} · hash{' '}
					{review.candidate_hash.slice(0, 16)} · route {review.route_key}
				</p>
			</Section>
			{rv ? (
				<>
					<Section title="Result">
						<p>
							<Status value={rv.status} />{' '}
							{rv.next_gate_allowed
								? 'The process moved on.'
								: rv.status === 'PASS'
									? ''
									: 'The gate waits for a person.'}
						</p>
						{review.mode === 'override' && review.requested_by ? (
							<p className={w.small}>
								Reviewed after a business override by{' '}
								{review.requested_by.actor_name ?? review.requested_by.actor_id} — “
								{review.requested_by.reason}”. Business findings below stay on
								record; a hard control can never be overridden.
							</p>
						) : null}
						{rv.summary ? <p className={w.muted}>{rv.summary}</p> : null}
					</Section>
					<Section title="What was checked">
						<ul className={s.evidence}>
							{rv.controls.map((c) => (
								<li key={c.control_id}>
									<Status value={c.status} /> {c.label}
									{c.hard ? ' · hard control' : ''} — {c.detail}
								</li>
							))}
							{!rv.controls.length ? (
								<li>No deterministic control on this gate.</li>
							) : null}
						</ul>
					</Section>
					<Section title={`Findings (${findings.length})`}>
						<ul className={s.evidence}>
							{(all ? findings : findings.slice(0, 3)).map((f, i) => (
								<li key={i}>
									<Status value={f.severity} /> {f.claim}{' '}
									<span className={w.small}>
										· evidence {f.evidence_refs.join(', ')} · item{' '}
										{f.checklist_item}
										{f.recommended_owner_role
											? ` · ${f.recommended_owner_role}`
											: ''}
									</span>
								</li>
							))}
							{!findings.length ? <li>No supported finding.</li> : null}
						</ul>
						{findings.length > 3 ? (
							<button type="button" className={w.ghost} onClick={() => setAll(!all)}>
								{all ? 'Show fewer' : 'Show all evidence'}
							</button>
						) : null}
						{rv.unsupported.length ? (
							<p className={w.small}>
								{rv.unsupported.length} claim(s) without a valid evidence reference
								were kept as notes and not counted.
							</p>
						) : null}
					</Section>
					<Section title="Agent run details">
						<p className={s.mono}>
							policy {review.policy_version} · prompt {review.prompt_version} ·{' '}
							{JSON.stringify(rv.model_trace)}
						</p>
					</Section>
				</>
			) : (
				<p className={w.muted}>
					{review.status === 'unavailable'
						? 'The review agent could not answer; the gate waits and the review is retried. It is never read as a pass.'
						: 'The review is running.'}
				</p>
			)}
			{review.resolutions.length ? (
				<Section title="Decisions on this review">
					<ul className={s.evidence}>
						{review.resolutions.map((x) => (
							<li key={x.id}>
								{x.action.replace(/_/g, ' ')} by {x.actor_name ?? x.actor_id} — “
								{x.reason}”
							</li>
						))}
					</ul>
				</Section>
			) : null}
			<Section title="Next action">
				<div className={w.row}>
					{rv?.status === 'ADVISORY' && head ? (
						<button
							type="button"
							className={w.primary}
							onClick={() => setAction('accept_advisory')}
						>
							Accept findings
						</button>
					) : null}
					{rv?.status === 'BLOCKER' && head ? (
						<button
							type="button"
							className={w.primary}
							disabled={!rv.overridable}
							onClick={() => setAction('override_business')}
							title={
								rv.overridable
									? undefined
									: 'A hard control failed: no one overrides it'
							}
						>
							Override advisory
						</button>
					) : null}
					{rv && rv.status !== 'PASS' ? (
						<button
							type="button"
							className={w.ghost}
							onClick={() => setAction('send_back')}
						>
							Request changes
						</button>
					) : null}
					{review.status === 'unavailable' ? (
						<button
							type="button"
							className={w.ghost}
							onClick={() => setAction('retry')}
						>
							Retry review
						</button>
					) : null}
				</div>
				{rv?.status === 'BLOCKER' && !rv.overridable ? (
					<p className={w.warn}>
						A hard control failed: fix the data and decide again; no one overrides it.
					</p>
				) : null}
			</Section>
			{action ? (
				<>
					<ReasonField value={reason} onChange={setReason} min={15} />
					{err ? <p className={w.error}>{err}</p> : null}
					<button
						type="button"
						className={w.primary}
						disabled={reason.trim().length < 15}
						onClick={act}
					>
						Confirm: {action.replace(/_/g, ' ')}
					</button>
				</>
			) : null}
		</Dialog>
	);
}

function ReopenDialog({
	processId,
	stepKey,
	onClose,
	onDone,
}: {
	processId: string;
	stepKey: string;
	onClose: () => void;
	onDone: () => void;
}) {
	const [reason, setReason] = useState('');
	const [err, setErr] = useState<string | null>(null);
	return (
		<Dialog
			title="Reopen gate"
			sub="The open work is superseded and the gate's work step starts again as a new draft; earlier decisions stay as they are."
			onClose={onClose}
		>
			<ReasonField value={reason} onChange={setReason} min={15} />
			{err ? <p className={w.error}>{err}</p> : null}
			<button
				type="button"
				className={w.primary}
				disabled={reason.trim().length < 15}
				onClick={async () => {
					try {
						await post(`/processes/${processId}/reopen`, {
							step_key: stepKey,
							reason,
							idempotency_key: actionKey('reopen'),
						});
						onDone();
					} catch (e) {
						setErr(e instanceof FpaError ? e.message : String(e));
					}
				}}
			>
				Reopen
			</button>
		</Dialog>
	);
}
