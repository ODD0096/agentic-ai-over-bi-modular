'use client';

/* Admin → Data → Metrics (spec 1.2): the organisation's registered metrics. Each one is defined once, over its
   module's data contract; the dashboards, the chat's definitions and the verification gate read the version in force.
   A change is proposed with a reason, stored as a draft and used only once an administrator approves it (in separated
   mode: someone other than the person who proposed it). Every earlier version stays readable, with what changed.
   Conflicts with other sources (the glossary, dashboard cards, measure files) are listed, never resolved here. */

import { useCallback, useEffect, useState } from 'react';
import { useReasonDialog } from '@/components/predict/ReasonDialog';
import styles from './admin.module.css';
import { failText, plainError } from '@/lib/failText';

type Summary = {
	id: string;
	name: string;
	module: string;
	unit: string;
	unit_label: string | null;
	currency: string | null;
	grain: string | null;
	version: number;
	status: 'draft' | 'approved' | 'retired';
	in_force: boolean;
	owner: string | null;
	definition: string;
	source_tables: string[];
	dimensions: string[];
	shown_on: string[];
	pending: number | null;
	synonyms: string[];
};
type Conflict = {
	metric: string | null;
	kind: string;
	severity: 'conflict' | 'note';
	source: string;
	says: string;
	registry_says?: string;
	chosen?: string;
};
type Listing = {
	metrics: Summary[];
	conflicts: Conflict[];
	store: string;
	approval_mode: 'admin' | 'separated';
};
type Version = {
	version: number;
	status: 'draft' | 'approved' | 'retired';
	origin: 'seed' | 'store';
	owner: string | null;
	proposed_by: string | null;
	proposed_at: string | null;
	reason: string | null;
	approver: string | null;
	approved_at: string | null;
	effective_from: string | null;
	readable: string;
	diff: { field: string; from: unknown; to: unknown }[];
	definition: Record<string, unknown>;
};
type Detail = Summary & {
	versions: Version[];
	compiled_example: string | null;
	conflicts: Conflict[];
};

// the definition fields a proposal can change on this screen (the API accepts the same ones)
const FIELDS = ['name', 'description', 'expression', 'where', 'formula', 'synonyms'] as const;
type Field = (typeof FIELDS)[number];

const KIND: Record<string, string> = {
	glossary: 'Glossary',
	tile_tag: 'Dashboard card',
	missing_card: 'Dashboard card',
	measure_file: 'Measure file',
	module_definitions: 'Two modules',
	invalid_definition: 'Definition',
};
const STORE: Record<string, string> = {
	not_migrated:
		'The version store is not set up yet (database migration 5d2f8a1c7e40). The shipped definitions are in force; changes cannot be saved.',
	unreachable:
		'The version store cannot be reached. The shipped definitions are in force; changes cannot be saved.',
};

async function call<T>(url: string, method: 'GET' | 'POST' = 'GET', body?: unknown): Promise<T> {
	const r = await fetch(url, {
		method,
		cache: 'no-store',
		headers: body ? { 'Content-Type': 'application/json' } : undefined,
		body: body ? JSON.stringify(body) : undefined,
	});
	if (!r.ok) {
		const d = await r.json().catch(() => ({}));
		throw new Error(failText(r.status, d.detail));
	}
	return r.json();
}

const when = (iso: string | null | undefined) =>
	iso
		? new Date(iso).toLocaleDateString('en-GB', {
				day: 'numeric',
				month: 'short',
				year: 'numeric',
			})
		: '';

const text = (v: unknown) =>
	Array.isArray(v) ? v.join(', ') : v == null || v === '' ? '—' : String(v);

function ConflictList({ items }: { items: Conflict[] }) {
	return (
		<ul className={styles.list}>
			{items.map((c, i) => (
				<li key={i} style={{ flexDirection: 'column', alignItems: 'flex-start', gap: 4 }}>
					<span>
						<span
							className={styles.tag}
							data-status={c.severity === 'conflict' ? 'switched_off' : 'on'}
						>
							{c.severity === 'conflict' ? 'Conflict' : 'Note'}
						</span>{' '}
						<b>{c.metric ?? '—'}</b>{' '}
						<span className={styles.muted}>
							· {KIND[c.kind] ?? c.kind} · {c.source}
						</span>
					</span>
					<span className={styles.muted}>Says: {c.says}</span>
					{c.registry_says && (
						<span className={styles.muted}>Registry: {c.registry_says}</span>
					)}
					{c.chosen && <span>{c.chosen}</span>}
				</li>
			))}
		</ul>
	);
}

