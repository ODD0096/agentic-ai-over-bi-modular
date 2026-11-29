'use client';

/* The four views behind every decision (spec §9.5): Context (why this exists, why it is yours, what happens next),
   Evidence (each claim and what supports it, re-checked now), Related documents (linked versions, current or not,
   verified or only relevant) and the Audit trail (who or what did what, when, under which version). Everything is
   read from the API for this viewer; a source they may not read shows that it exists, never its content. */

import { useEffect, useState } from 'react';
import { workApi } from './api';
import type { AuditEvent, Context, DocHit, DocLink, EvidenceLedger } from './types';
import { ErrorBox, ReasonDialog, VerifyBadge, day, useLoad, when } from './ui';
import { VarianceWorklist, WS4_CODE } from './VarianceWorklist';
import { Ws5Panel, WS5_CODE } from './Ws5Panel';
import styles from './work.module.css';

/** Machine keys of a process setup (a user id, the creating API): recorded in the audit trail, not shown as scope. */
const INTERNAL_SCOPE_KEYS = new Set([
	'project_lead',
	'created_via',
	'template_hash',
	'idempotency_key',
]);
export type Tab = 'context' | 'evidence' | 'documents' | 'audit';
const TABS: [Tab, string][] = [
	['context', 'Context'],
	['evidence', 'Evidence'],
	['documents', 'Related documents'],
	['audit', 'Audit trail'],
];

export function ContextPanel({
	itemId,
	tab,
	onTab,
	highlight,
	legacy,
	refreshKey = 0,
}: {
	itemId: string;
	tab: Tab;
	onTab: (t: Tab) => void;
	highlight?: string | null;
	legacy?: boolean;
	refreshKey?: number;
}) {
	return (
		<section className={styles.section} aria-label="Context and evidence">
			<div className={styles.tabs} role="tablist" aria-label="Context and evidence">
				{TABS.map(([id, label]) => (
					<button
						key={id}
						type="button"
						role="tab"
						id={`tab-${id}`}
						aria-selected={tab === id}
						aria-controls={`panel-${id}`}
						className={tab === id ? styles.tabOn : styles.tab}
						onClick={() => onTab(id)}
					>
						{label}
					</button>
				))}
			</div>
			<div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
				{tab === 'context' && <ContextTab itemId={itemId} refreshKey={refreshKey} />}
				{tab === 'evidence' && (
					<EvidenceTab
						itemId={itemId}
						highlight={highlight}
						refreshKey={refreshKey}
						legacy={legacy}
					/>
				)}
				{tab === 'documents' && (
					<DocumentsTab itemId={itemId} refreshKey={refreshKey} legacy={legacy} />
				)}
				{tab === 'audit' && <AuditTab itemId={itemId} refreshKey={refreshKey} />}
			</div>
		</section>
	);
}

