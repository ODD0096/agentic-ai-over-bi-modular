'use client';

/* Versions of a custom dashboard and approval of changes (stored by the API, see dash_versions.py).
   A prompt that only adds parts is applied at once; one that changes or removes a part that is already on
   the dashboard waits here as a proposal: you see what it does, can preview it, and approve or reject it.
   History lists every version with its prompt; any version can be previewed and restored. */

import { useCallback, useEffect, useState } from 'react';
import styles from './eclRisk.module.css';
import type { CustomDash } from './CustomDashboards';
import { failText, plainError } from '@/lib/failText';

export type Part = { name: string; type: string; title: string };
export type Changes = { added: Part[]; changed: Part[]; removed: Part[] };
export type Version = {
	id: number;
	no: number;
	name: string;
	prompt: string;
	kind: 'create' | 'edit' | 'recompose' | 'restore';
	changes: Changes;
	status: 'applied' | 'pending' | 'rejected' | 'superseded';
	created_at: string;
	decided_at: string | null;
	source?: string;
};

const TYPE: Record<string, string> = {
	Bars: 'Bar chart',
	Line: 'Line chart',
	Donut: 'Donut chart',
	Table: 'Table',
	Kpis: 'Key figures',
	Kpi: 'Key figure',
	Callout: 'Note',
	Section: 'Section',
	Tabs: 'Tabs',
	Tab: 'Tab',
	Query: 'Data query',
	FilterBar: 'Filters',
	Filter: 'Filter',
};
const partLabel = (p: Part) =>
	`${TYPE[p.type] ?? p.type}${p.title && p.type !== 'Query' ? ` “${p.title}”` : ''}`;
const when = (s: string) =>
	new Date(s).toLocaleString('en-GB', {
		day: 'numeric',
		month: 'short',
		year: 'numeric',
		hour: '2-digit',
		minute: '2-digit',
	});
const STATUS: Record<Version['status'], string> = {
	applied: 'Applied',
	pending: 'Waiting for approval',
	rejected: 'Rejected',
	superseded: 'Replaced by a newer proposal',
};
const KIND: Record<Version['kind'], string> = {
	create: 'Created',
	edit: 'Changed with a prompt',
	recompose: 'Recomposed',
	restore: 'Restored',
};

async function call<T>(url: string, init?: RequestInit): Promise<T> {
	const res = await fetch(url, init);
	if (!res.ok) {
		const d = (await res.json().catch(() => ({}))) as { detail?: string };
		throw new Error(failText(res.status, d.detail));
	}
	return res.json() as Promise<T>;
}

export const versionsApi = {
	list: (id: number) =>
		call<{ versions: Version[]; pending: Version | null }>(
			`/api/ecl-dashboard/custom/${id}/versions`,
		),
	get: (id: number, v: number) => call<Version>(`/api/ecl-dashboard/custom/${id}/versions/${v}`),
	decide: (id: number, v: number, action: 'approve' | 'reject' | 'restore') =>
		call<{ record: CustomDash; version: Version }>(
			`/api/ecl-dashboard/custom/${id}/versions/${v}`,
			{
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ action }),
			},
		),
};

function ChangeList({ changes }: { changes: Changes }) {
	// a data query that comes or goes with a chart is part of that chart: name it only when it is all there is
	const shown = (parts: Part[]) =>
		parts.some((p) => p.type !== 'Query') ? parts.filter((p) => p.type !== 'Query') : parts;
	const rows: [string, string, Part[]][] = [
		['changed', 'Changes', shown(changes.changed)],
		['removed', 'Removes', shown(changes.removed)],
		['added', 'Adds', shown(changes.added)],
	];
	return (
		<ul className={styles.changeList}>
			{rows
				.filter(([, , parts]) => parts.length)
				.map(([k, label, parts]) => (
					<li key={k}>
						<span className={`${styles.changeTag} ${styles[`change_${k}`]}`}>
							{label}
						</span>
						{parts.map(partLabel).join(', ')}
					</li>
				))}
		</ul>
	);
}

