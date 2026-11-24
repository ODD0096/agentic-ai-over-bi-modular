'use client';

/* Admin → Work roles, Work policies and the Work monitor (spec §8.2, §9.12, §11, §13). Roles give decision
   authority; an administrator grants them to others, never to themselves, with a reason. Policies only tighten: the
   agent may prepare or only assist, and an evidence baseline adds gates to every decision of a module. The monitor
   shows process health, failed agent runs, incidents and whether the audit ledger's chain is intact. */

import { useState } from 'react';
import { workApi } from '@components/work/api';
import {
	ErrorBox,
	PageHeader,
	ReasonDialog,
	displayTitle,
	humanize,
	moduleName,
	useLoad,
	when,
} from '@components/work/ui';
import styles from '../work.module.css';

export function WorkRoles() {
	const [n, setN] = useState(0);
	const { data, error } = useLoad(() => workApi.roles(), [n]);
	const [pending, setPending] = useState<{ user: string; role: string; on: boolean } | null>(
		null,
	);
	const [err, setErr] = useState<unknown>(null);
	return (
		<div className={styles.inner}>
			<PageHeader
				title="Work roles"
				sub="Who may start processes and decide in them. An administrator decides only with a business role granted by another administrator."
			/>
			<ErrorBox error={error ?? err} />
			{data && (
				<ul className={styles.list}>
					{data.people.map((p) => {
						const self = p.id === data.me;
						const label = (id: string) =>
							data.roles.find((r) => r.id === id)?.label ?? id;
						return (
							<li key={p.id} className={styles.listRow}>
								<span className={styles.listMain}>
									<span className={styles.listTitle} data-no-translate>
										{p.name}
									</span>
									<span className={styles.small} data-no-translate>
										{p.email}
									</span>
									<span className={styles.row}>
										{p.roles.length === 0 && (
											<span className={styles.small}>No business role</span>
										)}
										{p.roles.map((r) => (
											<span key={r} className={styles.badge}>
												{label(r)}
												{!self && (
													<button
														type="button"
														className={styles.link}
														aria-label={`Remove ${label(r)} from ${p.name}`}
														onClick={() =>
															setPending({
																user: p.id,
																role: r,
																on: false,
															})
														}
													>
														×
													</button>
												)}
											</span>
										))}
									</span>
								</span>
								{self ? (
									<span className={styles.small}>
										Nobody changes their own roles
									</span>
								) : (
									<select
										className={styles.select}
										aria-label={`Add a role for ${p.name}`}
										value=""
										onChange={(e) =>
											e.target.value &&
											setPending({
												user: p.id,
												role: e.target.value,
												on: true,
											})
										}
									>
										<option value="">Add a role…</option>
										{data.roles
											.filter((r) => !p.roles.includes(r.id))
											.map((r) => (
												<option
													key={r.id}
													value={r.id}
													title={r.permissions.join(', ')}
												>
													{r.label}
												</option>
											))}
									</select>
								)}
							</li>
						);
					})}
				</ul>
			)}
			{pending && (
				<ReasonDialog
					title={pending.on ? 'Grant a Work role' : 'Remove a Work role'}
					label="Reason"
					confirm={pending.on ? 'Grant' : 'Remove'}
					onCancel={() => setPending(null)}
					onConfirm={(reason) => {
						const p = pending;
						setPending(null);
						workApi
							.setRole(p.user, p.role, p.on, reason)
							.then(() => setN((x) => x + 1))
							.catch(setErr);
					}}
				/>
			)}
		</div>
	);
}