function Proposal({
	d,
	onSaved,
	onError,
}: {
	d: Detail;
	onSaved: () => void;
	onError: (m: string) => void;
}) {
	const cur =
		d.versions.find((v) => v.status === 'approved') ?? d.versions[d.versions.length - 1];
	const start = Object.fromEntries(
		FIELDS.map((f) => [f, text(cur.definition[f]).replace(/^—$/, '')]),
	) as Record<Field, string>;
	const [x, setX] = useState(start);
	const { askReason, reasonDialog } = useReasonDialog();
	const changes = Object.fromEntries(
		FIELDS.filter((f) => x[f] !== start[f]).map((f) => [
			f,
			f === 'synonyms'
				? x[f]
						.split(',')
						.map((s) => s.trim())
						.filter(Boolean)
				: x[f] || null,
		]),
	);
	const save = async () => {
		try {
			const reason = await askReason(`Propose a change to ${d.name}`, {
				hint: 'Why the definition should change. The change is used only once an administrator approves it.',
				confirm: 'Propose',
			});
			await call(`/api/metrics/${d.id}/versions`, 'POST', { changes, reason });
			onSaved();
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') onError((e as Error).message);
		}
	};
	return (
		<section className={styles.panel} aria-label="Propose a change">
			<h2>Propose a change</h2>
			<p className={styles.muted}>
				An expression names only the columns of{' '}
				{String(cur.definition.entity ?? 'its metrics')}: sum, count, avg, min, max, nullif,
				coalesce and arithmetic. Saving makes a draft; the version in force stays until it
				is approved.
			</p>
			{FIELDS.filter(
				(f) =>
					(f === 'formula') === Boolean(cur.definition.formula) ||
					f === 'name' ||
					f === 'description' ||
					f === 'synonyms',
			).map((f) => (
				<label
					key={f}
					className={styles.muted}
					style={{ display: 'flex', flexDirection: 'column', gap: 4 }}
				>
					{f}
					<input
						className={styles.select}
						value={x[f]}
						onChange={(e) => setX({ ...x, [f]: e.target.value })}
					/>
				</label>
			))}
			<div className={styles.row}>
				<button
					type="button"
					className={styles.primaryBtn}
					disabled={Object.keys(changes).length === 0}
					onClick={save}
				>
					Propose
				</button>
			</div>
			{reasonDialog}
		</section>
	);
}

function MetricDetail({ id, onChanged }: { id: string; onChanged: () => void }) {
	const [d, setD] = useState<Detail | null>(null);
	const [error, setError] = useState<string | null>(null);
	const { askReason, reasonDialog } = useReasonDialog();
	// the person accountable for the definition: required to approve (screen audit 20 Nov 2026)
	const [people, setPeople] = useState<
		{ user_id: string; name: string | null; email: string | null }[]
	>([]);
	const [owner, setOwner] = useState('');
	useEffect(() => {
		fetch('/api/packs/admin', { cache: 'no-store' })
			.then((r) => (r.ok ? r.json() : { people: [] }))
			.then((x) => setPeople(x.people ?? []))
			.catch(() => setPeople([]));
	}, []);
	const load = useCallback(() => {
		call<Detail>(`/api/metrics/${id}`)
			.then(setD)
			.catch((e: Error) => setError(plainError(e)));
	}, [id]);
	useEffect(load, [load]);
	const decide = async (v: number, decision: 'approve' | 'reject') => {
		setError(null);
		try {
			const reason = await askReason(
				decision === 'approve' ? `Approve version ${v}` : `Turn down version ${v}`,
				{
					hint:
						decision === 'approve'
							? 'From now on every surface uses this definition.'
							: 'Why it is not used.',
					confirm: decision === 'approve' ? 'Approve' : 'Turn down',
				},
			);
			await call(`/api/metrics/${id}/versions/${v}/decision`, 'POST', {
				decision,
				reason,
				owner: owner || null,
			});
			load();
			onChanged();
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') setError((e as Error).message);
		}
	};
	if (!d)
		return error ? (
			<p className={styles.error}>{error}</p>
		) : (
			<div className={styles.skeleton} />
		);
	return (
		<div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
			{error && <p className={styles.error}>{error}</p>}
			<section className={styles.panel} aria-label={`${d.name}: versions`}>
				<h2>
					{d.name} <span className={styles.muted}>· {d.module}</span>
				</h2>
				<p>{d.definition}</p>
				<p className={styles.muted}>
					Reads {d.source_tables.join(', ') || '—'} · split by{' '}
					{d.dimensions.join(', ') || 'nothing'} · shown on{' '}
					{d.shown_on.join(', ') || 'no card yet'}
				</p>
				<ul className={styles.list}>
					{[...d.versions].reverse().map((v) => (
						<li
							key={v.version}
							style={{ flexDirection: 'column', alignItems: 'flex-start', gap: 4 }}
						>
							<span>
								<b>Version {v.version}</b>{' '}
								<span
									className={styles.tag}
									data-status={
										v.status === 'approved'
											? 'on'
											: v.status === 'draft'
												? 'not_configured'
												: 'off'
									}
								>
									{v.status === 'approved'
										? 'In force'
										: v.status === 'draft'
											? 'Proposed'
											: 'Retired'}
								</span>{' '}
								<span className={styles.muted}>
									{v.origin === 'seed'
										? 'shipped with the module'
										: `proposed by ${v.proposed_by ?? '—'} ${when(v.proposed_at)}`}
									{v.approver
										? ` · decided by ${v.approver} ${when(v.approved_at)}`
										: ''}
								</span>
							</span>
							<span>{v.readable}</span>
							{v.reason && <span className={styles.muted}>Reason: {v.reason}</span>}
							{v.diff.map((c) => (
								<span key={c.field} className={styles.muted}>
									{c.field}: {text(c.from)} → {text(c.to)}
								</span>
							))}
							{v.status === 'draft' && (
								<span className={styles.row}>
									<label className={styles.muted}>
										Owner{' '}
										<select
											className={styles.select}
											value={owner}
											onChange={(e) => setOwner(e.target.value)}
										>
											<option value="">
												{d.owner
													? `Keep ${d.owner}`
													: 'Choose the owner (required)'}
											</option>
											{people.map((p) => (
												<option key={p.user_id} value={p.user_id}>
													{p.name ?? p.email ?? p.user_id}
												</option>
											))}
										</select>
									</label>
									<button
										type="button"
										className={styles.primaryBtn}
										disabled={!owner && !d.owner}
										title={
											!owner && !d.owner
												? 'Name the owner before approving'
												: 'Approved by an administrator other than the proposer'
										}
										onClick={() => decide(v.version, 'approve')}
									>
										Approve
									</button>
									<button
										type="button"
										className={styles.pill}
										onClick={() => decide(v.version, 'reject')}
									>
										Turn down
									</button>
								</span>
							)}
						</li>
					))}
				</ul>
			</section>
			{d.compiled_example && (
				<details className={styles.panel}>
					<summary>The SQL the registry compiles (this month, as an example)</summary>
					<pre style={{ whiteSpace: 'pre-wrap', fontSize: 12 }}>{d.compiled_example}</pre>
				</details>
			)}
			{d.conflicts.length > 0 && (
				<section className={styles.panel} aria-label="Conflicts">
					<h2>Other sources</h2>
					<ConflictList items={d.conflicts} />
				</section>
			)}
			{!d.pending && (
				<Proposal
					key={d.version}
					d={d}
					onSaved={() => {
						load();
						onChanged();
					}}
					onError={setError}
				/>
			)}
			{reasonDialog}
		</div>
	);
}