function ContextTab({ itemId, refreshKey }: { itemId: string; refreshKey: number }) {
	const { data: c, error } = useLoad<Context>(
		() => workApi.context(itemId),
		[itemId, refreshKey],
	);
	if (error) return <ErrorBox error={error} />;
	if (!c) return <p className={styles.muted}>Reading the context…</p>;
	if (c.legacy)
		return (
			<p className={styles.note}>
				{c.legacy.note} <a href={c.legacy.open}>Open it there</a>.
			</p>
		);
	const scope = Object.entries(c.business_scope ?? {}).filter(
		([k, v]) => v !== null && v !== '' && typeof v !== 'object' && !INTERNAL_SCOPE_KEYS.has(k),
	);
	return (
		<div className={styles.stack}>
			<p className={styles.h3}>Why this is yours</p>
			<p className={styles.muted}>{c.why_me}</p>
			{c.process && (
				<>
					<p className={styles.h3}>Process</p>
					<p className={styles.muted}>
						<a href={`/processes/${c.process.id}`} data-no-translate>
							{c.process.title}
						</a>{' '}
						· {c.process.template} v{c.process.version} · started by{' '}
						{c.process.started_by.name ?? c.process.started_by.id} on{' '}
						{day(c.process.started_at)}
						{c.step
							? ` · this step: ${c.step.title ?? c.step.key}${c.step.iteration > 1 ? ` (round ${c.step.iteration})` : ''}`
							: ''}
					</p>
					<p className={styles.small}>
						Template hash {c.process.hash.slice(0, 12)}: the rules this process runs
						under, fixed when it started.
					</p>
					{c.process.code === WS4_CODE && <VarianceWorklist />}
					{c.process.code === WS5_CODE && c.step && (
						<Ws5Panel stepKey={c.step.key} processId={c.process.id} />
					)}
				</>
			)}
			{scope.length > 0 && (
				<>
					<p className={styles.h3}>Business scope</p>
					<ul className={styles.list}>
						{scope.map(([k, v]) => (
							<li key={k} className={styles.small}>
								<b>{k.replace(/_/g, ' ')}:</b>{' '}
								<span data-no-translate>{String(v)}</span>
							</li>
						))}
					</ul>
				</>
			)}
			<p className={styles.h3}>What happens after you decide</p>
			{c.next.length ? (
				<ul className={styles.list}>
					{c.next.map((n) => (
						<li key={n.title} className={styles.small}>
							<b>{n.title}</b> → {n.then}
						</li>
					))}
				</ul>
			) : (
				<p className={styles.muted}>
					This item is not part of a process; it ends when its owner closes it.
				</p>
			)}
			<p className={styles.h3}>People</p>
			<ul className={styles.list}>
				{c.people.map((p, i) => (
					<li key={i} className={styles.small}>
						<b data-no-translate>{p.name}</b> · {p.responsibility}
						{p.revoked_at ? ` (until ${day(p.revoked_at)})` : ''}
						{p.delegation_reason ? ` · “${p.delegation_reason}”` : ''}
					</li>
				))}
			</ul>
			{c.prior_decisions.length > 0 && (
				<>
					<p className={styles.h3}>Earlier decisions in this process</p>
					<ul className={styles.list}>
						{c.prior_decisions.map((d) => (
							<li key={d.id} className={styles.small}>
								{when(d.decided_at)} · <b data-no-translate>{d.actor}</b> chose{' '}
								<b>{d.route_key.replace(/_/g, ' ')}</b>: “{d.rationale}”
							</li>
						))}
					</ul>
				</>
			)}
			{c.snapshot?.changed && (
				<p className={styles.warn}>
					The sources behind this item changed since you last looked.
				</p>
			)}
		</div>
	);
}

function Preview({ evidenceId, onClose }: { evidenceId: string; onClose: () => void }) {
	const { data, error } = useLoad(() => workApi.preview(evidenceId), [evidenceId]);
	const d = data as Record<string, unknown> | null;
	return (
		<div
			className={styles.scrim}
			role="presentation"
			onMouseDown={(e) => e.target === e.currentTarget && onClose()}
		>
			<div
				className={`${styles.dialog} ${styles.dialogWide}`}
				role="dialog"
				aria-modal="true"
				aria-label="Source preview"
			>
				<div className={styles.spread}>
					<h2 className={styles.h3}>Source</h2>
					<button type="button" className={styles.ghost} onClick={onClose}>
						Close
					</button>
				</div>
				<ErrorBox error={error} />
				{d && (
					<>
						<p className={styles.small}>
							<VerifyBadge state={String(d.state)} />{' '}
							{String(d.source_type).replace(/_/g, ' ').toLowerCase()} ·{' '}
							{String(d.locator)} · version {String(d.version ?? '—')}
							{d.as_of ? ` · as of ${String(d.as_of)}` : ''}
						</p>
						{d.restricted ? (
							<p className={styles.warn}>
								Restricted source: you may not read it now.{' '}
								{String(d.request_access ?? '')}
							</p>
						) : (
							<>
								{d.title ? (
									<p className={styles.h3} data-no-translate>
										{String(d.title)}
									</p>
								) : null}
								{d.note ? <p className={styles.warn}>{String(d.note)}</p> : null}
								<blockquote className={styles.quote} data-no-translate>
									{String(d.content ?? '')}
								</blockquote>
								<p className={styles.small}>{String(d.detail ?? '')}</p>
							</>
						)}
					</>
				)}
			</div>
		</div>
	);
}