export function WorkPolicies() {
	const [n, setN] = useState(0);
	const { data, error } = useLoad(() => workApi.policies(), [n]);
	const [err, setErr] = useState<unknown>(null);
	const [edit, setEdit] = useState<{
		kind: string;
		scope: string;
		config: Record<string, unknown>;
	} | null>(null);
	const current = (kind: string, scope: string) =>
		data?.policies.find((p) => p.kind === kind && p.scope_key === scope);
	return (
		<div className={styles.inner}>
			<PageHeader
				title="Work policies"
				sub="What the agent may do per module and the evidence every decision needs. A policy only tightens; each change is a new version with its reason."
			/>
			<ErrorBox error={error ?? err} />
			{data?.flags?.length ? (
				<ul className={styles.small} role="status" aria-label="Policies to review">
					{data.flags.map((f) => (
						<li key={`${f.kind}:${f.scope_key}`}>
							<b>{f.scope_key === '*' ? 'Every module' : moduleName(f.scope_key)}:</b>{' '}
							{f.message}
						</li>
					))}
				</ul>
			) : null}
			{data && (
				<div className={styles.tableWrap}>
					<table className={styles.table}>
						<thead>
							<tr>
								<th>Module</th>
								<th>Agent</th>
								<th>Evidence baseline</th>
							</tr>
						</thead>
						<tbody>
							{['*', ...data.modules].map((m) => {
								const a = current('agent', m);
								const e = current('evidence', m);
								const ec = (e?.config ?? {}) as {
									min_verified?: number;
									max_data_age_days?: number;
									required_documents?: string[];
									block_unsupported?: boolean;
								};
								return (
									<tr key={m}>
										<td>{m === '*' ? 'Every module' : moduleName(m)}</td>
										<td>
											<select
												className={styles.select}
												aria-label={`Agent mode for ${m === '*' ? 'every module' : moduleName(m)}`}
												value={String(
													(a?.config as { mode?: string } | undefined)
														?.mode ?? '',
												)}
												onChange={(ev) =>
													setEdit({
														kind: 'agent',
														scope: m,
														config: { mode: ev.target.value },
													})
												}
											>
												<option value="">
													{m === '*'
														? `${data.default_agent_mode === 'AUTO_PREPARE' ? 'Prepare automatically' : data.default_agent_mode === 'OFF' ? 'Off' : 'Assist (on request)'} (default)`
														: 'As every module'}
												</option>
												{data.agent_modes.map((x) => (
													<option key={x} value={x}>
														{x === 'OFF'
															? 'Off'
															: x === 'ASSIST'
																? 'Assist (on request)'
																: 'Prepare automatically'}
													</option>
												))}
											</select>
											{a && (
												<div className={styles.small}>
													v{a.version} · {a.reason}
												</div>
											)}
										</td>
										<td>
											<span className={styles.small}>
												{e
													? `at least ${ec.min_verified ?? 0} verified fact(s)${ec.block_unsupported ? ', no unsupported facts' : ''}${ec.max_data_age_days ? `, data under ${ec.max_data_age_days} days` : ''}${ec.required_documents?.length ? `, documents: ${ec.required_documents.map((d) => d.replace(/_/g, ' ')).join(', ')}` : ''} · v${e.version}`
													: 'None (the templates’ own gates)'}
											</span>{' '}
											<button
												type="button"
												className={styles.link}
												onClick={() =>
													setEdit({
														kind: 'evidence',
														scope: m,
														config: {
															min_verified: ec.min_verified ?? 1,
															block_unsupported:
																ec.block_unsupported ?? true,
															max_data_age_days:
																ec.max_data_age_days ?? null,
															required_documents:
																ec.required_documents ?? [],
														},
													})
												}
											>
												Change
											</button>
										</td>
									</tr>
								);
							})}
						</tbody>
					</table>
				</div>
			)}
			{edit && edit.kind === 'evidence' && data && (
				<EvidenceDialog
					initial={edit.config}
					relations={data.relations}
					onCancel={() => setEdit(null)}
					onSave={(config, reason) => {
						const e = edit;
						setEdit(null);
						workApi
							.setPolicy('evidence', e.scope, config, reason)
							.then(() => setN((x) => x + 1))
							.catch(setErr);
					}}
				/>
			)}
			{edit && edit.kind === 'agent' && (
				<ReasonDialog
					title="Change what the agent may do"
					label="Reason"
					confirm="Save"
					onCancel={() => setEdit(null)}
					onConfirm={(reason) => {
						const e = edit;
						setEdit(null);
						workApi
							.setPolicy('agent', e.scope, e.config, reason)
							.then(() => setN((x) => x + 1))
							.catch(setErr);
					}}
				/>
			)}
		</div>
	);
}

