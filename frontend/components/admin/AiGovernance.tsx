'use client';

/* Admin → AI governance (screen audit 20 Nov 2026, priority 6): the inventory of every agent, tool and prompt with its
   owner, risk class, mode, intended use, human validation step and inherited permissions; a kill switch per agent and
   one "stop all AI", both enforced by the AI gate before every model call; the searchable log of agent runs
   (ai_agent_run) with tools, grounding and the person's verdict; the data-use statement (only what the configuration
   proves, else "unknown") and, per agent, what it can do and its limits (AI literacy). Every change asks for a reason
   and is audited. */

import { PageHeader } from '@/components/work/ui';
import { useReasonDialog } from '@/components/predict/ReasonDialog';
import { useCallback, useEffect, useState } from 'react';
import styles from './admin.module.css';
import { plainError } from '@/lib/failText';

type Agent = {
	id: string;
	name: string;
	person: string | null;
	kind: string;
	status: string;
	mode: string;
	intended_use: string;
	owner: string | null;
	owner_id: string | null;
	owner_note: string | null;
	risk_class: string;
	risk_basis: string;
	human_validation: string;
	inherits: string;
	off: boolean;
	off_reason: string | null;
	capabilities: string[];
	limits: string[];
	runs_30d: number;
	failed_30d: number;
	tokens_30d: number | null;
	cost_30d_usd: number | null;
	cost_basis: string;
};
type Hub = {
	organisation: string;
	stop_all: { off: boolean; reason: string | null; by: string | null; at: string | null };
	agents: Agent[];
	tools: {
		id: string;
		name: string;
		enabled: boolean;
		description: string | null;
		mode: string;
		owner: string | null;
		risk_class: string | null;
	}[];
	prompts: {
		key: string;
		name: string;
		source: string;
		in_use: boolean;
		used_by: string[];
		critical?: boolean;
		owner: string | null;
		risk_class: string | null;
	}[];
	people: { user_id: string; name: string }[];
	data_use: { topic: string; statement: string }[];
	risk_classes: string[];
};
type Run = {
	id: number;
	agent_id: string;
	agent: string;
	who: string;
	subject: string;
	model: string | null;
	tokens: number;
	tokens_estimated: boolean;
	outcome: string;
	at: string;
	tools: string[] | null;
	grounding: { state: string; label: string; figures?: string[] };
	verdict: { thumb: string | null; comment: string | null } | null;
	triage: { status: string; note: string | null } | null;
};

const when = (iso: string) =>
	new Date(iso).toLocaleString('en-GB', {
		day: 'numeric',
		month: 'short',
		hour: '2-digit',
		minute: '2-digit',
	});

async function send(url: string, body: unknown): Promise<void> {
	const r = await fetch(url, {
		method: 'PUT',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify(body),
	});
	if (!r.ok)
		throw new Error((await r.json().catch(() => ({}))).detail ?? `Not saved (${r.status})`);
}

type Tab = 'inventory' | 'runs' | 'literacy' | 'data';