function EvidenceTab({
	itemId,
	highlight,
	refreshKey,
	legacy,
}: {
	itemId: string;
	highlight?: string | null;
	refreshKey: number;
	legacy?: boolean;
}) {
	const { data: ev, error } = useLoad<EvidenceLedger>(
		() => workApi.evidence(itemId),
		[itemId, refreshKey],
	);
	const [preview, setPreview] = useState<string | null>(null);
	useEffect(() => {
		if (highlight)
			document.getElementById(`ev-${highlight}`)?.scrollIntoView({ block: 'center' });
	}, [highlight, ev]);
	if (legacy)
		return (
			<p className={styles.muted}>Legacy items keep their evidence in their own screen.</p>
		);
	if (error) return <ErrorBox error={error} />;
	if (!ev) return <p className={styles.muted}>Re-checking the evidence…</p>;
	return (
		<div className={styles.stack}>
			{ev.claims.length > 0 && (
				<>
					<p className={styles.h3}>Claims of the decision package</p>
					<div className={styles.tableWrap}>
						<table className={styles.table}>
							<thead>
								<tr>
									<th>Statement</th>
									<th>Verification</th>
									<th>Evidence</th>
								</tr>
							</thead>
							<tbody>
								{ev.claims.map((c) => (
									<tr key={c.id}>
										<td data-no-translate>
											{c.statement}
											{c.detail && (
												<div className={styles.small}>{c.detail}</div>
											)}
										</td>
										<td>
											<VerifyBadge state={c.verification_state} />
										</td>
										<td>
											{c.links.length
												? c.links.map((l) => (
														<button
															key={l.evidence_ref_id}
															type="button"
															className={styles.cite}
															onClick={() =>
																setPreview(l.evidence_ref_id)
															}
														>
															{l.evidence_ref_id}
														</button>
													))
												: '—'}
										</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
				</>
			)}
			<p className={styles.h3}>Sources ({ev.references.length})</p>
			{ev.references.length ? (
				<div className={styles.tableWrap}>
					<table className={styles.table}>
						<thead>
							<tr>
								<th>Source</th>
								<th>What it says</th>
								<th>Method</th>
								<th>Now</th>
								<th />
							</tr>
						</thead>
						<tbody>
							{ev.references.map((r) => (
								<tr
									key={r.id}
									id={`ev-${r.id}`}
									className={highlight === r.id ? styles.hl : undefined}
								>
									<td>
										<b>{r.id}</b>
										<div className={styles.small}>
											{r.source_type.replace(/_/g, ' ').toLowerCase()}
											{r.as_of ? ` · ${r.as_of}` : ''}
											{r.subject_type === 'process'
												? ' · process baseline'
												: ''}
										</div>
									</td>
									<td data-no-translate>
										{r.statement ?? (
											<span className={styles.small}>
												Restricted: you may not read this source.
											</span>
										)}
									</td>
									<td className={styles.small}>
										{r.method?.detail ?? r.method?.kind ?? ''}
									</td>
									<td>
										<VerifyBadge state={r.current_state} />
										<div className={styles.small}>{r.current_detail}</div>
									</td>
									<td>
										<button
											type="button"
											className={styles.link}
											onClick={() => setPreview(r.id)}
										>
											Preview
										</button>
										{r.method?.link && (
											<>
												{' · '}
												<a className={styles.link} href={r.method.link}>
													Open
												</a>
											</>
										)}
									</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
			) : (
				<p className={styles.empty}>
					No evidence yet. Ask the agent to prepare, link a document, or request evidence.
				</p>
			)}
			{ev.receipts.length > 0 && (
				<>
					<p className={styles.h3}>Checks run</p>
					<ul className={styles.gates}>
						{ev.receipts.slice(0, 12).map((r) => (
							<li key={r.id}>
								<span
									className={
										r.status === 'PASS'
											? styles.badgeOk
											: r.status === 'FAIL'
												? styles.badgeBad
												: styles.badgeWarn
									}
								>
									{r.status}
								</span>{' '}
								{r.validator_type.replace(/_/g, ' ')} · {r.detail}{' '}
								<span className={styles.small}>
									({when(r.checked_at)}, {r.id})
								</span>
							</li>
						))}
					</ul>
				</>
			)}
			{preview && <Preview evidenceId={preview} onClose={() => setPreview(null)} />}
		</div>
	);
}

const DOC_STATE: Record<DocLink['state'], [string, string]> = {
	current: ['Current version', styles.badgeOk],
	outdated: ['Newer version exists', styles.badgeWarn],
	withdrawn: ['Withdrawn', styles.badgeBad],
	restricted: ['Restricted source', styles.badge],
	unavailable: ['Source unavailable', styles.badgeWarn],
};

function DocumentsTab({
	itemId,
	refreshKey,
	legacy,
}: {
	itemId: string;
	refreshKey: number;
	legacy?: boolean;
}) {
	const [n, setN] = useState(0);
	const { data, error } = useLoad(() => workApi.documents(itemId), [itemId, refreshKey, n]);
	const [q, setQ] = useState('');
	const [hits, setHits] = useState<DocHit[] | null>(null);
	const [relation, setRelation] = useState('supporting');
	const [err, setErr] = useState<unknown>(null);
	const [marking, setMarking] = useState<DocLink | null>(null);
	const [asking, setAsking] = useState(false);
	if (legacy)
		return (
			<p className={styles.muted}>Legacy items keep their documents in their own screen.</p>
		);
	if (error) return <ErrorBox error={error} />;
	if (!data) return <p className={styles.muted}>Reading the linked documents…</p>;
	const groups = new Map<string, DocLink[]>();
	for (const d of data.documents) groups.set(d.group, [...(groups.get(d.group) ?? []), d]);
	const search = async () => {
		try {
			setHits((await workApi.searchDocs(itemId, q)).hits);
			setErr(null);
		} catch (e) {
			setErr(e);
		}
	};
	const link = async (h: DocHit) => {
		try {
			await workApi.link(itemId, h.document_id, relation, '', h.content_hash);
			setHits(null);
			setQ('');
			setN((x) => x + 1);
		} catch (e) {
			setErr(e);
		}
	};
	return (
		<div className={styles.stack}>
			{data.documents.length === 0 && (
				<p className={styles.empty}>No documents linked yet.</p>
			)}
			{[...groups.entries()].map(([g, docs]) => (
				<div key={g} className={styles.stack}>
					<p className={styles.h3}>{g}</p>
					<ul className={styles.list}>
						{docs.map((d) => (
							<li key={d.link_id} className={styles.listRow}>
								<span className={styles.listMain}>
									<span className={styles.listTitle} data-no-translate>
										{d.title ?? 'A document you may not read'}
									</span>
									<span className={styles.row}>
										<span className={DOC_STATE[d.state][1]}>
											{DOC_STATE[d.state][0]}
										</span>
										{d.evidence === 'verified' ? (
											<span className={styles.badgeOk}>
												Verified evidence
											</span>
										) : d.title ? (
											<span className={styles.badge}>
												Relevant, not verified
											</span>
										) : null}
										{d.relevance === 'not_relevant' && (
											<span className={styles.badge}>
												Marked not relevant
											</span>
										)}
									</span>
									<span className={styles.small}>
										Linked version {d.linked_version ?? '—'}
										{d.current_version && d.current_version !== d.linked_version
											? ` · current ${d.current_version}`
											: ''}
										{d.source ? ` · ${d.source}` : ''}
										{d.effective_date
											? ` · effective ${day(d.effective_date)}`
											: ''}{' '}
										· linked {day(d.linked_at)}
									</span>
								</span>
								{d.title && (
									<button
										type="button"
										className={styles.link}
										onClick={() => setMarking(d)}
									>
										{d.relevance === 'not_relevant'
											? 'Mark relevant'
											: 'Not relevant'}
									</button>
								)}
							</li>
						))}
					</ul>
				</div>
			))}
			<div className={styles.stack}>
				<p className={styles.h3}>Link a document</p>
				<div className={styles.row}>
					<input
						className={styles.input}
						type="search"
						placeholder="Search your documents"
						aria-label="Search documents"
						value={q}
						onChange={(e) => setQ(e.target.value)}
						onKeyDown={(e) => e.key === 'Enter' && q.trim().length > 1 && void search()}
					/>
					<select
						className={styles.select}
						aria-label="Relation"
						value={relation}
						onChange={(e) => setRelation(e.target.value)}
					>
						{data.relations.map((r) => (
							<option key={r.id} value={r.id}>
								{r.label}
							</option>
						))}
					</select>
					<button
						type="button"
						className={styles.ghost}
						disabled={q.trim().length < 2}
						onClick={() => void search()}
					>
						Search
					</button>
					<button type="button" className={styles.link} onClick={() => setAsking(true)}>
						Request a document
					</button>
				</div>
				<ErrorBox error={err} />
				{hits && !hits.length && (
					<p className={styles.muted}>No passage you may read matches.</p>
				)}
				{hits && hits.length > 0 && (
					<ul className={styles.list}>
						{hits.map((h) => (
							<li key={h.chunk_id} className={styles.listRow}>
								<span className={styles.listMain}>
									<span className={styles.listTitle} data-no-translate>
										{h.title} · {h.anchor}
									</span>
									<span className={styles.small} data-no-translate>
										{h.excerpt.slice(0, 220)}
										{h.excerpt.length > 220 ? '…' : ''}
									</span>
									{h.injection_suspect && (
										<span className={styles.badgeWarn}>
											Contains instructions: shown as data only
										</span>
									)}
								</span>
								<button
									type="button"
									className={styles.ghost}
									onClick={() => void link(h)}
								>
									Link version {h.version}
								</button>
							</li>
						))}
					</ul>
				)}
			</div>
			{marking && (
				<ReasonDialog
					title={
						marking.relevance === 'not_relevant'
							? 'Mark relevant again'
							: 'Mark not relevant'
					}
					label="Why"
					confirm="Save"
					onCancel={() => setMarking(null)}
					onConfirm={(r) => {
						const m = marking;
						setMarking(null);
						workApi
							.relevance(
								m.link_id,
								m.relevance === 'not_relevant' ? 'relevant' : 'not_relevant',
								r,
							)
							.then(() => setN((x) => x + 1))
							.catch(setErr);
					}}
				/>
			)}
			{asking && (
				<ReasonDialog
					title="Request a document"
					label="What is missing"
					confirm="Send the request"
					onCancel={() => setAsking(false)}
					onConfirm={(r) => {
						setAsking(false);
						workApi.requestEvidence(itemId, r).catch(setErr);
					}}
				/>
			)}
		</div>
	);
}

const DOT: Record<string, string> = {
	human: styles.dotHuman,
	agent: styles.dotAgent,
	system: styles.dotSystem,
};

function AuditTab({ itemId, refreshKey }: { itemId: string; refreshKey: number }) {
	const [actor, setActor] = useState('');
	const { data, error } = useLoad(
		() => workApi.audit(itemId, actor || undefined),
		[itemId, actor, refreshKey],
	);
	if (error) return <ErrorBox error={error} />;
	if (!data) return <p className={styles.muted}>Reading the audit trail…</p>;
	return (
		<div className={styles.stack}>
			<div className={styles.spread}>
				<p className={styles.small}>
					Read-only.{' '}
					{data.legacy
						? 'This is the legacy module’s own history.'
						: 'Every event is chained to the one before it.'}
				</p>
				<select
					className={styles.select}
					aria-label="Who acted"
					value={actor}
					onChange={(e) => setActor(e.target.value)}
				>
					<option value="">Everyone</option>
					<option value="human">People</option>
					<option value="agent">Agents</option>
					<option value="system">System</option>
				</select>
			</div>
			{data.events.length === 0 && <p className={styles.empty}>No events.</p>}
			<ol className={styles.list}>
				{data.events.map((e: AuditEvent) => (
					<li key={e.id} className={styles.event}>
						<span
							className={`${styles.eventDot} ${DOT[e.actor_type] ?? styles.dotSystem}`}
							aria-label={e.actor_type}
						>
							{e.actor_type === 'human' ? 'P' : e.actor_type === 'agent' ? 'AI' : 'S'}
						</span>
						<span className={styles.listMain}>
							<span>
								<b>{e.event_type.replace(/_/g, ' ')}</b>
								{!e.formal && <span className={styles.badge}> comment</span>}
								<span className={styles.small}>
									{' '}
									· <span data-no-translate>{e.actor_name ?? e.actor_id}</span>
									{e.on_behalf_of ? ` for ${e.on_behalf_of}` : ''} ·{' '}
									{when(e.occurred_at)}
								</span>
							</span>
							{(e.before_state || e.after_state) && (
								<span className={styles.small}>
									{e.before_state ?? '—'} → {e.after_state ?? '—'}
								</span>
							)}
							{e.reason && (
								<span className={styles.small} data-no-translate>
									“{e.reason}”
								</span>
							)}
							{(e.template_version_id || e.policy_version) && (
								<span className={styles.small}>
									{e.template_version_id
										? `template ${e.template_version_id}`
										: ''}
									{e.policy_version ? ` · policy ${e.policy_version}` : ''}
								</span>
							)}
							{e.table === 'ai_agent_run' && (
								<span className={styles.small} data-table={e.table}>
									Registered agent run{e.model ? ` · ${e.model}` : ''}
									{e.tokens ? ` · ${e.tokens} tokens` : ''}
								</span>
							)}
							{e.decision_id && <DossierLink decisionId={e.decision_id} />}
						</span>
					</li>
				))}
			</ol>
		</div>
	);
}

function DossierLink({ decisionId }: { decisionId: string }) {
	const [err, setErr] = useState<unknown>(null);
	const save = async () => {
		try {
			const d = await workApi.dossier(decisionId);
			const blob = new Blob([JSON.stringify(d, null, 2)], { type: 'application/json' });
			const a = document.createElement('a');
			a.href = URL.createObjectURL(blob);
			a.download = `decision-dossier-${decisionId}.json`;
			a.click();
			URL.revokeObjectURL(a.href);
		} catch (e) {
			setErr(e);
		}
	};
	return (
		<span>
			<button type="button" className={styles.link} onClick={() => void save()}>
				Export the decision dossier
			</button>
			<ErrorBox error={err} />
		</span>
	);
}