/** A proposed change waiting for the person's approval. */
export function Proposal({
	dashId,
	pending,
	previewing,
	onPreview,
	onDecided,
}: {
	dashId: number;
	pending: Version;
	previewing: boolean;
	onPreview: (on: boolean) => void;
	onDecided: (record: CustomDash | null) => void;
}) {
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const decide = (action: 'approve' | 'reject') => {
		setBusy(true);
		setError(null);
		versionsApi
			.decide(dashId, pending.id, action)
			.then((r) => onDecided(action === 'approve' ? r.record : null))
			.catch((e: unknown) => setError(plainError(e)))
			.finally(() => setBusy(false));
	};
	return (
		<section
			className={styles.proposal}
			role="region"
			aria-label="Change waiting for your approval"
		>
			<div className={styles.proposalHead}>
				<p className={styles.proposalTitle}>
					This change alters what is already on the dashboard
				</p>
				<p className={styles.proposalAsk}>“{pending.prompt}”</p>
			</div>
			<ChangeList changes={pending.changes} />
			{error && <p className={styles.error}>{error}</p>}
			<div className={styles.proposalActions}>
				<button
					type="button"
					className={styles.limeBtn}
					disabled={busy}
					onClick={() => decide('approve')}
				>
					Approve and apply
				</button>
				<button
					type="button"
					className={styles.pill}
					disabled={busy}
					onClick={() => decide('reject')}
				>
					Reject
				</button>
				<button
					type="button"
					className={previewing ? styles.pillOn : styles.pill}
					aria-pressed={previewing}
					onClick={() => onPreview(!previewing)}
				>
					{previewing ? 'Showing the proposal' : 'Preview'}
				</button>
			</div>
		</section>
	);
}

/** Every version of the dashboard, newest first; preview or restore one. */
export function History({
	dashId,
	refresh,
	previewId,
	onPreview,
	onRestored,
	onClose,
}: {
	dashId: number;
	refresh: number;
	previewId: number | null;
	onPreview: (v: Version | null) => void;
	onRestored: (record: CustomDash) => void;
	onClose: () => void;
}) {
	const [versions, setVersions] = useState<Version[] | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState<number | null>(null);
	const load = useCallback(
		() =>
			versionsApi
				.list(dashId)
				.then((r) => setVersions(r.versions))
				.catch((e: unknown) => setError(plainError(e))),
		[dashId],
	);
	useEffect(() => {
		void load();
	}, [load, refresh]);
	const current = versions?.find((v) => v.status === 'applied')?.id;

	const preview = (v: Version) => {
		if (previewId === v.id) return onPreview(null);
		versionsApi
			.get(dashId, v.id)
			.then(onPreview)
			.catch((e: unknown) => setError(plainError(e)));
	};
	const restore = (v: Version) => {
		setBusy(v.id);
		versionsApi
			.decide(dashId, v.id, 'restore')
			.then((r) => {
				onPreview(null);
				onRestored(r.record);
				return load();
			})
			.catch((e: unknown) => setError(plainError(e)))
			.finally(() => setBusy(null));
	};

	return (
		<aside className={styles.history} aria-label="Version history">
			<div className={styles.historyHead}>
				<h3>Version history</h3>
				<button
					type="button"
					className={styles.historyClose}
					onClick={onClose}
					aria-label="Close the version history"
				>
					×
				</button>
			</div>
			{error && <p className={styles.error}>{error}</p>}
			{versions === null ? (
				<p className={styles.muted}>Loading…</p>
			) : (
				<ol className={styles.historyList}>
					{versions.map((v) => (
						<li
							key={v.id}
							className={previewId === v.id ? styles.historyOn : undefined}
						>
							<div className={styles.historyMeta}>
								<b>Version {v.no}</b>
								<span
									className={`${styles.statusChip} ${styles[`status_${v.status}`]}`}
								>
									{v.id === current ? 'Current' : STATUS[v.status]}
								</span>
							</div>
							<p className={styles.historyWhen}>
								{KIND[v.kind]} · {when(v.created_at)}
							</p>
							{v.prompt && <p className={styles.historyPrompt}>“{v.prompt}”</p>}
							{v.kind !== 'create' && <ChangeList changes={v.changes} />}
							<div className={styles.historyActions}>
								<button
									type="button"
									className={previewId === v.id ? styles.pillOn : styles.pill}
									aria-pressed={previewId === v.id}
									onClick={() => preview(v)}
								>
									{previewId === v.id ? 'Previewing' : 'Preview'}
								</button>
								{v.id !== current && v.status !== 'pending' && (
									<button
										type="button"
										className={styles.pill}
										disabled={busy != null}
										onClick={() => restore(v)}
									>
										{busy === v.id ? 'Restoring…' : 'Restore'}
									</button>
								)}
							</div>
						</li>
					))}
				</ol>
			)}
		</aside>
	);
}