export function AdminMetrics() {
	const [list, setList] = useState<Listing | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [open, setOpen] = useState<string | null>(null);
	const load = useCallback(() => {
		call<Listing>('/api/metrics')
			.then(setList)
			.catch((e: Error) => setError(plainError(e)));
	}, []);
	useEffect(load, [load]);
	const conflicts = list?.conflicts.filter((c) => c.severity === 'conflict') ?? [];
	return (
		<div className={styles.page}>
			<header className={styles.pageHead}>
				<div>
					<h1>Metrics</h1>
					<p>
						Each metric is defined once. The dashboards, the chat and the verification
						of figures all read the version in force. Two administrators: a change is
						approved by someone other than the person who proposed it, and an approved
						metric has a named owner.
					</p>
				</div>
			</header>
			{error && <p className={styles.error}>{error}</p>}
			{list && STORE[list.store] && <p className={styles.error}>{STORE[list.store]}</p>}
			{!list && !error && <div className={styles.skeleton} />}
			{list && conflicts.length > 0 && (
				<section className={styles.panel} aria-label="Conflicts">
					<h2>Defined differently elsewhere ({conflicts.length})</h2>
					<p className={styles.muted}>
						Not resolved silently: the registry&apos;s choice is shown next to what the
						other source says.
					</p>
					<ConflictList items={conflicts} />
				</section>
			)}
			{list && (
				<div className={styles.tableWrap}>
					<table className={styles.table}>
						<thead>
							<tr>
								<th>Metric</th>
								<th>Definition</th>
								<th>Version</th>
								<th>Owner</th>
							</tr>
						</thead>
						<tbody>
							{list.metrics.map((m) => (
								<tr key={m.id}>
									<td>
										<button
											type="button"
											className={styles.link}
											onClick={() => setOpen(open === m.id ? null : m.id)}
										>
											{m.name}
										</button>
										<div className={styles.muted}>
											{m.module} · {m.unit_label ?? m.currency ?? m.unit}
										</div>
									</td>
									<td>{m.definition}</td>
									<td>
										{m.version}{' '}
										<span
											className={styles.tag}
											data-status={m.in_force ? 'on' : 'not_configured'}
										>
											{m.in_force ? 'In force' : 'Proposed'}
										</span>
										{m.pending ? (
											<div className={styles.muted}>
												Version {m.pending} proposed
											</div>
										) : null}
									</td>
									<td>
										{m.owner ?? <span className={styles.muted}>not named</span>}
									</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
			)}
			{open && <MetricDetail key={open} id={open} onChanged={load} />}
			{list && list.conflicts.some((c) => c.severity === 'note') && (
				<details className={styles.panel}>
					<summary>
						Notes ({list.conflicts.filter((c) => c.severity === 'note').length})
					</summary>
					<ConflictList items={list.conflicts.filter((c) => c.severity === 'note')} />
				</details>
			)}
		</div>
	);
}