function EvidenceDialog({
	initial,
	relations,
	onCancel,
	onSave,
}: {
	initial: Record<string, unknown>;
	relations: string[];
	onCancel: () => void;
	onSave: (config: Record<string, unknown>, reason: string) => void;
}) {
	const [min, setMin] = useState(Number(initial.min_verified ?? 1));
	const [block, setBlock] = useState(Boolean(initial.block_unsupported ?? true));
	const [age, setAge] = useState(
		initial.max_data_age_days ? String(initial.max_data_age_days) : '',
	);
	const [docs, setDocs] = useState<string[]>((initial.required_documents as string[]) ?? []);
	const [reason, setReason] = useState('');
	return (
		<div
			className={styles.scrim}
			role="presentation"
			onMouseDown={(e) => e.target === e.currentTarget && onCancel()}
		>
			<div
				className={styles.dialog}
				role="dialog"
				aria-modal="true"
				aria-label="Evidence baseline"
			>
				<h2 className={styles.h3}>Evidence baseline</h2>
				<label className={styles.label}>
					At least this many verified facts per decision
					<input
						className={styles.input}
						type="number"
						min={0}
						max={20}
						value={min}
						onChange={(e) => setMin(Number(e.target.value))}
					/>
				</label>
				<label className={styles.small}>
					<input
						type="checkbox"
						checked={block}
						onChange={(e) => setBlock(e.target.checked)}
					/>{' '}
					Refuse a decision while a fact is unsupported
				</label>
				<label className={styles.label}>
					The data may be at most this many days old (empty: no limit)
					<input
						className={styles.input}
						type="number"
						min={1}
						max={400}
						value={age}
						onChange={(e) => setAge(e.target.value)}
					/>
				</label>
				<fieldset className={styles.row} style={{ border: 0, padding: 0 }}>
					<legend className={styles.small}>
						Documents that must be linked and current
					</legend>
					{relations.map((r) => (
						<label key={r} className={styles.small}>
							<input
								type="checkbox"
								checked={docs.includes(r)}
								onChange={(e) =>
									setDocs(
										e.target.checked
											? [...docs, r]
											: docs.filter((x) => x !== r),
									)
								}
							/>{' '}
							{r.replace(/_/g, ' ')}
						</label>
					))}
				</fieldset>
				<p className={styles.small}>Contradicting evidence always blocks a decision.</p>
				<label className={styles.label}>
					Reason
					<textarea
						className={styles.textarea}
						value={reason}
						onChange={(e) => setReason(e.target.value)}
					/>
				</label>
				<div className={styles.row}>
					<button
						type="button"
						className={styles.primary}
						disabled={reason.trim().length < 5}
						onClick={() =>
							onSave(
								{
									min_verified: min,
									block_unsupported: block,
									max_data_age_days: age ? Number(age) : null,
									required_documents: docs,
								},
								reason.trim(),
							)
						}
					>
						Save a new version
					</button>
					<button type="button" className={styles.ghost} onClick={onCancel}>
						Cancel
					</button>
				</div>
			</div>
		</div>
	);
}

