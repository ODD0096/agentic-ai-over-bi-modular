'use client';

/* Step 03 governance in the admin console: the logical agent registry (Admin → Agents), the immutable prompt
   revisions with their review, activation and rollback (Admin → Prompts) and the run manifests with the prompt bundle
   each run was pinned to. Details open as a centered glass pop-up (fpa/ui Dialog), long lists scroll inside their own
   box, status is plain text, and one chip marks the active revision. Every action asks for a reason; the API decides
   who may do it (four-eyes on decision-critical prompts). */

import { Dialog } from '@/components/fpa/ui';
import { useReasonDialog } from '@/components/predict/ReasonDialog';
import { useCallback, useEffect, useState, useSyncExternalStore, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import styles from './admin.module.css';
import { plainError } from '@/lib/failText';

// ----------------------------------------------------------------------------------------------- types

type Layer = {
	layer: number;
	key: string;
	revision_id?: string;
	origin?: string;
	body_sha256?: string;
	name?: string;
};
type Denied = { tool: string; reason: string; allowed?: boolean; category?: string | null };
export type RegistryAgent = {
	id: string;
	name: string;
	business_role: string;
	purpose: string;
	status: 'active' | 'draft' | 'deprecated';
	phase: string;
	aliases: string[];
	module_owner: string;
	runtime_adapter: string | null;
	allowed_origins: string[];
	authority: string[];
	output_schema: string;
	prompt_layers: Layer[];
	capabilities: string[];
	model_profile: string;
	decision_critical: boolean;
	candidate_prompts: string[];
	triggers: string;
	enabled: boolean;
	health: 'ready' | 'not_configured' | 'draft' | 'disabled' | 'deprecated';
	health_reasons: string[];
	effective_bundle_hash: string | null;
	effective_tools: string[];
	runs_30d: number;
	failed_30d: number;
	pinned_30d: number;
	last_run: string | null;
};
type Registry = {
	organisation: string;
	agents: RegistryAgent[];
	catalog_problems: string[];
	policy_version: string;
};
type ModelRun = {
	id: number | string;
	table: string;
	agent_id?: string;
	agent_name?: string;
	logical_agent?: string | null;
	invocation_origin?: string | null;
	prompt_bundle_hash?: string | null;
	pin_label: 'PINNED' | 'LEGACY_UNPINNED';
	subject_type?: string | null;
	subject_id?: string | null;
	status?: string;
	failed?: boolean;
	started_at?: string;
	created_at?: string;
};
type AgentDetail = RegistryAgent & {
	tools_by_origin: Record<string, { allowed: string[]; denied: Denied[] }>;
	bundle: { bundle_hash: string | null; layers: Layer[]; error: string | null };
	eval_cases: { id: string; kind: string; check: string | null }[];
	last_eval: { id: string; passed: boolean; total: number; at: string } | null;
	aliases_resolved: { key: string; kind: string; agent_id: string | null }[];
	runs: ModelRun[];
};
type Revision = {
	id: string;
	prompt_key: string;
	revision: number | null;
	origin: string;
	body_sha256: string;
	parent_revision_id: string | null;
	decision_critical: boolean;
	status: string;
	author_id: string;
	reason: string;
	created_at: string;
	policy_findings: { code: string; reason: string; excerpt: string }[];
	approved_by: string | null;
	activated_by: string | null;
	revoked: boolean;
	body?: string;
};
type History = {
	key: string;
	critical: boolean;
	locked: boolean;
	agents: string[];
	active_revision_id: string | null;
	alias_version: number;
	shipped_sha256: string;
	revisions: Revision[];
	events: {
		id: number;
		action: string;
		revision_id: string | null;
		actor_id: string;
		reason: string;
		at: string;
	}[];
	evals: {
		id: string;
		revision_id: string;
		passed: boolean;
		total: number;
		failures: { case: string; detail: string }[];
	}[];
};

// ----------------------------------------------------------------------------------------------- helpers

export async function api<T>(
	url: string,
	method: 'GET' | 'POST' = 'GET',
	body?: unknown,
): Promise<T> {
	const r = await fetch(url, {
		method,
		cache: 'no-store',
		headers: body ? { 'Content-Type': 'application/json' } : undefined,
		body: body ? JSON.stringify(body) : undefined,
	});
	if (!r.ok) {
		const d = await r.json().catch(() => ({}));
		const det = d.detail;
		throw new Error(
			typeof det === 'string'
				? det
				: det?.message
					? `${det.message}${det.violations ? ' ' + det.violations.map((v: { reason: string }) => v.reason).join('; ') : ''}`
					: `Not done (${r.status})`,
		);
	}
	return r.json();
}

const short = (h: string | null | undefined) => (h ? h.slice(0, 12) : '—');
const when = (iso: string | null | undefined) =>
	iso
		? new Date(iso).toLocaleString('en-GB', {
				day: 'numeric',
				month: 'short',
				hour: '2-digit',
				minute: '2-digit',
			})
		: 'Not yet';
const HEALTH: Record<RegistryAgent['health'], string> = {
	ready: 'Active',
	not_configured: 'Not configured',
	draft: 'Draft profile',
	disabled: 'Switched off',
	deprecated: 'Deprecated',
};
const ORIGIN: Record<string, string> = {
	user_chat_data_turn: 'Chat question about the data',
	user_chat_turn: 'Chat message',
	explicit_owner_request: "Owner's request",
	work_auto_prepare: 'Work auto-preparation',
	post_gate_review: 'After a gate decision',
	widget_action: 'Widget action',
	scheduled_refresh: 'Scheduled refresh',
	background: 'Background',
	data_steward_task: 'Data steward task',
	completed_project_request: 'Completed project',
};
const STATUS: Record<string, string> = {
	draft: 'Draft',
	tested: 'Tested',
	in_review: 'In review',
	approved: 'Approved',
	active: 'Active',
	retired: 'Retired',
};
const MONO = 'font-mono text-[11px] break-all';
/** A pop-up is portalled into <body>, outside the admin shell that defines the --a-* tokens: carry them along. */
const ADMIN_VARS =
	'[--a-sheet:var(--ff-surface-2,var(--ff-surface))] [--a-card:var(--ff-surface)] ' +
	'[--a-card-2:var(--ff-surface-2,var(--ff-surface))] [--a-line:var(--ff-border)] ' +
	'[--a-line-2:var(--ff-border-strong)] [--a-text:var(--ff-fg)] [--a-text-2:var(--ff-fg-2,var(--ff-fg))] ' +
	'[--a-muted:var(--ff-fg-muted)] [--a-faint:var(--ff-fg-faint,var(--ff-fg-muted))] ' +
	'[--a-accent:var(--ff-accent-text)] [--a-green:var(--ff-ok-text)] [--a-red:var(--ff-bad-text)] ' +
	'[--a-input:var(--ff-input)] text-[13px]';
const BOX = 'max-h-[min(46vh,420px)] overflow-auto';

const noop = () => () => {};
/** Above the centered pop-up: the reason dialog renders in a portal of its own. */
export function TopLayer({ children }: { children: ReactNode }) {
	const mounted = useSyncExternalStore(
		noop,
		() => true,
		() => false,
	);
	if (!mounted || !children) return null;
	return createPortal(<div className="relative z-[95]">{children}</div>, document.body);
}

function Tabs<T extends string>({
	value,
	options,
	onChange,
}: {
	value: T;
	options: [T, string][];
	onChange: (v: T) => void;
}) {
	return (
		<div className={`${styles.row} flex-nowrap overflow-x-auto pb-1`} role="tablist">
			{options.map(([v, label]) => (
				<button
					key={v}
					type="button"
					role="tab"
					aria-selected={value === v}
					className={`${value === v ? styles.pillOn : styles.pill} shrink-0`}
					onClick={() => onChange(v)}
				>
					{label}
				</button>
			))}
		</div>
	);
}

function Facts({ rows }: { rows: [string, ReactNode][] }) {
	return (
		<dl className="m-0 grid grid-cols-1 gap-x-4 gap-y-1.5 text-[12.5px] sm:grid-cols-[minmax(0,180px)_minmax(0,1fr)]">
			{rows.map(([k, v]) => (
				<div key={k} className="contents">
					<dt className="text-[var(--a-muted)]">{k}</dt>
					<dd className="m-0 min-w-0 break-words">{v}</dd>
				</div>
			))}
		</dl>
	);
}

// ----------------------------------------------------------------------------------------------- registry

export function AgentRegistry() {
	const [reg, setReg] = useState<Registry | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [open, setOpen] = useState<string | null>(null);
	const load = useCallback(() => {
		api<Registry>('/api/packs/admin/ai/agents')
			.then(setReg)
			.catch((e: Error) => setError(plainError(e)));
	}, []);
	useEffect(load, [load]);
	return (
		<>
			{error && <p className={styles.error}>{error}</p>}
			{!reg && !error && <div className={styles.skeleton} />}
			{reg && reg.catalog_problems.length > 0 && (
				<p className={styles.error}>Registry problems: {reg.catalog_problems.join('; ')}</p>
			)}
			{reg && (
				<section className={styles.panel} aria-label="Agent registry">
					<h2>Agent registry</h2>
					<p className={styles.muted}>
						The accountable agents of {reg.organisation}: what each prepares, from where
						it may be started, the tools it really gets and the prompt bundle new runs
						use. Only the decision preparer, the workflow reviewer and the financial
						analyst are active; the others are draft profiles that never run.
					</p>
					<div className={`${styles.tableWrap} ${BOX}`}>
						<table className={styles.table} data-table="agent_registry">
							<thead>
								<tr>
									<th>Agent</th>
									<th>Business role</th>
									<th>Started from</th>
									<th>May</th>
									<th>Prompt bundle</th>
									<th>Status</th>
									<th>Runs (30 days)</th>
									<th />
								</tr>
							</thead>
							<tbody>
								{reg.agents.map((a) => (
									<tr key={a.id} data-agent={a.id}>
										<td className="min-w-[180px]">
											<b>{a.name}</b>
											<div className={`${styles.muted} ${MONO}`}>{a.id}</div>
										</td>
										<td className={styles.muted}>{a.business_role}</td>
										<td className={styles.muted}>
											{a.allowed_origins
												.map((o) => ORIGIN[o] ?? o)
												.join(', ')}
										</td>
										<td>{a.authority.join(', ')}</td>
										<td className={MONO}>{short(a.effective_bundle_hash)}</td>
										<td>
											{HEALTH[a.health]}
											{a.health_reasons.length > 0 && (
												<div className={styles.muted}>
													{a.health_reasons[0]}
												</div>
											)}
										</td>
										<td>
											{a.runs_30d}
											{a.runs_30d > 0 && (
												<span className={styles.muted}>
													{' '}
													·{' '}
													{a.pinned_30d === 0
														? 'all legacy alias runs, not pinned'
														: `${a.pinned_30d} pinned`}
												</span>
											)}
										</td>
										<td>
											<button
												type="button"
												className={styles.pill}
												onClick={() => setOpen(a.id)}
											>
												Open
											</button>
										</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
				</section>
			)}
			{open && (
				<AgentDialog
					id={open}
					onClose={() => setOpen(null)}
					onChanged={() => {
						load();
					}}
				/>
			)}
		</>
	);
}

function AgentDialog({
	id,
	onClose,
	onChanged,
}: {
	id: string;
	onClose: () => void;
	onChanged: () => void;
}) {
	const [d, setD] = useState<AgentDetail | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [tab, setTab] = useState<'overview' | 'prompts' | 'tools' | 'evals' | 'runs'>('overview');
	const [evalOut, setEvalOut] = useState<{
		results: { id: string; kind: string; pass: boolean; detail?: string }[];
	} | null>(null);
	const [manifest, setManifest] = useState<ModelRun | null>(null);
	const { askReason, reasonDialog } = useReasonDialog();
	const load = useCallback(() => {
		api<AgentDetail>(`/api/packs/admin/ai/agents/${encodeURIComponent(id)}`)
			.then(setD)
			.catch((e: Error) => setError(plainError(e)));
	}, [id]);
	useEffect(load, [load]);
	const toggle = async () => {
		if (!d) return;
		try {
			const reason = await askReason(
				d.enabled ? `Switch ${d.name} off` : `Switch ${d.name} on`,
				{
					confirm: d.enabled ? 'Switch off' : 'Switch on',
					hint: d.enabled
						? 'New runs are refused; work items stay with their owners and gate reviews wait.'
						: undefined,
				},
			);
			await api(`/api/packs/admin/ai/agents/${encodeURIComponent(id)}/switch`, 'POST', {
				enabled: !d.enabled,
				reason,
			});
			load();
			onChanged();
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') setError((e as Error).message);
		}
	};
	const runEvals = async () => {
		setError(null);
		try {
			setEvalOut(
				await api(`/api/packs/admin/ai/agents/${encodeURIComponent(id)}/evaluate`, 'POST'),
			);
			load();
		} catch (e) {
			setError((e as Error).message);
		}
	};
	return (
		<Dialog
			side
			title={d?.name ?? 'Agent'}
			sub={d ? `${d.id} · ${HEALTH[d.health]}` : undefined}
			onClose={onClose}
		>
			<div className={`${ADMIN_VARS} flex min-w-0 flex-col gap-3`}>
				{error && <p className={styles.error}>{error}</p>}
				{!d && !error && <div className={styles.skeleton} />}
				{d && (
					<>
						<Tabs
							value={tab}
							onChange={setTab}
							options={[
								['overview', 'Overview'],
								['prompts', 'Prompts'],
								['tools', 'Tools & policies'],
								['evals', 'Evaluations'],
								['runs', 'Runs'],
							]}
						/>
						{tab === 'overview' && (
							<>
								<p className="m-0 text-[13px] leading-relaxed">{d.purpose}</p>
								<Facts
									rows={[
										['Business role', d.business_role],
										[
											'Started from',
											d.allowed_origins.map((o) => ORIGIN[o] ?? o).join(', '),
										],
										[
											'May',
											`${d.authority.join(' and ')} — never approve, publish or change a figure`,
										],
										[
											'Runs in',
											d.runtime_adapter ??
												'No runtime yet (profile and evaluations only)',
										],
										[
											'Output',
											<span key="o" className={MONO}>
												{d.output_schema}
											</span>,
										],
										['Model profile', d.model_profile],
										[
											'Decision-critical',
											d.decision_critical
												? 'Yes: four-eyes on its prompts, no fallback when its prompt cannot be resolved'
												: 'No',
										],
										[
											'Legacy keys',
											d.aliases.length ? (
												<span key="a" className={MONO}>
													{d.aliases.join(', ')}
												</span>
											) : (
												'—'
											),
										],
										[
											'Status',
											`${HEALTH[d.health]}${d.health_reasons.length ? ': ' + d.health_reasons.join('; ') : ''}`,
										],
									]}
								/>
								<div className={styles.row}>
									<button
										type="button"
										className={styles.pill}
										onClick={() => void toggle()}
									>
										{d.enabled
											? 'Switch off for the organisation'
											: 'Switch on'}
									</button>
								</div>
							</>
						)}
						{tab === 'prompts' && (
							<>
								<p className={styles.muted}>
									The effective bundle new runs get, in its fixed order. Runs keep
									the bundle they were pinned to.
								</p>
								{d.bundle.error ? (
									<p className={styles.error}>{d.bundle.error}</p>
								) : (
									<p className="m-0 text-[12.5px]">
										Bundle <span className={MONO}>{d.bundle.bundle_hash}</span>
									</p>
								)}
								<div className={`${styles.tableWrap} ${BOX}`}>
									<table className={styles.table}>
										<thead>
											<tr>
												<th>Layer</th>
												<th>Prompt</th>
												<th>Revision</th>
												<th>Body hash</th>
											</tr>
										</thead>
										<tbody>
											{d.bundle.layers.map((l) => (
												<tr key={`${l.layer}-${l.key}`}>
													<td>
														{l.layer} · {l.name}
													</td>
													<td className={MONO}>{l.key}</td>
													<td>
														{l.origin === 'shipped' ? (
															'Shipped'
														) : (
															<span className={styles.tag}>
																Active · {l.revision_id}
															</span>
														)}
													</td>
													<td className={MONO}>{short(l.body_sha256)}</td>
												</tr>
											))}
										</tbody>
									</table>
								</div>
								{d.candidate_prompts.length > 0 && (
									<p className={styles.muted}>
										Shipped, not in the runtime bundle until reviewed:{' '}
										{d.candidate_prompts.join(', ')}
									</p>
								)}
							</>
						)}
						{tab === 'tools' && (
							<div className={`${BOX} flex flex-col gap-3`}>
								<p className={styles.muted}>
									A tool runs only when it is declared by the agent, served by a
									deployed handler, permitted from the origin and within the
									person&apos;s scope. A chat question about the data is the only
									origin that can reach SQL.
								</p>
								{Object.entries(d.tools_by_origin).map(([origin, t]) => (
									<div key={origin} className="flex flex-col gap-1">
										<b className="text-[12.5px]">{ORIGIN[origin] ?? origin}</b>
										<span className="text-[12.5px]">
											{t.allowed.length ? (
												<span className={MONO}>{t.allowed.join(', ')}</span>
											) : (
												<span className={styles.muted}>No tool</span>
											)}
										</span>
										{t.denied.length > 0 && (
											<details className={styles.muted}>
												<summary>{t.denied.length} refused</summary>
												<ul className="m-0 pl-4">
													{t.denied.map((x) => (
														<li key={x.tool}>
															<span className={MONO}>{x.tool}</span>:{' '}
															{x.reason}
														</li>
													))}
												</ul>
											</details>
										)}
									</div>
								))}
							</div>
						)}
						{tab === 'evals' && (
							<>
								<div className={`${styles.row} justify-between`}>
									<span className={styles.muted}>
										{d.last_eval
											? `Last run ${when(d.last_eval.at)}: ${d.last_eval.passed ? 'passed' : 'failed'} (${d.last_eval.total} cases)`
											: 'Not run yet'}
									</span>
									<button
										type="button"
										className={styles.primaryBtn}
										onClick={() => void runEvals()}
									>
										Run the evaluations
									</button>
								</div>
								<ul className={`${styles.feed} ${BOX}`}>
									{(
										evalOut?.results ??
										d.eval_cases.map((c) => ({ ...c, pass: undefined }))
									).map((c) => (
										<li key={c.id} className={styles.feedItem}>
											<span>
												<b>{c.id}</b>{' '}
												<span className={styles.muted}>· {c.kind}</span>
												{'pass' in c && c.pass !== undefined && (
													<span
														className={c.pass ? styles.up : styles.down}
													>
														{' '}
														· {c.pass ? 'passed' : 'failed'}
													</span>
												)}
											</span>
											{'check' in c && c.check && (
												<span className={styles.muted}>{c.check}</span>
											)}
											{'detail' in c && c.detail && (
												<span className={styles.muted}>{c.detail}</span>
											)}
										</li>
									))}
								</ul>
							</>
						)}
						{tab === 'runs' && <RunList runs={d.runs} onOpen={setManifest} />}
					</>
				)}
			</div>
			{manifest && <ManifestDialog run={manifest} onClose={() => setManifest(null)} />}
			<TopLayer>{reasonDialog}</TopLayer>
		</Dialog>
	);
}

// ----------------------------------------------------------------------------------------------- runs

export function RunList({ runs, onOpen }: { runs: ModelRun[]; onOpen: (r: ModelRun) => void }) {
	if (!runs.length) return <p className={styles.muted}>No run yet.</p>;
	return (
		<div className={`${styles.tableWrap} ${BOX}`}>
			<table className={styles.table} data-table="ai_agent_run">
				<thead>
					<tr>
						<th>When</th>
						<th>Agent</th>
						<th>Origin</th>
						<th>Prompt bundle</th>
						<th />
					</tr>
				</thead>
				<tbody>
					{runs.map((r) => (
						<tr key={`${r.table}-${r.id}`} data-table={r.table} data-id={r.id}>
							<td className={styles.muted}>{when(r.started_at ?? r.created_at)}</td>
							<td>
								{r.agent_name ?? r.logical_agent ?? r.agent_id}
								{r.failed && <span className={styles.down}> · failed</span>}
							</td>
							<td className={styles.muted}>
								{r.invocation_origin
									? (ORIGIN[r.invocation_origin] ?? r.invocation_origin)
									: '—'}
							</td>
							<td>
								{r.pin_label === 'PINNED' ? (
									<span className={MONO}>{short(r.prompt_bundle_hash)}</span>
								) : (
									<span className={styles.muted}>Legacy run, not pinned</span>
								)}
							</td>
							<td>
								<button
									type="button"
									className={styles.pill}
									onClick={() => onOpen(r)}
								>
									Manifest
								</button>
							</td>
						</tr>
					))}
				</tbody>
			</table>
		</div>
	);
}

function ManifestDialog({ run, onClose }: { run: ModelRun; onClose: () => void }) {
	const [m, setM] = useState<{
		pin: { bundle_hash?: string | null; revisions?: Layer[] | null } | null;
		pin_label: string;
		note: string | null;
		run: Record<string, unknown>;
	} | null>(null);
	const [error, setError] = useState<string | null>(null);
	useEffect(() => {
		api<typeof m>(`/api/packs/admin/ai/runs/${run.table}/${encodeURIComponent(String(run.id))}`)
			.then(setM)
			.catch((e: Error) => setError(plainError(e)));
	}, [run]);
	return (
		<Dialog title="Run manifest" sub={`${run.table} · ${run.id}`} onClose={onClose}>
			<div className={`${ADMIN_VARS} flex min-w-0 flex-col gap-3`}>
				{error && <p className={styles.error}>{error}</p>}
				{m && (
					<>
						{m.note ? (
							<p className={styles.muted}>{m.note}</p>
						) : (
							<p className="m-0 text-[12.5px]">
								Pinned bundle <span className={MONO}>{m.pin?.bundle_hash}</span>
							</p>
						)}
						{(m.pin?.revisions ?? []).length > 0 && (
							<div className={`${styles.tableWrap} ${BOX}`}>
								<table className={styles.table}>
									<thead>
										<tr>
											<th>Layer</th>
											<th>Prompt</th>
											<th>Revision</th>
											<th>Body hash</th>
										</tr>
									</thead>
									<tbody>
										{(m.pin?.revisions ?? []).map((l) => (
											<tr key={`${l.layer}-${l.key}`}>
												<td>{l.layer}</td>
												<td className={MONO}>{l.key}</td>
												<td className={MONO}>{l.revision_id}</td>
												<td className={MONO}>{short(l.body_sha256)}</td>
											</tr>
										))}
									</tbody>
								</table>
							</div>
						)}
						<Facts
							rows={Object.entries(m.run)
								.filter(
									([k]) =>
										!['prompt_pin', 'prompt_revisions', 'steps'].includes(k),
								)
								.map(([k, v]) => [
									k.replace(/_/g, ' '),
									<span key={k} className={MONO}>
										{String(v ?? '—')}
									</span>,
								])}
						/>
					</>
				)}
			</div>
		</Dialog>
	);
}

/** The latest runs with their pin, for Admin → Agents (references and hashes only). */
export function PinnedRuns() {
	const [runs, setRuns] = useState<ModelRun[] | null>(null);
	const [work, setWork] = useState<ModelRun[]>([]);
	const [open, setOpen] = useState<ModelRun | null>(null);
	const [error, setError] = useState<string | null>(null);
	useEffect(() => {
		api<{ runs: ModelRun[]; work_runs: ModelRun[] }>('/api/packs/admin/ai/runs?limit=40')
			.then((r) => {
				setRuns(r.runs);
				setWork(r.work_runs);
			})
			.catch((e: Error) => setError(plainError(e)));
	}, []);
	return (
		<section className={styles.panel} aria-label="Runs and their prompt bundles">
			<h2>Runs and their prompt bundles</h2>
			<p className={styles.muted}>
				Every governed run records the exact prompt bundle it used. Runs from before pinning
				say so: their prompt version is not reproducible.
			</p>
			{error && <p className={styles.error}>{error}</p>}
			{runs && <RunList runs={[...work, ...runs]} onOpen={setOpen} />}
			{open && <ManifestDialog run={open} onClose={() => setOpen(null)} />}
		</section>
	);
}

// ----------------------------------------------------------------------------------------------- prompt revisions

const ACTIONS: Record<string, [string, string][]> = {
	draft: [['evaluate', 'Run tests']],
	tested: [['submit', 'Submit for review']],
	in_review: [['approve', 'Approve']],
	approved: [
		['activate', 'Activate'],
		['retire', 'Retire'],
	],
	active: [['retire', 'Retire']],
};

export function PromptRevisions({
	promptKey,
	shipped,
	current,
	legacy = null,
	onRevertLegacy,
	onClose,
	onChanged,
}: {
	promptKey: string;
	shipped: string;
	current: string;
	/** a legacy one-step override row (org_prompt_override) of this prompt, if any */
	legacy?: { version: number; reason: string | null } | null;
	onRevertLegacy?: () => void;
	onClose: () => void;
	onChanged: () => void;
}) {
	const [h, setH] = useState<History | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [note, setNote] = useState<string | null>(null);
	const [tab, setTab] = useState<'revisions' | 'draft' | 'history' | 'shipped'>('revisions');
	const [text, setText] = useState(current);
	const [diff, setDiff] = useState<{
		revision_id: string;
		against: string;
		diff: string[];
	} | null>(null);
	const { askReason, reasonDialog } = useReasonDialog();
	const base = `/api/packs/admin/ai/prompts/${promptKey}`;
	const load = useCallback(() => {
		api<History>(`${base}/revisions`)
			.then(setH)
			.catch((e: Error) => setError(plainError(e)));
	}, [base]);
	useEffect(load, [load]);
	const act = async (rid: string, action: string, title: string) => {
		setError(null);
		setNote(null);
		try {
			if (action === 'evaluate') {
				const out = await api<{
					eval_run: {
						passed: boolean;
						total: number;
						failures: { case: string; detail: string }[];
					};
				}>(`/api/packs/admin/ai/revisions/${rid}/evaluate`, 'POST');
				setNote(
					out.eval_run.passed
						? `Tests passed (${out.eval_run.total} checks): the revision is tested.`
						: `Tests failed: ${out.eval_run.failures.map((f) => `${f.case} ${f.detail}`).join('; ')}`,
				);
			} else {
				const revoke = action === 'revoke';
				const reason = await askReason(`${title} · ${rid}`, {
					confirm: title,
					hint:
						action === 'activate'
							? 'New runs use it; runs already pinned keep their revision.'
							: revoke
								? 'Runs pinned to it are re-pinned before they call the model.'
								: undefined,
				});
				await api(
					`/api/packs/admin/ai/revisions/${rid}/${revoke ? 'retire' : action}`,
					'POST',
					{
						reason,
						revoke,
						...(action === 'activate'
							? { expected_current: h?.active_revision_id ?? null }
							: {}),
					},
				);
			}
			load();
			onChanged();
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') setError((e as Error).message);
		}
	};
	const saveDraft = async () => {
		setError(null);
		try {
			const reason = await askReason(`New draft of ${promptKey}`, { confirm: 'Save draft' });
			await api(`${base}/revisions`, 'POST', {
				body: text,
				reason,
				parent_revision_id: h?.active_revision_id ?? null,
			});
			setTab('revisions');
			load();
			onChanged();
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') setError((e as Error).message);
		}
	};
	const rollback = async () => {
		setError(null);
		try {
			const reason = await askReason(`Roll back ${promptKey}`, {
				confirm: 'Roll back',
				hint: 'The previously active approved revision (or the shipped prompt) is used for new runs.',
			});
			await api(`${base}/rollback`, 'POST', {
				reason,
				expected_current: h?.active_revision_id ?? null,
			});
			load();
			onChanged();
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') setError((e as Error).message);
		}
	};
	const showDiff = async (rid: string) => {
		try {
			setDiff(await api(`/api/packs/admin/ai/revisions/${rid}/diff`));
		} catch (e) {
			setError((e as Error).message);
		}
	};
	return (
		<Dialog
			side
			title={promptKey}
			sub={
				h
					? `${h.critical ? 'Decision-critical: the author cannot approve or activate it' : 'One administrator may approve it'} · used by ${h.agents.join(', ') || 'no logical agent'}`
					: undefined
			}
			onClose={onClose}
		>
			<div className={`${ADMIN_VARS} flex min-w-0 flex-col gap-3`}>
				{error && <p className={styles.error}>{error}</p>}
				{note && <p className={styles.muted}>{note}</p>}
				{!h && !error && <div className={styles.skeleton} />}
				{h && h.locked && (
					<p className={styles.muted}>
						The platform security policy is locked: it is always the first layer of
						every agent&apos;s prompt and no organisation can change it.
					</p>
				)}
				{h && (
					<>
						<Tabs
							value={tab}
							onChange={setTab}
							options={[
								['revisions', `Revisions (${h.revisions.length})`],
								...(h.locked
									? []
									: ([['draft', 'New draft']] as ['draft', string][])),
								['history', 'History'],
								['shipped', 'Shipped text'],
							]}
						/>
						{tab === 'revisions' && (
							<>
								{legacy && (
									<div className={`${styles.row} justify-between`}>
										<span className={styles.muted}>
											{h.critical
												? `A legacy override (v${legacy.version}) exists but Work never ran it. Import it as a draft (Legacy overrides) to review it.`
												: `A legacy override (v${legacy.version}) is in use until a reviewed revision is activated.`}
										</span>
										{onRevertLegacy && (
											<button
												type="button"
												className={styles.pill}
												onClick={onRevertLegacy}
											>
												Remove the legacy override
											</button>
										)}
									</div>
								)}
								<div className={`${styles.row} justify-between`}>
									<span className="text-[12.5px]">
										In use for new runs:{' '}
										{h.active_revision_id ? (
											<span className={styles.tag}>
												Active · {h.active_revision_id}
											</span>
										) : (
											<>
												the shipped prompt{' '}
												<span className={MONO}>
													{short(h.shipped_sha256)}
												</span>
											</>
										)}
									</span>
									{h.active_revision_id && (
										<button
											type="button"
											className={styles.pill}
											onClick={() => void rollback()}
										>
											Roll back
										</button>
									)}
								</div>
								{h.revisions.length === 0 && (
									<p className={styles.muted}>
										No revision yet. Write a new draft; it is tested, reviewed
										and approved before it is used.
									</p>
								)}
								<ul className={`${styles.feed} ${BOX}`}>
									{h.revisions.map((r) => (
										<li
											key={r.id}
											className={styles.feedItem}
											data-revision={r.id}
										>
											<div className={`${styles.row} justify-between`}>
												<span>
													<b>v{r.revision}</b> ·{' '}
													{STATUS[r.status] ?? r.status}
													{r.revoked && (
														<span className={styles.down}>
															{' '}
															· revoked
														</span>
													)}
													{r.origin === 'legacy_import' && (
														<span className={styles.muted}>
															{' '}
															· imported legacy override
														</span>
													)}
												</span>
												<span className={`${styles.muted} ${MONO}`}>
													{r.id} · {short(r.body_sha256)}
												</span>
											</div>
											<span className={styles.muted}>
												By {r.author_id}
												{r.approved_by
													? ` · approved by ${r.approved_by}`
													: ''}
												{r.activated_by
													? ` · activated by ${r.activated_by}`
													: ''}{' '}
												· “{r.reason}”
											</span>
											{r.policy_findings.length > 0 && (
												<span className={styles.down}>
													Conflicts with the locked policy:{' '}
													{r.policy_findings
														.map((f) => f.reason)
														.join('; ')}
												</span>
											)}
											<div className={styles.row}>
												<button
													type="button"
													className={styles.pill}
													onClick={() => void showDiff(r.id)}
												>
													Diff
												</button>
												{(ACTIONS[r.status] ?? []).map(([a, label]) => (
													<button
														key={a}
														type="button"
														className={
															a === 'activate' || a === 'approve'
																? styles.primaryBtn
																: styles.pill
														}
														onClick={() => void act(r.id, a, label)}
													>
														{label}
													</button>
												))}
												{r.status !== 'retired' && r.status !== 'draft' && (
													<button
														type="button"
														className={styles.pill}
														onClick={() =>
															void act(
																r.id,
																'revoke',
																'Revoke for safety',
															)
														}
													>
														Revoke
													</button>
												)}
											</div>
										</li>
									))}
								</ul>
								{diff && (
									<div className="flex flex-col gap-1">
										<div className={`${styles.row} justify-between`}>
											<b className="text-[12.5px]">
												{diff.revision_id} against {diff.against}
											</b>
											<button
												type="button"
												className={styles.pill}
												onClick={() => setDiff(null)}
											>
												Hide diff
											</button>
										</div>
										<pre
											className={`${styles.quote} ${BOX} m-0 whitespace-pre-wrap`}
											aria-label="Diff"
										>
											{diff.diff.length === 0
												? 'No difference.'
												: diff.diff.map((l, i) => (
														<span
															key={i}
															className={`block ${l.startsWith('+') && !l.startsWith('+++') ? 'text-[var(--a-green)]' : l.startsWith('-') && !l.startsWith('---') ? 'text-[var(--a-red)]' : ''}`}
														>
															{l}
														</span>
													))}
										</pre>
									</div>
								)}
							</>
						)}
						{tab === 'draft' && (
							<>
								<p className={styles.muted}>
									A draft has no effect until it is tested, reviewed, approved and
									activated. Text that tells the model to skip checks, approve,
									run SQL, read another organisation or invent figures is refused.
								</p>
								<textarea
									className={styles.textarea}
									rows={14}
									value={text}
									onChange={(e) => setText(e.target.value)}
									aria-label="Draft prompt text"
								/>
								<div className={`${styles.row} justify-end`}>
									<button
										type="button"
										className={styles.primaryBtn}
										disabled={text.trim().length < 20}
										onClick={() => void saveDraft()}
									>
										Save draft
									</button>
								</div>
							</>
						)}
						{tab === 'history' && (
							<ul className={`${styles.feed} ${BOX}`}>
								{h.events.length === 0 && (
									<li className={styles.muted}>Nothing changed yet.</li>
								)}
								{h.events.map((e) => (
									<li key={e.id} className={styles.feedItem}>
										<span>
											<b>{e.action.replace(/_/g, ' ')}</b>
											{e.revision_id && (
												<span className={MONO}> {e.revision_id}</span>
											)}{' '}
											· {e.actor_id}
										</span>
										<span className={styles.muted}>
											{when(e.at)} · “{e.reason}”
										</span>
									</li>
								))}
							</ul>
						)}
						{tab === 'shipped' && (
							<pre className={`${styles.quote} ${BOX}`}>{shipped}</pre>
						)}
					</>
				)}
			</div>
			<TopLayer>{reasonDialog}</TopLayer>
		</Dialog>
	);
}

/** Snapshot the organisation's legacy prompt overrides into draft revisions (a dry run first). */
export function MigrateOverrides({ onDone }: { onDone: () => void }) {
	const [rep, setRep] = useState<{
		dry_run: boolean;
		overrides_read: number;
		imported: { key: string; critical: boolean; revision_id: string | null }[];
		skipped: { key: string; why: string }[];
		note: string;
	} | null>(null);
	const [error, setError] = useState<string | null>(null);
	const { askReason, reasonDialog } = useReasonDialog();
	const run = async (dry: boolean) => {
		setError(null);
		try {
			const reason = dry
				? 'Preview of the legacy override snapshot'
				: await askReason('Import the legacy overrides as drafts', { confirm: 'Import' });
			setRep(
				await api('/api/packs/admin/ai/prompts-migrate', 'POST', { dry_run: dry, reason }),
			);
			if (!dry) onDone();
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') setError((e as Error).message);
		}
	};
	return (
		<>
			<button type="button" className={styles.pill} onClick={() => void run(true)}>
				Legacy overrides
			</button>
			{error && <p className={styles.error}>{error}</p>}
			{rep && (
				<Dialog
					title="Legacy prompt overrides"
					sub={rep.dry_run ? 'Preview: nothing imported yet' : 'Imported as drafts'}
					onClose={() => setRep(null)}
				>
					<div className={`${ADMIN_VARS} flex min-w-0 flex-col gap-3`}>
						<p className={styles.muted}>{rep.note}</p>
						<p className="m-0 text-[12.5px]">
							{rep.overrides_read} override{rep.overrides_read === 1 ? '' : 's'} read
							· {rep.imported.length} to import · {rep.skipped.length} skipped
						</p>
						<ul className={`${styles.feed} ${BOX}`}>
							{rep.imported.map((i) => (
								<li key={i.key} className={styles.feedItem}>
									<span>
										<span className={MONO}>{i.key}</span>
										{i.critical ? ' · decision-critical' : ''}
									</span>
									{i.revision_id && (
										<span className={styles.muted}>Draft {i.revision_id}</span>
									)}
								</li>
							))}
							{rep.skipped.map((s) => (
								<li key={`s-${s.key}`} className={styles.feedItem}>
									<span className={MONO}>{s.key}</span>
									<span className={styles.muted}>{s.why}</span>
								</li>
							))}
						</ul>
						{rep.dry_run && rep.imported.length > 0 && (
							<div className={`${styles.row} justify-end`}>
								<button
									type="button"
									className={styles.primaryBtn}
									onClick={() => void run(false)}
								>
									Import as drafts
								</button>
							</div>
						)}
					</div>
					<TopLayer>{reasonDialog}</TopLayer>
				</Dialog>
			)}
		</>
	);
}
