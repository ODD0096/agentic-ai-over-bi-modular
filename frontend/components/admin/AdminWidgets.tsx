'use client';

/* Admin → Widgets: the Widget Studio (Step 02 §7). Every definition with its lifecycle (draft → validated → published →
   superseded / retired), validation, usage and audit; a revision is proposed as a new immutable draft, validated by
   the server (allowlisted provider, registered metrics, closed filters, HR rule, live preview in your own scope),
   and published by an administrator who did not write it, with a reason. Retire and roll back move the published
   pointer; nothing is rewritten or deleted. Forecast widgets keep their own governed studio (Predictive Intelligence),
   embedded below; the AI Cockpit's Home widgets are managed in Admin → AI Cockpit. The legacy FP&A tiles are mapped
   in shadow mode (a report; no dashboard changes). */

import Link from 'next/link';
import { useCallback, useEffect, useState } from 'react';
import { getJson, sendJson } from '@/components/packs/tiles';
import { useReasonDialog } from '@/components/predict/ReasonDialog';
import { WidgetStudio } from '@/components/predict/WidgetStudio';
import type { AdminDefinition, AdminRegistry } from '@/types/widgets';
import styles from './admin.module.css';
import { WidgetPreviewGrid } from './WidgetPreviewGrid';
import { plainError } from '@/lib/failText';

const API = '/api/widgets';
const key = () =>
	`ui-${typeof crypto !== 'undefined' && 'randomUUID' in crypto ? crypto.randomUUID() : String(Date.now())}`;

const LIFECYCLE: Record<string, string> = {
	draft: 'Draft',
	validated: 'Validated',
	published: 'Published',
	superseded: 'Superseded',
	retired: 'Retired',
};

type Check = { id: string; ok: boolean; detail: string };
type Validation = { ok: boolean; status: string; checks: Check[]; revision: number };
type Change = { field: string; before: unknown; after: unknown };
type AuditEvent = {
	id: number;
	action: string;
	actor_id: string;
	actor_type: string;
	revision: number | null;
	reason: string | null;
	occurred_at: string;
};
type ImportReport = {
	mode: string;
	dashboards_scanned: number;
	counts: Record<string, number>;
	aliases_written: number;
	user_dashboards_changed: number;
};
type Parity = {
	compared: number;
	equal: number;
	with_figures: number;
	rows: { alias_key: string; adapter_status: string; legacy_status: string; equal: boolean }[];
};