export function WorkMonitor() {
	const { data, error } = useLoad(() => workApi.monitor(), []);
	const [cursor, setCursor] = useState<number | null>(null);
	const [type, setType] = useState('');
	const { data: log } = useLoad(
		() => workApi.auditLog(type || undefined, cursor),
		[type, cursor],
	);
	const m = data as Record<string, Record<string, unknown> & unknown[]> | null;
	const num = (o: unknown, k: string) =>
		String((o as Record<string, unknown> | undefined)?.[k] ?? 0);
	return (
		<div className={styles.inner}>
			<PageHeader
				title="Work monitor"
				sub="Process health, failed agent runs, incidents and the audit ledger."
			/>
			<ErrorBox error={error} />
			{m && (
				<>
					<div className={styles.kpis}>
						<div className={styles.kpi}>
							<b>{num(m.processes, 'running')}</b>
							<span>Running processes</span>
						</div>
						<div className={styles.kpi}>
							<b>{num(m.processes, 'suspended')}</b>
							<span>Stopped for an administrator</span>
						</div>
						<div className={styles.kpi}>
							<b>{num(m.items, 'blocked')}</b>
							<span>Blocked items</span>
						</div>
						<div className={styles.kpi}>
							<b>{num(m.items, 'overdue')}</b>
							<span>Overdue items</span>
						</div>
						<div className={styles.kpi}>
							<b>{num(m.items, 'unclaimed')}</b>
							<span>Unclaimed in a queue</span>
						</div>
						<div className={styles.kpi}>
							<b>{num(m.outbox, 'pending')}</b>
							<span>Background steps waiting</span>
						</div>
					</div>
					<p
						className={
							(m.ledger as unknown as { ok: boolean }).ok ? styles.note : styles.error
						}
					>
						{(m.ledger as unknown as { ok: boolean }).ok
							? `The audit ledger's chain is intact (${num(m.ledger, 'events')} events).`
							: `The audit ledger's chain is broken at event ${num(m.ledger, 'broken_at')}: rows were changed below the application.`}
					</p>
					<div className={styles.grid}>
						<section className={styles.tile}>
							<h2 className={styles.h2}>Incidents</h2>
							{(m.incidents as unknown as Record<string, unknown>[]).length ? (
								<ul className={styles.list}>
									{(m.incidents as unknown as Record<string, unknown>[]).map(
										(i) => (
											<li key={String(i.id)} className={styles.small}>
												{when(String(i.occurred_at))} · {String(i.reason)}
											</li>
										),
									)}
								</ul>
							) : (
								<p className={styles.muted}>None.</p>
							)}
						</section>
						<section className={styles.tile}>
							<h2 className={styles.h2}>Failed agent runs</h2>
							{(m.failed_runs as unknown as Record<string, unknown>[]).length ? (
								<ul className={styles.list}>
									{(m.failed_runs as unknown as Record<string, unknown>[]).map(
										(r) => (
											<li key={String(r.id)} className={styles.small}>
												<a
													href={`/work/items/${encodeURIComponent(String(r.item_id))}`}
												>
													{displayTitle(String(r.title))}
												</a>{' '}
												· {String(r.error ?? '')}
											</li>
										),
									)}
								</ul>
							) : (
								<p className={styles.muted}>None.</p>
							)}
						</section>
					</div>
				</>
			)}
			<section className={styles.tile} aria-label="Audit ledger">
				<div className={styles.spread}>
					<h2 className={styles.h2}>Audit ledger</h2>
					<input
						className={styles.input}
						placeholder="Filter by event type"
						aria-label="Event type"
						value={type}
						onChange={(e) => {
							setType(e.target.value);
							setCursor(null);
						}}
					/>
				</div>
				<div className={styles.tableWrap}>
					<table className={styles.table}>
						<thead>
							<tr>
								<th>When</th>
								<th>Event</th>
								<th>Who</th>
								<th>Item / process</th>
								<th>Reason</th>
							</tr>
						</thead>
						<tbody>
							{log?.events.map((e) => (
								<tr key={String(e.id)}>
									<td>{when(e.occurred_at)}</td>
									<td>{e.event_type.replace(/_/g, ' ')}</td>
									<td>
										<span data-no-translate>
											{e.actor_name && e.actor_name !== e.actor_id
												? e.actor_name
												: e.actor_type === 'human'
													? 'Former member'
													: humanize(e.actor_id)}
										</span>
										{e.actor_role ? (
											<span className={styles.small}> · {e.actor_role}</span>
										) : null}
										{e.on_behalf_of_name ? (
											<span className={styles.small}>
												{' '}
												for{' '}
												<span data-no-translate>{e.on_behalf_of_name}</span>
											</span>
										) : null}
									</td>
									<td className={styles.small}>
										{e.item_title ? (
											<span data-no-translate>
												{displayTitle(e.item_title)}
											</span>
										) : (e as unknown as Record<string, unknown>).process_id ? (
											'A process'
										) : (e as unknown as Record<string, unknown>)
												.work_item_id ? (
											'A removed item'
										) : (
											''
										)}
									</td>
									<td className={styles.small} data-no-translate>
										{e.reason ?? ''}
									</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
				{log?.next && (
					<button
						type="button"
						className={styles.ghost}
						onClick={() => setCursor(log.next)}
					>
						Older events
					</button>
				)}
			</section>
		</div>
	);
}