export function AiGovernance() {
	const [hub, setHub] = useState<Hub | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [tab, setTab] = useState<Tab>('inventory');
	const { askReason, reasonDialog } = useReasonDialog();
	const load = useCallback(() => {
		fetch('/api/packs/admin/ai-hub', { cache: 'no-store' })
			.then(async (r) =>
				r.ok
					? r.json()
					: Promise.reject(
							new Error((await r.json().catch(() => ({}))).detail ?? 'Not available'),
						),
			)
			.then(setHub)
			.catch((e: Error) => setError(plainError(e)));
	}, []);
	useEffect(load, [load]);
	const act = async (title: string, url: string, body: Record<string, unknown>) => {
		setError(null);
		try {
			const reason = await askReason(title, { confirm: 'Save' });
			await send(url, { ...body, reason });
			load();
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') setError((e as Error).message);
		}
	};
	return (
		<div className={styles.page}>
			<PageHeader
				title="AI governance"
				sub="Every agent, tool and prompt that works on your organisation's data: who owns it, what it may do, who checks its work, and the switches that stop it."
				actions={
					hub ? (
						<button
							type="button"
							className={hub.stop_all.off ? styles.primaryBtn : styles.pill}
							onClick={() =>
								void act(
									hub.stop_all.off
										? 'Restart all AI'
										: 'Stop all AI for the organisation',
									'/api/packs/admin/ai-hub/stop',
									{ off: !hub.stop_all.off },
								)
							}
						>
							{hub.stop_all.off ? 'Restart all AI' : 'Stop all AI'}
						</button>
					) : null
				}
			/>
			{hub?.stop_all.off && (
				<p className={styles.error} role="status">
					All AI is stopped
					{hub.stop_all.by ? ` by ${hub.stop_all.by}` : ''}
					{hub.stop_all.at ? ` on ${when(hub.stop_all.at)}` : ''}: {hub.stop_all.reason}.
					Every model call is refused until it is restarted.
				</p>
			)}
			{error && <p className={styles.error}>{error}</p>}
			{!hub && !error && <div className={styles.skeleton} />}
			<div className={styles.row} role="tablist" aria-label="AI governance">
				{(
					[
						['inventory', 'Inventory'],
						['runs', 'Run log'],
						['literacy', 'Capabilities and limits'],
						['data', 'Data use'],
					] as const
				).map(([k, label]) => (
					<button
						key={k}
						type="button"
						role="tab"
						aria-selected={tab === k}
						className={tab === k ? styles.pillOn : styles.pill}
						onClick={() => setTab(k)}
					>
						{label}
					</button>
				))}
			</div>
			{hub && tab === 'inventory' && <Inventory hub={hub} act={act} />}
			{hub && tab === 'runs' && <RunLog hub={hub} />}
			{hub && tab === 'literacy' && (
				<div className={styles.tableWrap}>
					<table className={styles.table}>
						<thead>
							<tr>
								<th>Agent</th>
								<th>What it can do</th>
								<th>Its limits</th>
							</tr>
						</thead>
						<tbody>
							{hub.agents.map((a) => (
								<tr key={a.id}>
									<td>
										<b>{a.person ?? a.name}</b>
										{a.person ? (
											<span className={styles.muted}> · {a.name}</span>
										) : null}
										<br />
										<span className={styles.muted}>{a.intended_use}</span>
									</td>
									<td>
										{a.capabilities.length ? (
											<ul className={styles.list}>
												{a.capabilities.map((c) => (
													<li key={c}>{c}</li>
												))}
											</ul>
										) : (
											<span className={styles.muted}>
												Answers and calls its team
											</span>
										)}
									</td>
									<td>
										<ul className={styles.list}>
											{a.limits.map((l) => (
												<li key={l}>{l}</li>
											))}
										</ul>
									</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
			)}
			{hub && tab === 'data' && (
				<section className={styles.panel} aria-label="Data use">
					<p className={styles.muted}>
						Only what the platform&apos;s code and configuration prove. Anything it
						cannot prove says unknown.
					</p>
					<ul className={styles.list}>
						{hub.data_use.map((d) => (
							<li key={d.topic}>
								<b>{d.topic}</b> {d.statement}
							</li>
						))}
					</ul>
				</section>
			)}
			{reasonDialog}
		</div>
	);
}

function Inventory({
	hub,
	act,
}: {
	hub: Hub;
	act: (title: string, url: string, body: Record<string, unknown>) => Promise<void>;
}) {
	const [q, setQ] = useState('');
	const match = (s: string) => s.toLowerCase().includes(q.toLowerCase());
	const meta = (id: string, title: string, owner: string | null, risk: string | null) => (
		<span className={styles.row}>
			<select
				className={styles.select}
				aria-label={`Owner of ${title}`}
				value={owner ?? ''}
				onChange={(e) =>
					void act(
						`Name the owner of ${title}`,
						`/api/packs/admin/ai-hub/items/${encodeURIComponent(id)}`,
						{
							owner_id: e.target.value || null,
							risk_class: risk,
						},
					)
				}
			>
				<option value="">Not named</option>
				{hub.people.map((p) => (
					<option key={p.user_id} value={p.user_id}>
						{p.name}
					</option>
				))}
			</select>
			<select
				className={styles.select}
				aria-label={`Risk class of ${title}`}
				value={risk ?? ''}
				onChange={(e) =>
					void act(
						`Set the risk class of ${title}`,
						`/api/packs/admin/ai-hub/items/${encodeURIComponent(id)}`,
						{
							owner_id: owner,
							risk_class: e.target.value || null,
						},
					)
				}
			>
				<option value="">Derived</option>
				{hub.risk_classes.map((r) => (
					<option key={r} value={r}>
						{r}
					</option>
				))}
			</select>
		</span>
	);
	return (
		<>
			<input
				className={styles.select}
				placeholder="Search agents, tools and prompts"
				aria-label="Search the inventory"
				value={q}
				onChange={(e) => setQ(e.target.value)}
			/>
			<section className={styles.panel} aria-label="Agents">
				<h2>Agents ({hub.agents.length})</h2>
				<div className={styles.tableWrap}>
					<table className={styles.table} data-table="ai_agent_run">
						<thead>
							<tr>
								<th>Agent</th>
								<th>Mode · risk</th>
								<th>Human validation · inherited permissions</th>
								<th>Owner · risk class</th>
								<th>Runs (30 days)</th>
								<th>Switch</th>
							</tr>
						</thead>
						<tbody>
							{hub.agents
								.filter((a) =>
									match(`${a.name} ${a.person ?? ''} ${a.intended_use}`),
								)
								.map((a) => (
									<tr key={a.id} data-agent={a.id}>
										<td>
											<b>{a.person ?? a.name}</b>
											{a.person ? (
												<span className={styles.muted}> · {a.name}</span>
											) : null}
											<br />
											<span className={styles.muted}>
												{a.kind} · {a.status}. {a.intended_use}
											</span>
										</td>
										<td>
											<span className={styles.tag}>{a.mode}</span>{' '}
											<span title={a.risk_basis}>{a.risk_class} ⓘ</span>
										</td>
										<td>
											<span className={styles.muted}>
												{a.human_validation}
											</span>
											<br />
											<span className={styles.muted}>{a.inherits}</span>
										</td>
										<td>
											{meta(
												a.id,
												a.name,
												a.owner_id,
												a.risk_basis.startsWith('Set')
													? a.risk_class
													: null,
											)}
											{!a.owner_id && a.owner_note ? (
												<span className={styles.muted}>{a.owner_note}</span>
											) : null}
										</td>
										<td title={a.cost_basis}>
											{a.runs_30d}
											{a.failed_30d ? ` · ${a.failed_30d} failed` : ''}
										</td>
										<td>
											<button
												type="button"
												className={a.off ? styles.pill : styles.pillOn}
												aria-pressed={!a.off}
												title={a.off ? `Off: ${a.off_reason ?? ''}` : 'On'}
												onClick={() =>
													void act(
														`${a.off ? 'Switch on' : 'Switch off'} ${a.person ?? a.name}`,
														`/api/packs/admin/ai-hub/agents/${encodeURIComponent(a.id)}/switch`,
														{ off: !a.off },
													)
												}
											>
												{a.off ? 'Off' : 'On'}
											</button>
										</td>
									</tr>
								))}
						</tbody>
					</table>
				</div>
			</section>
			<section className={styles.panel} aria-label="Tools">
				<h2>Tools ({hub.tools.length})</h2>
				<div className={styles.tableWrap}>
					<table className={styles.table}>
						<thead>
							<tr>
								<th>Tool</th>
								<th>Mode</th>
								<th>State</th>
								<th>Owner · risk class</th>
							</tr>
						</thead>
						<tbody>
							{hub.tools
								.filter((t) => match(`${t.name} ${t.description ?? ''}`))
								.map((t) => (
									<tr key={t.id}>
										<td>
											<b>{t.name}</b>
											<br />
											<span className={styles.muted}>{t.description}</span>
										</td>
										<td>
											<span className={styles.tag}>{t.mode}</span>
										</td>
										<td>{t.enabled ? 'On' : 'Off'} (Admin → Tools)</td>
										<td>{meta(`tool:${t.id}`, t.name, null, t.risk_class)}</td>
									</tr>
								))}
						</tbody>
					</table>
				</div>
			</section>
			<section className={styles.panel} aria-label="Prompts">
				<h2>Prompts ({hub.prompts.length})</h2>
				<div className={styles.tableWrap}>
					<table className={styles.table}>
						<thead>
							<tr>
								<th>Prompt</th>
								<th>Used by</th>
								<th>Owner · risk class</th>
							</tr>
						</thead>
						<tbody>
							{hub.prompts
								.filter((p) => match(`${p.name} ${p.key}`))
								.map((p) => (
									<tr key={p.key}>
										<td>
											<b>{p.name}</b>
											<br />
											<span className={styles.muted}>
												{p.source}
												{p.critical
													? ' · decision-critical (four-eyes)'
													: ''}
												{p.in_use ? '' : ' · module off'}
											</span>
										</td>
										<td>
											{p.used_by.length ? (
												p.used_by.join(', ')
											) : (
												<span className={styles.down}>
													Orphan: nothing uses it
												</span>
											)}
										</td>
										<td>
											{meta(`prompt:${p.key}`, p.name, null, p.risk_class)}
										</td>
									</tr>
								))}
						</tbody>
					</table>
				</div>
			</section>
		</>
	);
}

function RunLog({ hub }: { hub: Hub }) {
	const [q, setQ] = useState('');
	const [agent, setAgent] = useState('');
	const [actor, setActor] = useState('');
	const [outcome, setOutcome] = useState('');
	const [grounding, setGrounding] = useState('');
	const [runs, setRuns] = useState<Run[] | null>(null);
	const [error, setError] = useState<string | null>(null);
	useEffect(() => {
		const p = new URLSearchParams();
		if (q) p.set('q', q);
		if (agent) p.set('agent', agent);
		if (actor) p.set('actor', actor);
		if (outcome) p.set('outcome', outcome);
		if (grounding) p.set('grounding', grounding);
		let live = true;
		const t = setTimeout(() => {
			fetch(`/api/packs/admin/ai-hub/runs?${p.toString()}`, { cache: 'no-store' })
				.then(async (r) =>
					r.ok
						? r.json()
						: Promise.reject(
								new Error(
									(await r.json().catch(() => ({}))).detail ?? 'Not available',
								),
							),
				)
				.then((d) => live && setRuns(d.runs))
				.catch((e: Error) => live && setError(plainError(e)));
		}, 250);
		return () => {
			live = false;
			clearTimeout(t);
		};
	}, [q, agent, actor, outcome, grounding]);
	return (
		<section className={styles.panel} aria-label="Run log">
			<div className={styles.row}>
				<input
					className={styles.select}
					placeholder="Search agent, subject or model"
					aria-label="Search runs"
					value={q}
					onChange={(e) => setQ(e.target.value)}
				/>
				<select
					className={styles.select}
					aria-label="Agent"
					value={agent}
					onChange={(e) => setAgent(e.target.value)}
				>
					<option value="">Every agent</option>
					{hub.agents.flatMap((a) => (
						<option key={a.id} value={a.id}>
							{a.person ?? a.name}
						</option>
					))}
				</select>
				<select
					className={styles.select}
					aria-label="Person"
					value={actor}
					onChange={(e) => setActor(e.target.value)}
				>
					<option value="">Everyone</option>
					{hub.people.map((p) => (
						<option key={p.user_id} value={p.user_id}>
							{p.name}
						</option>
					))}
				</select>
				<select
					className={styles.select}
					aria-label="Outcome"
					value={outcome}
					onChange={(e) => setOutcome(e.target.value)}
				>
					<option value="">Any outcome</option>
					<option value="ok">Completed</option>
					<option value="failed">Failed</option>
				</select>
				<select
					className={styles.select}
					aria-label="Grounding"
					value={grounding}
					onChange={(e) => setGrounding(e.target.value)}
				>
					<option value="">Any grounding</option>
					<option value="grounded">All figures found</option>
					<option value="ungrounded">Figures not found</option>
					<option value="no_figures">No figures</option>
					<option value="not_recorded">Not recorded</option>
				</select>
			</div>
			{error && <p className={styles.error}>{error}</p>}
			{!runs && !error && <div className={styles.skeleton} />}
			{runs && (
				<div className={styles.tableWrap}>
					<table className={styles.table} data-table="ai_agent_run">
						<thead>
							<tr>
								<th>When</th>
								<th>Agent · who</th>
								<th>Tools</th>
								<th>Grounding</th>
								<th>Outcome · verdict</th>
							</tr>
						</thead>
						<tbody>
							{runs.length === 0 ? (
								<tr>
									<td colSpan={5} className={styles.muted}>
										No run matches in the last 30 days.
									</td>
								</tr>
							) : (
								runs.map((r) => (
									<tr key={r.id}>
										<td>{when(r.at)}</td>
										<td>
											<b>{r.agent}</b>
											<br />
											<span className={styles.muted}>
												{r.who} · {r.subject}
											</span>
										</td>
										<td>
											{r.tools === null ? (
												<span className={styles.muted}>not recorded</span>
											) : r.tools.length ? (
												r.tools.join(', ')
											) : (
												'none'
											)}
										</td>
										<td title={r.grounding.figures?.join(', ')}>
											<span
												className={
													r.grounding.state === 'ungrounded'
														? styles.down
														: undefined
												}
											>
												{r.grounding.label}
											</span>
										</td>
										<td>
											<span
												className={
													r.outcome === 'failed' ? styles.down : undefined
												}
											>
												{r.outcome === 'failed' ? 'Failed' : 'Completed'}
											</span>
											{r.verdict ? (
												<>
													<br />
													<span className={styles.muted}>
														{r.verdict.thumb === 'up'
															? 'Accepted (helpful)'
															: r.verdict.thumb === 'down'
																? 'Rejected (not helpful)'
																: 'Rated'}
														{r.verdict.comment
															? `: ${r.verdict.comment}`
															: ''}
													</span>
												</>
											) : null}
											{r.triage ? (
												<>
													<br />
													<span className={styles.down}>
														Triage: {r.triage.status}
														{r.triage.note ? ` (${r.triage.note})` : ''}
													</span>
												</>
											) : null}
										</td>
									</tr>
								))
							)}
						</tbody>
					</table>
				</div>
			)}
		</section>
	);
}