function Detail({
	d,
	canPublish,
	askReason,
	onChanged,
	say,
}: {
	d: AdminDefinition;
	canPublish: boolean;
	askReason: (t: string, o?: { hint?: string; confirm?: string }) => Promise<string>;
	onChanged: () => void;
	say: (t: string, bad?: boolean) => void;
}) {
	const [validation, setValidation] = useState<Validation | null>(null);
	const [diff, setDiff] = useState<Change[] | null>(null);
	const [audit, setAudit] = useState<AuditEvent[] | null>(null);
	const [draft, setDraft] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const latest = d.latest_revision;
	const run = async (label: string, fn: () => Promise<unknown>, ok: string) => {
		setBusy(true);
		try {
			await fn();
			say(ok);
			onChanged();
		} catch (e) {
			if (!(e instanceof Error && e.message === 'Cancelled.'))
				say(`${label}: ${plainError(e)}`, true);
		} finally {
			setBusy(false);
		}
	};
	const earlier = d.revisions.filter(
		(r) => r.published_by && r.revision !== d.published_revision,
	);
	return (
		<section className={styles.panel} aria-label={`${d.logical_id} ${d.display_name}`}>
			<h2>
				{d.logical_id} · {d.display_name}
			</h2>
			<p className={styles.muted}>
				{d.business_question} Release: {d.release || '—'}. Provider {d.provider.ref} (
				{d.provider.kind}).
			</p>
			<div className={styles.tableWrap}>
				<table className={styles.table}>
					<thead>
						<tr>
							<th>Revision</th>
							<th>Status</th>
							<th>Origin</th>
							<th>Written by</th>
							<th>Published by · reason</th>
						</tr>
					</thead>
					<tbody>
						{d.revisions.map((r) => (
							<tr key={r.revision}>
								<td>{r.revision}</td>
								<td>{LIFECYCLE[r.status] ?? r.status}</td>
								<td>{r.origin === 'ai_draft' ? 'AI draft' : r.origin}</td>
								<td>{r.created_by}</td>
								<td>
									{r.published_by
										? `${r.published_by} · ${r.publish_reason ?? ''}`
										: '—'}
								</td>
							</tr>
						))}
					</tbody>
				</table>
			</div>
			<div className={styles.row}>
				<button
					type="button"
					className={styles.primaryBtn}
					disabled={busy}
					onClick={() =>
						void run(
							'Validation',
							async () =>
								setValidation(
									await sendJson<Validation>(
										`${API}/definitions/${d.logical_id}/validate`,
										'POST',
										{ revision: latest },
									),
								),
							`Revision ${latest} checked.`,
						)
					}
				>
					Validate revision {latest}
				</button>
				<button
					type="button"
					className={styles.pill}
					disabled={busy || !canPublish || d.latest_status !== 'validated'}
					title={
						!canPublish
							? 'Only an administrator publishes widgets.'
							: d.latest_status !== 'validated'
								? 'Validate the revision first.'
								: undefined
					}
					onClick={() =>
						void run(
							'Publish',
							async () => {
								const reason = await askReason(`Publish revision ${latest}`, {
									hint: 'Why this revision is ready (at least 5 characters). Four eyes: not your own revision.',
									confirm: 'Publish',
								});
								await sendJson(
									`${API}/definitions/${d.logical_id}/publish`,
									'POST',
									{
										revision: latest,
										expected_hash: d.latest_hash,
										reason,
										idempotency_key: key(),
									},
								);
							},
							`Revision ${latest} is published.`,
						)
					}
				>
					Publish revision {latest}
				</button>
				<button
					type="button"
					className={styles.pill}
					disabled={busy || !canPublish || d.retired || d.published_revision === null}
					onClick={() =>
						void run(
							'Retire',
							async () => {
								const reason = await askReason(`Retire ${d.display_name}`, {
									hint: `It leaves the library and new placements; ${d.usage.instances} saved instance(s) and historic references keep resolving.`,
									confirm: 'Retire',
								});
								await sendJson(
									`${API}/definitions/${d.logical_id}/retire`,
									'POST',
									{
										reason,
										idempotency_key: key(),
									},
								);
							},
							`${d.display_name} is retired.`,
						)
					}
				>
					Retire
				</button>
				{earlier.map((r) => (
					<button
						key={r.revision}
						type="button"
						className={styles.pill}
						disabled={busy || !canPublish}
						onClick={() =>
							void run(
								'Roll back',
								async () => {
									const reason = await askReason(
										`Roll back to revision ${r.revision}`,
										{ confirm: 'Roll back' },
									);
									await sendJson(
										`${API}/definitions/${d.logical_id}/rollback`,
										'POST',
										{ to_revision: r.revision, reason, idempotency_key: key() },
									);
								},
								`Revision ${r.revision} is published again.`,
							)
						}
					>
						Roll back to {r.revision}
					</button>
				))}
				{d.published_revision !== null && d.published_revision !== latest && (
					<button
						type="button"
						className={styles.pill}
						onClick={() =>
							getJson<{ changes: Change[] }>(
								`${API}/definitions/${d.logical_id}/diff?a=${d.published_revision}&b=${latest}`,
							)
								.then((x) => setDiff(x.changes))
								.catch((e: Error) => say(e.message, true))
						}
					>
						Compare {d.published_revision} with {latest}
					</button>
				)}
				<button
					type="button"
					className={styles.pill}
					onClick={() =>
						getJson<{ events: AuditEvent[] }>(
							`${API}/definitions/${d.logical_id}/audit`,
						)
							.then((x) => setAudit(x.events))
							.catch((e: Error) => say(e.message, true))
					}
				>
					Audit trail
				</button>
				<button
					type="button"
					className={styles.pill}
					onClick={() =>
						getJson<{ revisions: { revision: number; content: unknown }[] }>(
							`${API}/definitions/${d.logical_id}/revisions`,
						)
							.then((st) =>
								setDraft(
									JSON.stringify(
										st.revisions[st.revisions.length - 1]?.content ?? {},
										null,
										2,
									),
								),
							)
							.catch((e: Error) => say(e.message, true))
					}
				>
					Propose a revision
				</button>
			</div>
			<p className={styles.muted}>
				Used by {d.usage.instances} saved instance(s) ({d.usage.pinned_instances} pinned),{' '}
				{Object.values(d.usage.placements).reduce((a, b) => a + b, 0)} placement(s),{' '}
				{d.usage.legacy_aliases} recorded legacy alias(es).
			</p>
			{validation && (
				<ul className={styles.list} aria-label="Validation report">
					<li>
						<b>
							Revision {validation.revision}:{' '}
							{validation.ok ? 'passes' : 'does not pass'}
						</b>
					</li>
					{validation.checks.map((c) => (
						<li key={c.id}>
							<span className={styles.tag}>{c.ok ? 'Pass' : 'Fail'}</span> {c.id} ·{' '}
							<span className={styles.muted}>{c.detail}</span>
						</li>
					))}
				</ul>
			)}
			{diff && (
				<ul className={styles.list} aria-label="Changes">
					{diff.length === 0 && <li className={styles.muted}>No difference.</li>}
					{diff.map((c) => (
						<li key={c.field}>
							<b>{c.field}</b>{' '}
							<span className={styles.muted}>
								{JSON.stringify(c.before)} → {JSON.stringify(c.after)}
							</span>
						</li>
					))}
				</ul>
			)}
			{audit && (
				<ul className={styles.list} aria-label="Audit trail">
					{audit.length === 0 && <li className={styles.muted}>No event yet.</li>}
					{audit.map((e) => (
						<li key={e.id}>
							{e.occurred_at.slice(0, 16).replace('T', ' ')} · <b>{e.action}</b>
							{e.revision ? ` r${e.revision}` : ''} · {e.actor_id}
							{e.actor_type !== 'human' ? ` (${e.actor_type})` : ''}
							{e.reason ? ` · ${e.reason}` : ''}
						</li>
					))}
				</ul>
			)}
			{draft !== null && (
				<div>
					<p className={styles.muted}>
						A new revision is an immutable draft: change the definition below (no SQL,
						markup or module paths; only allowlisted providers and registered metrics),
						save, then validate.
					</p>
					<textarea
						className={styles.textarea}
						rows={14}
						value={draft}
						onChange={(e) => setDraft(e.target.value)}
						aria-label="Definition of the new revision"
					/>
					<div className={styles.row}>
						<button
							type="button"
							className={styles.primaryBtn}
							disabled={busy}
							onClick={() =>
								void run(
									'Save revision',
									async () => {
										const definition = JSON.parse(draft) as unknown;
										await sendJson(
											`${API}/definitions/${d.logical_id}/revisions`,
											'POST',
											{ definition, idempotency_key: key() },
										);
										setDraft(null);
									},
									'A new draft revision is saved.',
								)
							}
						>
							Save as a new draft
						</button>
						<button
							type="button"
							className={styles.pill}
							onClick={() => setDraft(null)}
						>
							Cancel
						</button>
					</div>
				</div>
			)}
		</section>
	);
}

