'use client';

/* Spaces → Exports (owner, 19 Nov 2026: "I want to find it again in Spaces under a tab"): every file the app made for
   you — chat answers as PDF, Word or PowerPoint, dashboard decks, designed decks, canvas pages — newest first, each
   with a download and the task it came with. */

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { fileSize } from '@components/work/ExportFileCard';
import styles from './canvas.module.css';
import { canvasBrowserService } from '@core/services/browser/canvas';

type ExportRow = {
	id: number;
	title: string;
	format: string;
	source: string;
	size: number;
	work_item_id: string | null;
	created_at: string;
	filename: string;
	/** The date the figures are for (the dashboard's period end), when the export knows it. */
	as_of: string | null;
	review_status: string;
	/** A dashboard export: what it was made from, so it can be made again as PDF or Excel. */
	params: { dashboards: string[]; period: string | null; filters: Record<string, string> } | null;
};

const REVIEW: Record<string, string> = {
	not_reviewed: 'Not reviewed',
	reviewed: 'Reviewed',
};

/** An absolute date and time, never "17h". */
function stamp(iso: string): string {
	const d = new Date(iso);
	if (Number.isNaN(d.getTime())) return iso;
	return new Intl.DateTimeFormat('en-GB', {
		day: 'numeric',
		month: 'short',
		year: 'numeric',
		hour: '2-digit',
		minute: '2-digit',
	}).format(d);
}

function asOf(iso: string): string {
	const d = new Date(`${iso.slice(0, 10)}T00:00:00Z`);
	if (Number.isNaN(d.getTime())) return iso;
	return new Intl.DateTimeFormat('en-GB', {
		day: 'numeric',
		month: 'short',
		year: 'numeric',
		timeZone: 'UTC',
	}).format(d);
}

/** The same dashboards, period and filters, as another format (made and kept as a new export). */
function againAs(p: NonNullable<ExportRow['params']>, fmt: 'pdf' | 'xlsx'): string {
	const q = new URLSearchParams({ dashboards: p.dashboards.join(',') });
	if (p.period) q.set('period', p.period);
	Object.entries(p.filters ?? {}).forEach(([k, v]) => q.set(k, v));
	return `/api/packs/export/${fmt}?${q.toString()}`;
}

const SOURCE: Record<string, string> = {
	chat: 'From chat',
	dashboard: 'Dashboard deck',
	designed_deck: 'Designed deck',
	report: 'Report',
	canvas: 'Canvas page',
};

export function ExportsList() {
	const [rows, setRows] = useState<ExportRow[] | null>(null);
	const [error, setError] = useState<string | null>(null);

	useEffect(() => {
		canvasBrowserService
			.listExports()
			.then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
			.then((d: { exports: ExportRow[] }) => setRows(d.exports))
			.catch(() => {
				setRows([]);
				setError('Your exports are not reachable right now.');
			});
	}, []);

	if (error) return <p className={styles.errMsg}>{error}</p>;
	if (rows === null)
		return (
			<div className="flex flex-col gap-2">
				{[0, 1, 2].map((i) => (
					<div key={i} className={styles.cardSkel} />
				))}
			</div>
		);
	if (!rows.length)
		return (
			<div className="flex flex-col items-center justify-center gap-2 rounded-[28px] border border-[var(--ff-border)] bg-[var(--ff-glass)] px-6 py-12 text-center">
				<h2 className="m-0 text-xl font-normal tracking-[-0.02em]">No exports yet</h2>
				<p className="m-0 max-w-[52ch] text-sm text-[var(--ff-fg-muted)]">
					When you export a chat answer, a dashboard deck or a page, the file is kept here
					and as a task under Work. Dashboard exports come as PowerPoint, PDF or Excel.
				</p>
			</div>
		);
	return (
		<ul className="m-0 flex list-none flex-col gap-2 p-0" aria-label="Exports">
			{rows.map((r) => (
				<li
					key={r.id}
					className="flex flex-wrap items-center gap-3 rounded-2xl border border-[var(--ff-border-subtle)] bg-[var(--ff-surface-2)] px-4 py-3 shadow-[var(--ff-shadow)] transition-transform duration-300 ease-[var(--ios-spring)] hover:-translate-y-0.5"
				>
					<span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[var(--ff-accent)] text-[11px] font-bold text-[var(--ff-on-accent,#1c1c1f)] uppercase">
						{r.format}
					</span>
					<span className="min-w-0 flex-1">
						<span
							className="block truncate font-semibold text-[var(--ff-title)]"
							title={r.title}
							data-no-translate
						>
							{r.title}
						</span>
						<span className="block text-xs text-[var(--ff-fg-muted)]">
							{SOURCE[r.source] ?? r.source} · {fileSize(r.size)} · made by you on{' '}
							{stamp(r.created_at)}
						</span>
						<span className="block text-xs text-[var(--ff-fg-muted)]">
							{r.as_of
								? `Data as of ${asOf(r.as_of)}`
								: 'Data as-of date not recorded'}{' '}
							· {REVIEW[r.review_status] ?? r.review_status}
						</span>
					</span>
					{r.work_item_id && (
						<Link
							href={`/work/items/${encodeURIComponent(r.work_item_id)}`}
							className={styles.ghostSm}
						>
							Open task
						</Link>
					)}
					{r.source === 'dashboard' &&
						r.params &&
						(['pdf', 'xlsx'] as const)
							.filter((f) => f !== r.format)
							.map((f) => (
								<a
									key={f}
									href={againAs(r.params!, f)}
									className={styles.ghostSm}
									title={`Make the same export as ${f === 'pdf' ? 'a PDF' : 'an Excel workbook'}`}
								>
									{f === 'pdf' ? 'As PDF' : 'As Excel'}
								</a>
							))}
					<a
						href={`/api/exports/${r.id}/file`}
						download={r.filename}
						className={styles.primary}
					>
						Download
					</a>
				</li>
			))}
		</ul>
	);
}
