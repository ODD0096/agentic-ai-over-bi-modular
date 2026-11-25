'use client';

/* Agent Store → Edit (owner, 20 Nov 2026): "I want to select data objects in the ontology or SQL sources here", and "a
   git version in edits — versioning for agents, tools and skills". DataRightsPicker narrows what an agent may read
   (the setting agent.<id>.data_objects, enforced by query_data: server/agent_data.py); VersionHistory lists the saved
   versions of an agent, skill or tool (server/versions.py): number, short hash, who, when, why and field by field what
   changed. */

import { useEffect, useMemo, useState } from 'react';
import S from './agentStudio.module.css';
import { adminBrowserService } from '@core/services/browser/admin';

type TableOpt = { id: string; schema: string; name: string; description: string };
type TermOpt = { id: string; name: string; description: string; tables: string[] };
type Options = { tables: TableOpt[]; ontology: TermOpt[] };

export function DataRightsPicker({
	value,
	onChange,
}: {
	value: string[];
	onChange: (v: string[]) => void;
}) {
	const [opts, setOpts] = useState<Options | null>(null);
	const [error, setError] = useState('');
	const [tab, setTab] = useState<'ontology' | 'tables'>('ontology');
	const [q, setQ] = useState('');
	useEffect(() => {
		adminBrowserService
			.listAgentDataObjects()
			.then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
			.then(setOpts)
			.catch(() => setError('The data objects could not be read.'));
	}, []);
	const picked = new Set(value);
	const flip = (id: string) =>
		onChange(picked.has(id) ? value.filter((x) => x !== id) : [...value, id]);
	const needle = q.trim().toLowerCase();
	const rows = useMemo(() => {
		if (!opts) return [];
		const list =
			tab === 'ontology'
				? opts.ontology.map((t) => ({
						id: t.id,
						label: t.name,
						sub: t.tables.join(', '),
					}))
				: opts.tables.map((t) => ({
						id: t.id,
						label: `${t.schema}.${t.name}`,
						sub: t.description,
					}));
		return list.filter((r) => !needle || `${r.label} ${r.sub}`.toLowerCase().includes(needle));
	}, [opts, tab, needle]);
	return (
		<fieldset className={S.pick}>
			<legend>
				Rights to data{' '}
				<small className={S.muted}>
					{value.length
						? `${value.length} picked: it reads only these and the tables behind them`
						: 'nothing picked: every catalogued table of the organisation'}
				</small>
			</legend>
			<div className={S.dataTabs} role="tablist" aria-label="Data objects">
				{(
					[
						['ontology', 'Ontology objects'],
						['tables', 'SQL sources'],
					] as const
				).map(([k, label]) => (
					<button
						key={k}
						type="button"
						role="tab"
						aria-selected={tab === k}
						className={tab === k ? S.tabOn : S.tab}
						onClick={() => setTab(k)}
					>
						{label}
						<span className={S.count}>
							{
								value.filter((v) =>
									v.startsWith(k === 'ontology' ? 'term:' : 'table:'),
								).length
							}
						</span>
					</button>
				))}
				{value.length ? (
					<button type="button" className={S.btn} onClick={() => onChange([])}>
						Clear
					</button>
				) : null}
			</div>
			<input
				className={S.dataSearch}
				value={q}
				onChange={(e) => setQ(e.target.value)}
				placeholder={tab === 'ontology' ? 'Search ontology objects' : 'Search tables'}
				aria-label="Search data objects"
			/>
			{error ? <p className={S.error}>{error}</p> : null}
			{!opts && !error ? <div className={S.skeleton} /> : null}
			<ul className={S.dataList}>
				{rows.map((r) => (
					<li key={r.id}>
						<label>
							<input
								type="checkbox"
								checked={picked.has(r.id)}
								onChange={() => flip(r.id)}
							/>
							<span>
								<b data-no-translate>{r.label}</b>
								{r.sub ? <small data-no-translate>{r.sub}</small> : null}
							</span>
						</label>
					</li>
				))}
			</ul>
		</fieldset>
	);
}

type Version = {
	version: number;
	sha: string;
	parent_sha: string | null;
	changes: Record<string, { before: unknown; after: unknown }>;
	by_user: string;
	by_name: string;
	reason: string;
	at: string;
};

const short = (v: unknown) => {
	const s = v === undefined || v === null ? '—' : typeof v === 'string' ? v : JSON.stringify(v);
	return s.length > 120 ? `${s.slice(0, 117)}…` : s;
};
const field = (k: string) => k.split('.').slice(-1)[0]!.replace(/_/g, ' ');

/** The saved versions of one agent, skill or tool, newest first, like a commit log. */
export function VersionHistory({ subject, refresh = 0 }: { subject: string; refresh?: number }) {
	const [rows, setRows] = useState<Version[] | null>(null);
	const [open, setOpen] = useState<string | null>(null);
	useEffect(() => {
		adminBrowserService
			.listVersions(new URLSearchParams({ subject }))
			.then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
			.then((d: { versions: Version[] }) => setRows(d.versions))
			.catch(() => setRows([]));
	}, [subject, refresh]);
	return (
		<section className={S.versions} aria-label="Version history">
			<h3 className={S.versionsTitle}>
				Version history{' '}
				<small className={S.muted}>
					{rows?.length ? `${rows.length} versions` : 'every save becomes a version'}
				</small>
			</h3>
			{rows === null ? <div className={S.skeleton} /> : null}
			{rows && !rows.length ? (
				<p className={S.muted}>No saved changes yet: the next save is version 1.</p>
			) : null}
			<ol className={S.versionList}>
				{(rows ?? []).map((v) => (
					<li key={v.sha}>
						<button
							type="button"
							className={S.versionRow}
							aria-expanded={open === v.sha}
							onClick={() => setOpen(open === v.sha ? null : v.sha)}
						>
							<code className={S.sha}>{v.sha}</code>
							<span>
								<b>v{v.version}</b> · {v.reason || 'no reason given'}
								<small>
									{v.by_name} ·{' '}
									{new Date(v.at).toLocaleString(undefined, {
										dateStyle: 'medium',
										timeStyle: 'short',
									})}{' '}
									· {Object.keys(v.changes).map(field).join(', ')}
								</small>
							</span>
						</button>
						{open === v.sha ? (
							<dl className={S.versionDiff}>
								{Object.entries(v.changes).map(([k, c]) => (
									<div key={k}>
										<dt>{field(k)}</dt>
										<dd>
											<del>{short(c.before)}</del>
											<ins>{short(c.after)}</ins>
										</dd>
									</div>
								))}
							</dl>
						) : null}
					</li>
				))}
			</ol>
		</section>
	);
}