function Migration({ say }: { say: (t: string, bad?: boolean) => void }) {
	const [report, setReport] = useState<ImportReport | null>(null);
	const [parity, setParity] = useState<Parity | null>(null);
	const [busy, setBusy] = useState(false);
	const go = async (fn: () => Promise<void>) => {
		setBusy(true);
		try {
			await fn();
		} catch (e) {
			say(plainError(e), true);
		} finally {
			setBusy(false);
		}
	};
	return (
		<section className={styles.panel} aria-label="Legacy migration">
			<h2>Legacy FP&amp;A tiles</h2>
			<p className={styles.muted}>
				Every old FP&amp;A tile has a canonical destination (generated from the code; see
				docs/widgets/LEGACY_FP_AND_A_WIDGET_MAPPING.md). The import reads your
				organisation’s personal dashboards and reports how their FP&amp;A tiles map — it
				changes no dashboard. Parity compares each mapped tile with its widget in your own
				FP&amp;A scope.
			</p>
			<div className={styles.row}>
				<button
					type="button"
					className={styles.pill}
					disabled={busy}
					onClick={() =>
						void go(async () =>
							setReport(
								await sendJson<ImportReport>(
									`${API}/migrations/legacy-import`,
									'POST',
									{
										apply: false,
									},
								),
							),
						)
					}
				>
					Map personal dashboards (dry run)
				</button>
				<button
					type="button"
					className={styles.pill}
					disabled={busy}
					onClick={() =>
						void go(async () =>
							setReport(
								await sendJson<ImportReport>(
									`${API}/migrations/legacy-import`,
									'POST',
									{
										apply: true,
										idempotency_key: key(),
									},
								),
							),
						)
					}
				>
					Record the alias map
				</button>
				<button
					type="button"
					className={styles.primaryBtn}
					disabled={busy}
					onClick={() =>
						void go(async () =>
							setParity(await getJson<Parity>(`${API}/migrations/legacy-parity`)),
						)
					}
				>
					Check parity
				</button>
			</div>
			{report && (
				<p className={styles.muted}>
					{report.mode === 'applied' ? 'Recorded' : 'Dry run'}:{' '}
					{report.dashboards_scanned} personal dashboard(s) read,{' '}
					{Object.entries(report.counts)
						.map(([k, v]) => `${v} ${k.toLowerCase().replace(/_/g, ' ')}`)
						.join(', ') || 'no FP&A tile on them'}
					; {report.aliases_written} alias row(s) written;{' '}
					{report.user_dashboards_changed} dashboard(s) changed.
				</p>
			)}
			{parity && (
				<>
					<p className={styles.muted}>
						{parity.equal} of {parity.compared} mapped tiles equal their widget (
						{parity.with_figures} with figures in your scope).
					</p>
					<div className={styles.tableWrap}>
						<table className={styles.table}>
							<thead>
								<tr>
									<th>Legacy tile</th>
									<th>Legacy</th>
									<th>Widget</th>
									<th>Equal</th>
								</tr>
							</thead>
							<tbody>
								{parity.rows.map((r) => (
									<tr key={r.alias_key}>
										<td>{r.alias_key.replace('budgeting_fpa:fpa:', '')}</td>
										<td>{r.legacy_status}</td>
										<td>{r.adapter_status}</td>
										<td>{r.equal ? 'Yes' : 'No'}</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
				</>
			)}
		</section>
	);
}

export function AdminWidgets() {
	const [reg, setReg] = useState<AdminRegistry | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [sel, setSel] = useState<string | null>(null);
	// the registry as live previews (owner, 19 Nov 2026) or as the table
	const [view, setView] = useState<'previews' | 'table'>('previews');
	const [toast, setToast] = useState<{ text: string; bad: boolean } | null>(null);
	const { askReason, reasonDialog } = useReasonDialog();
	const load = useCallback(() => {
		getJson<AdminRegistry>(`${API}/admin/definitions`)
			.then((r) => {
				setReg(r);
				setError(null);
			})
			.catch((e: Error) => setError(plainError(e)));
	}, []);
	useEffect(load, [load]);
	const say = (text: string, bad = false) => {
		setToast({ text, bad });
		setTimeout(() => setToast(null), 6000);
	};
	const current = reg?.definitions.find((d) => d.logical_id === sel) ?? null;
	return (
		<div className={styles.page}>
			{reasonDialog}
			<header className={styles.pageHead}>
				<div>
					<h1>Widgets</h1>
					<p>
						The governed widget registry: definitions, revisions, validation,
						publication and where each widget is used. Publication needs a reason and
						{reg?.policy.four_eyes
							? ' another administrator than the author'
							: ' an administrator'}
						. People find published widgets in the{' '}
						<Link href="/widgets">Widget library</Link>; Home’s widgets are in{' '}
						<Link href="/admin/cockpit">AI Cockpit</Link>.
					</p>
				</div>
			</header>
			{toast && (
				<p className={toast.bad ? styles.error : styles.muted} role="status">
					{toast.text}
				</p>
			)}
			{error && <p className={styles.error}>{error}</p>}
			<section className={styles.panel} aria-label="Registry overview">
				<div className={styles.registryHead}>
					<h2>Registry</h2>
					<div className={styles.viewSwitch} role="tablist" aria-label="Registry view">
						{(['previews', 'table'] as const).map((v) => (
							<button
								key={v}
								type="button"
								role="tab"
								aria-selected={view === v}
								className={view === v ? styles.pillOn : styles.pill}
								onClick={() => setView(v)}
							>
								{v === 'previews' ? 'Previews' : 'Table'}
							</button>
						))}
					</div>
				</div>
				{view === 'previews' && (
					<WidgetPreviewGrid
						definitions={reg?.definitions ?? []}
						selected={sel}
						onOpen={(id) => setSel(sel === id ? null : id)}
					/>
				)}
				<div className={styles.tableWrap} hidden={view !== 'table'}>
					<table className={styles.table}>
						<thead>
							<tr>
								<th>Widget</th>
								<th>Published</th>
								<th>Latest</th>
								<th>Validation</th>
								<th>Used by</th>
								<th />
							</tr>
						</thead>
						<tbody>
							{(reg?.definitions ?? []).map((d) => (
								<tr key={d.logical_id}>
									<td>
										<b>{d.logical_id}</b> {d.display_name}
										<div className={styles.muted}>{d.release}</div>
									</td>
									<td>
										{d.retired
											? 'Retired'
											: d.published_revision
												? `Revision ${d.published_revision}`
												: 'Not published'}
									</td>
									<td>
										{d.latest_revision} ·{' '}
										{LIFECYCLE[d.latest_status] ?? d.latest_status}
										{d.latest_origin === 'ai_draft' ? ' · AI draft' : ''}
									</td>
									<td>{d.validation ? d.validation.status : '—'}</td>
									<td>
										{d.usage.instances} saved ·{' '}
										{Object.values(d.usage.placements).reduce(
											(a, b) => a + b,
											0,
										)}{' '}
										placed
									</td>
									<td>
										<button
											type="button"
											className={
												sel === d.logical_id ? styles.pillOn : styles.pill
											}
											onClick={() =>
												setSel(sel === d.logical_id ? null : d.logical_id)
											}
										>
											{sel === d.logical_id ? 'Close' : 'Open'}
										</button>
									</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
			</section>
			{current && (
				<Detail
					key={`${current.logical_id}-${current.latest_revision}-${current.published_revision}`}
					d={current}
					canPublish={!!reg?.me.can_publish}
					askReason={askReason}
					onChanged={load}
					say={say}
				/>
			)}
			<section className={styles.panel} aria-label="Reserved catalog">
				<h2>Reserved for later processes</h2>
				<p className={styles.muted}>
					Manifest entries only: not discoverable and never resolved to a figure until
					their process is built.
				</p>
				<ul className={styles.list}>
					{(reg?.reserved ?? []).map((r) => (
						<li key={r.logical_id}>
							<b>{r.logical_id}</b> {r.display_name}{' '}
							<span className={styles.muted}>
								· {r.first_process}
								{r.note ? ` · ${r.note}` : ''}
							</span>
						</li>
					))}
				</ul>
			</section>
			{reg?.me.can_publish && <Migration say={say} />}
			{reg?.me.can_publish && (
				<section className={styles.panel} aria-label="Forecast widgets">
					<h2>Forecast widgets</h2>
					<p className={styles.muted}>
						Approved forecasts are published with their own governance (Predictive
						Intelligence): only an approved model with an official run can be shown.
					</p>
					<WidgetStudio
						who={(id?: string) => id ?? '—'}
						askReason={askReason}
						onDone={(t) => say(t)}
						onError={(t) => say(t, true)}
					/>
				</section>
			)}
		</div>
	);
}
