'use client';

/* The organisation's AI library in the admin console: Tools (what the platform can do, with the skills each uses),
   Skills (built-in and the organisation's own, approved before use) and Prompts (the AI pipeline's system prompts,
   with the organisation's own versions). A tool is code; what it writes (content skill) and how it looks (format
   skill) come from skills. Every change asks for a reason and is kept in the audit trail. */

import { PageHeader, humanize, moduleName } from '@/components/work/ui';
import { useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { useReasonDialog } from '@/components/predict/ReasonDialog';
import { MigrateOverrides, PromptRevisions, TopLayer } from '@/components/admin/AgentGovernance';
import styles from './admin.module.css';
import { failText, plainError } from '@/lib/failText';

/** Text for finance administrators: no internal decision references such as "(ADR-14)" (audit AD7). */
const plain = (t: string | null | undefined): string =>
	(t ?? '').replace(/\s*\((?:ADR|D)-\d+\)/g, '');
/** A source or module id as a name: "budgeting_fpa" → "Budgeting & FP&A", "analysis" → "Analysis". */
const sourceName = (id: string): string => (/^[a-z0-9_]+$/.test(id) ? moduleName(id) : id);
/** A list of ids (prompt users, tools) as names. */
const names = (ids: string[]): string =>
	ids.map((i) => (/^[a-z0-9_.:-]+$/.test(i) && /[_.:]/.test(i) ? humanize(i) : i)).join(', ');
const MONO: React.CSSProperties = {
	fontFamily: 'var(--font-geist-mono), ui-monospace, monospace',
	fontSize: 11,
};
const KIND: Record<string, string> = { content: 'Content skill', format: 'Format skill' };

type Tool = {
	id: string;
	title: string;
	authority: string;
	description: string;
	slots: ('content' | 'format')[];
	prompts: string[];
	where: string;
	fixed?: boolean;
	enabled: boolean;
	content_skill: string | null;
	format_skill: string | null;
	content_name: string | null;
	format_name: string | null;
	changed_at: string | null;
	reason: string | null;
};
type Skill = {
	ref: string;
	id?: number;
	name: string;
	kind: 'content' | 'format';
	tools: string[];
	body: string;
	settings: Record<string, string | boolean>;
	status: string;
	builtin: boolean;
	source: string;
	version?: number;
	approved_at?: string | null;
	reason?: string | null;
};
type PromptRow = {
	key: string;
	name: string;
	source: string;
	in_use: boolean;
	used_by: string[];
	/** other prompts with the same name (flagged, never hidden) */
	duplicates?: string[];
	/** nothing uses it */
	orphan?: boolean;
	overridden: boolean;
	version: number;
	at: string | null;
	reason: string | null;
	/* Step 03: the governed revision state */
	critical?: boolean | null;
	locked?: boolean | null;
	agents?: string[];
	active_revision?: number | null;
	active_revision_id?: string | null;
	open_revisions?: number;
	revisions?: number;
};
type Capability = {
	id: string;
	tool_id: string;
	title: string;
	what: string;
	authority: string;
	when: string;
	chat_only: boolean;
	refused_origins: string[];
	rule_fixed: boolean;
	limits: string[];
	status: 'on' | 'off' | 'not_configured' | 'switched_off';
	status_reason: string;
	enabled_for_organisation: boolean;
	usage: { calls: number; denied: number; last_used: string | null };
};
type Library = {
	organisation: string;
	tools: Tool[];
	capabilities?: Capability[];
	skills: Skill[];
	prompts: PromptRow[];
	format_fields: Record<string, string>;
	format_defaults: Record<string, string | boolean>;
};

async function call<T>(
	url: string,
	method: 'GET' | 'PUT' | 'POST' = 'GET',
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
		throw new Error(failText(r.status, d.detail));
	}
	return r.json();
}

function useLibrary(): [
	Library | null,
	(l: Library) => void,
	string | null,
	(e: string | null) => void,
] {
	const [lib, setLib] = useState<Library | null>(null);
	const [error, setError] = useState<string | null>(null);
	useEffect(() => {
		call<Library>('/api/packs/admin/library')
			.then(setLib)
			.catch((e: Error) => setError(plainError(e)));
	}, []);
	return [lib, setLib, error, setError];
}

const when = (iso: string | null | undefined) =>
	iso
		? new Date(iso).toLocaleDateString('en-GB', {
				day: 'numeric',
				month: 'short',
				year: 'numeric',
			})
		: '';

const AUTHORITY: Record<string, string> = {
	read: 'reads data',
	produce: 'makes a file',
	propose: 'proposes; a person decides',
};

function Head({ title, children }: { title: string; children: React.ReactNode }) {
	return <PageHeader title={title} sub={children} />;
}

// ----------------------------------------------------------------------------------------------- tools

function ToolCard({
	t,
	skills,
	onSave,
}: {
	t: Tool;
	skills: Skill[];
	onSave: (patch: Record<string, unknown>, title: string) => Promise<void>;
}) {
	const [content, setContent] = useState(t.content_skill ?? '');
	const [format, setFormat] = useState(t.format_skill ?? '');
	const usable = (kind: string) =>
		skills.filter(
			(s) =>
				s.kind === kind && s.tools.includes(t.id) && (s.builtin || s.status === 'approved'),
		);
	const changed = content !== (t.content_skill ?? '') || format !== (t.format_skill ?? '');
	return (
		<article className={styles.panel} aria-label={t.title}>
			<div className={styles.row} style={{ justifyContent: 'space-between' }}>
				<div>
					<h2>
						{t.title}
						<span className={styles.tag} style={{ marginLeft: 8 }}>
							{AUTHORITY[t.authority] ?? t.authority}
						</span>
					</h2>
					<p className={styles.muted}>{plain(t.description)}</p>
					<p className={styles.muted}>Where: {plain(t.where)}</p>
				</div>
				{!t.fixed && (
					<button
						type="button"
						className={t.enabled ? styles.pillOn : styles.pill}
						aria-pressed={t.enabled}
						onClick={() =>
							onSave(
								{ enabled: !t.enabled },
								`${t.enabled ? 'Switch off' : 'Switch on'} ${t.title}`,
							)
						}
					>
						{t.enabled ? 'On' : 'Off'}
					</button>
				)}
			</div>
			{t.slots.length > 0 && (
				<div className={styles.row} style={{ gap: 14 }}>
					{t.slots.includes('content') && (
						<label className={styles.muted}>
							Content skill{' '}
							<select
								className={styles.select}
								value={content}
								onChange={(e) => setContent(e.target.value)}
							>
								<option value="">None (the computed text)</option>
								{usable('content').map((s) => (
									<option key={s.ref} value={s.ref}>
										{s.name}
										{s.builtin ? '' : ' · your organisation'}
									</option>
								))}
							</select>
						</label>
					)}
					{t.slots.includes('format') && (
						<label className={styles.muted}>
							Format skill{' '}
							<select
								className={styles.select}
								value={format}
								onChange={(e) => setFormat(e.target.value)}
							>
								<option value="">Storyline (default)</option>
								{usable('format')
									.filter((s) => s.ref !== 'builtin:format:storyline')
									.map((s) => (
										<option key={s.ref} value={s.ref}>
											{s.name}
											{s.builtin ? '' : ' · your organisation'}
										</option>
									))}
							</select>
						</label>
					)}
					<button
						type="button"
						className={styles.primaryBtn}
						disabled={!changed}
						onClick={() =>
							onSave(
								{ content_skill: content, format_skill: format },
								`Set the skills of ${t.title}`,
							)
						}
					>
						Save skills
					</button>
				</div>
			)}
			<div className={styles.row} style={{ gap: 12 }}>
				{t.prompts.length > 0 && (
					<span className={styles.muted}>
						Prompts:{' '}
						{t.prompts.map((p) => (
							<Link
								key={p}
								className={styles.link}
								href={`/admin/prompts?q=${encodeURIComponent(p.replace('*/', ''))}`}
								style={{ marginRight: 8 }}
							>
								{p.replace('*/', '')}
							</Link>
						))}
					</span>
				)}
				{t.changed_at && (
					<span className={styles.muted}>
						Changed {when(t.changed_at)}
						{t.reason ? `: ${t.reason}` : ''}
					</span>
				)}
			</div>
		</article>
	);
}

const ORIGIN: Record<string, string> = {
	direct_api: 'direct API calls',
	proactive: 'proactive agents',
	background: 'background work',
	scheduled: 'scheduled jobs',
	tile_analysis: 'tile analyses',
	refresh: 'refresh workers',
	agent_pipeline: 'other agents and pipelines',
};
const STATUS: Record<Capability['status'], string> = {
	on: 'Available',
	off: 'Off',
	not_configured: 'Not configured',
	switched_off: 'Switched off',
};

/** A Chief of Staff harness capability: what it does, when it may run, its limits, status and usage (from the gateway). */
function CapabilityCard({
	c,
	onSave,
}: {
	c: Capability;
	onSave: (patch: Record<string, unknown>, title: string) => Promise<void>;
}) {
	const u = c.usage;
	return (
		<article className={styles.panel} aria-label={c.title}>
			<div
				className={styles.row}
				style={{ justifyContent: 'space-between', alignItems: 'flex-start' }}
			>
				<div style={{ minWidth: 0, flex: '1 1 260px' }}>
					<h2>
						{c.title}
						<span className={styles.tag} style={{ marginLeft: 8 }}>
							{AUTHORITY[c.authority] ?? c.authority}
						</span>
					</h2>
					<p className={styles.muted} style={MONO} data-no-translate>
						{c.tool_id || c.id}
					</p>
					<p className={styles.muted}>{plain(c.what)}</p>
				</div>
				<button
					type="button"
					className={c.enabled_for_organisation ? styles.pillOn : styles.pill}
					aria-pressed={c.enabled_for_organisation}
					aria-label={`${c.enabled_for_organisation ? 'Switch off' : 'Allow'} ${c.title} for your organisation`}
					onClick={() =>
						onSave(
							{ enabled: !c.enabled_for_organisation },
							`${c.enabled_for_organisation ? 'Switch off' : 'Allow again'} ${c.title} for your organisation`,
						)
					}
				>
					{c.enabled_for_organisation ? 'On' : 'Off'}
				</button>
			</div>
			<ul className={styles.list}>
				<li>
					<span className={styles.muted}>When it may run</span>
					<span style={{ textAlign: 'right', maxWidth: '68%' }}>{plain(c.when)}</span>
				</li>
				{c.refused_origins.length > 0 && (
					<li>
						<span className={styles.muted}>Always refused for</span>
						<span style={{ textAlign: 'right', maxWidth: '68%' }}>
							{c.refused_origins.map((o) => ORIGIN[o] ?? o).join(', ')}
							{c.rule_fixed
								? '. This rule is fixed: it cannot be loosened here.'
								: ''}
						</span>
					</li>
				)}
				<li>
					<span className={styles.muted}>Status</span>
					<span style={{ textAlign: 'right', maxWidth: '68%' }}>
						<span className={styles.tag} data-status={c.status}>
							{STATUS[c.status]}
						</span>
						{c.status !== 'on' && (
							<span className={styles.muted}> {plain(c.status_reason)}</span>
						)}
					</span>
				</li>
				<li>
					<span className={styles.muted}>Limits</span>
					<span style={{ textAlign: 'right', maxWidth: '68%' }}>
						{c.limits.map(plain).join(' · ')}
					</span>
				</li>
				<li>
					<span className={styles.muted}>Use in your organisation</span>
					<span className={styles.num} style={{ textAlign: 'right' }}>
						{u.calls
							? `${u.calls} ${u.calls === 1 ? 'call' : 'calls'} · ${u.denied} refused · last used ${when(u.last_used)}`
							: 'Not used yet'}
					</span>
				</li>
			</ul>
		</article>
	);
}

export function AdminTools() {
	const [lib, setLib, error, setError] = useLibrary();
	const [version, setVersion] = useState(0);
	const { askReason, reasonDialog } = useReasonDialog();
	const save = async (id: string, patch: Record<string, unknown>, title: string) => {
		setError(null);
		try {
			const reason = await askReason(title, { confirm: 'Save' });
			setLib(
				await call<Library>(`/api/packs/admin/library/tools/${id}`, 'PUT', {
					...patch,
					reason,
				}),
			);
			setVersion((n) => n + 1);
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') setError((e as Error).message);
		}
	};
	return (
		<div className={styles.page}>
			<Head title="Tools">
				What Frontier Finance can do for people in{' '}
				{lib?.organisation ?? 'your organisation'}. A tool is the same for every
				organisation; what it writes comes from its content skill and how it looks from its
				format skill. Switch a tool off and nobody can run it.
			</Head>
			{error && <p className={styles.error}>{error}</p>}
			{!lib && !error && <div className={styles.skeleton} />}
			{lib?.tools.map((t) => (
				<ToolCard
					key={`${t.id}-${version}`}
					t={t}
					skills={lib.skills}
					onSave={(p, title) => save(t.id, p, title)}
				/>
			))}
			{lib && (lib.capabilities?.length ?? 0) > 0 && (
				<section
					aria-label="Chief of Staff capabilities"
					style={{ display: 'flex', flexDirection: 'column', gap: 10 }}
				>
					<header className={styles.pageHead}>
						<h2 style={{ margin: 0, fontSize: 15 }}>Chief of Staff capabilities</h2>
						<p className={styles.muted}>
							What the Chief of Staff may call, through one gateway that checks every
							call. Switch one off and the gateway refuses it for everyone in{' '}
							{lib.organisation}; switching it on again never loosens a rule. Use is
							counted from the call log, without any content.
						</p>
					</header>
					{lib.capabilities!.map((c) => (
						<CapabilityCard
							key={`${c.id}-${version}`}
							c={c}
							onSave={(p, title) => save(encodeURIComponent(c.tool_id), p, title)}
						/>
					))}
				</section>
			)}
			{reasonDialog}
		</div>
	);
}

// ----------------------------------------------------------------------------------------------- skills

type Draft = {
	id?: number;
	name: string;
	kind: 'content' | 'format';
	tools: string[];
	body: string;
	settings: Record<string, string | boolean>;
};

function SkillEditor({
	d,
	lib,
	onCancel,
	onSave,
}: {
	d: Draft;
	lib: Library;
	onCancel: () => void;
	onSave: (d: Draft) => void;
}) {
	const [x, setX] = useState<Draft>(d);
	const tools = lib.tools.filter((t) => t.slots.includes(x.kind));
	const set = (k: string, v: string | boolean) =>
		setX((p) => ({ ...p, settings: { ...p.settings, [k]: v } }));
	return (
		<section className={styles.panel} aria-label={x.id ? 'Change skill' : 'New skill'}>
			<h2>{x.id ? `Change “${d.name}”` : 'New skill'}</h2>
			<p className={styles.muted}>
				Saving makes it a draft; a tool uses it only after an administrator approves it.
			</p>
			<div className={styles.row} style={{ gap: 14 }}>
				<label className={styles.muted}>
					Name{' '}
					<input
						className={styles.select}
						style={{ width: 260 }}
						value={x.name}
						onChange={(e) => setX({ ...x, name: e.target.value })}
					/>
				</label>
				<label className={styles.muted}>
					Kind{' '}
					<select
						className={styles.select}
						value={x.kind}
						onChange={(e) => {
							const kind = e.target.value as Draft['kind'];
							setX({
								...x,
								kind,
								tools: [],
								settings: kind === 'format' ? { ...lib.format_defaults } : {},
							});
						}}
					>
						<option value="content">Content: what to say, in which voice</option>
						<option value="format">Format: layout, colours and fonts</option>
					</select>
				</label>
			</div>
			<div className={styles.row}>
				<span className={styles.muted}>For</span>
				{tools.map((t) => (
					<button
						key={t.id}
						type="button"
						className={x.tools.includes(t.id) ? styles.pillOn : styles.pill}
						aria-pressed={x.tools.includes(t.id)}
						onClick={() =>
							setX({
								...x,
								tools: x.tools.includes(t.id)
									? x.tools.filter((i) => i !== t.id)
									: [...x.tools, t.id],
							})
						}
					>
						{t.title}
					</button>
				))}
			</div>
			{x.kind === 'format' && (
				<div className={styles.row} style={{ gap: 14 }}>
					{Object.entries(lib.format_fields).map(([k, label]) => {
						const v = x.settings[k] ?? lib.format_defaults[k];
						if (typeof lib.format_defaults[k] === 'boolean')
							return (
								<label key={k} className={styles.muted}>
									<input
										type="checkbox"
										checked={Boolean(v)}
										onChange={(e) => set(k, e.target.checked)}
									/>{' '}
									{label}
								</label>
							);
						if (k.startsWith('accent'))
							return (
								<label key={k} className={styles.muted}>
									{label}{' '}
									<input
										type="color"
										value={String(v)}
										onChange={(e) => set(k, e.target.value.toUpperCase())}
										aria-label={label}
									/>{' '}
									{String(v)}
								</label>
							);
						return (
							<label key={k} className={styles.muted}>
								{label}{' '}
								<select
									className={styles.select}
									value={String(v)}
									onChange={(e) => set(k, e.target.value)}
								>
									{[
										'Arial',
										'Calibri',
										'Georgia',
										'Helvetica',
										'Times New Roman',
										'Segoe UI',
										'Garamond',
									].map((f) => (
										<option key={f}>{f}</option>
									))}
								</select>
							</label>
						);
					})}
				</div>
			)}
			<label
				className={styles.muted}
				style={{ display: 'flex', flexDirection: 'column', gap: 6 }}
			>
				{x.kind === 'content' ? 'Instruction' : 'Notes (optional)'}
				<textarea
					className={styles.textarea}
					rows={x.kind === 'content' ? 9 : 3}
					value={x.body}
					onChange={(e) => setX({ ...x, body: e.target.value })}
					placeholder={
						x.kind === 'content'
							? 'E.g. Write for the executive committee: lead with the money effect, one sentence per finding, name the owner of each action.'
							: 'What this format is for.'
					}
				/>
			</label>
			<div className={styles.row} style={{ justifyContent: 'flex-end' }}>
				<button type="button" className={styles.pill} onClick={onCancel}>
					Cancel
				</button>
				<button
					type="button"
					className={styles.primaryBtn}
					disabled={
						x.name.trim().length < 3 ||
						!x.tools.length ||
						(x.kind === 'content' && x.body.trim().length < 20)
					}
					onClick={() => onSave(x)}
				>
					Save as draft
				</button>
			</div>
		</section>
	);
}

function Swatches({ s }: { s: Record<string, string | boolean> }) {
	return (
		<div className={styles.row}>
			{['accent', 'accent_soft'].map((k) =>
				s[k] ? (
					<span key={k} className={styles.swatch}>
						<i style={{ background: String(s[k]) }} />
						{String(s[k])}
					</span>
				) : null,
			)}
			<span className={styles.muted}>
				{String(s.heading_font)} / {String(s.body_font)} ·{' '}
				{s.decision_callouts ? 'decision boxes' : 'plain takeaways'}
			</span>
		</div>
	);
}

export function AdminSkills() {
	const [lib, setLib, error, setError] = useLibrary();
	const [filter, setFilter] = useState<'all' | 'content' | 'format' | 'draft'>('all');
	const [editing, setEditing] = useState<Draft | null>(null);
	const { askReason, reasonDialog } = useReasonDialog();
	const tools = useMemo(
		() => Object.fromEntries((lib?.tools ?? []).map((t) => [t.id, t.title])),
		[lib],
	);
	const list = (lib?.skills ?? []).filter((s) =>
		filter === 'all'
			? s.status !== 'retired'
			: filter === 'draft'
				? s.status === 'draft'
				: s.kind === filter && s.status !== 'retired',
	);
	const run = async (title: string, fn: (reason: string) => Promise<Library>) => {
		setError(null);
		try {
			const reason = await askReason(title, { confirm: 'Save' });
			setLib(await fn(reason));
			setEditing(null);
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') setError((e as Error).message);
		}
	};
	return (
		<div className={styles.page}>
			<Head title="Skills">
				Reusable instructions the tools follow. Content skills say what to write and in
				which voice; format skills set the layout, colours and fonts of a document. Built-in
				skills come with the platform and its modules; your own start as a draft and are
				used once approved.
			</Head>
			{error && <p className={styles.error}>{error}</p>}
			{!lib && !error && <div className={styles.skeleton} />}
			{lib && (
				<>
					<div className={styles.row} style={{ justifyContent: 'space-between' }}>
						<div className={styles.row} role="group" aria-label="Show">
							{(
								[
									['all', 'All'],
									['content', 'Content'],
									['format', 'Format'],
									[
										'draft',
										`Awaiting approval (${lib.skills.filter((s) => s.status === 'draft').length})`,
									],
								] as const
							).map(([k, l]) => (
								<button
									key={k}
									type="button"
									className={filter === k ? styles.pillOn : styles.pill}
									aria-pressed={filter === k}
									onClick={() => setFilter(k)}
								>
									{l}
								</button>
							))}
						</div>
						<button
							type="button"
							className={styles.primaryBtn}
							onClick={() =>
								setEditing({
									name: '',
									kind: 'content',
									tools: [],
									body: '',
									settings: {},
								})
							}
						>
							New skill
						</button>
					</div>
					{editing && (
						<SkillEditor
							key={editing.id ?? 'new'}
							d={editing}
							lib={lib}
							onCancel={() => setEditing(null)}
							onSave={(d) =>
								run(
									d.id ? `Change ${d.name}` : `Add the skill ${d.name}`,
									(reason) =>
										call<Library>(
											d.id
												? `/api/packs/admin/library/skills/${d.id}`
												: '/api/packs/admin/library/skills',
											d.id ? 'PUT' : 'POST',
											{
												name: d.name,
												kind: d.kind,
												tools: d.tools,
												body: d.body,
												settings: d.settings,
												reason,
											},
										),
								)
							}
						/>
					)}
					{list.map((s) => (
						<article key={s.ref} className={styles.panel} aria-label={s.name}>
							<div className={styles.row} style={{ justifyContent: 'space-between' }}>
								<h2>
									{s.name}
									<span className={styles.tag} style={{ marginLeft: 8 }}>
										{KIND[s.kind] ?? s.kind}
									</span>
									<span className={styles.tag} style={{ marginLeft: 6 }}>
										{s.builtin
											? 'built-in'
											: s.status === 'approved'
												? `approved · v${s.version}`
												: `${s.status} · v${s.version}`}
									</span>
								</h2>
								<div className={styles.row}>
									<button
										type="button"
										className={styles.pill}
										onClick={() =>
											setEditing({
												id: s.builtin ? undefined : s.id,
												name: s.builtin ? `${s.name} (copy)` : s.name,
												kind: s.kind,
												tools: s.tools,
												body: s.body,
												settings: s.settings ?? {},
											})
										}
									>
										{s.builtin ? 'Copy to edit' : 'Change'}
									</button>
									{!s.builtin && s.status === 'draft' && (
										<button
											type="button"
											className={styles.primaryBtn}
											onClick={() =>
												run(`Approve ${s.name}`, (reason) =>
													call<Library>(
														`/api/packs/admin/library/skills/${s.id}/decision`,
														'POST',
														{ decision: 'approve', reason },
													),
												)
											}
										>
											Approve
										</button>
									)}
									{!s.builtin && s.status !== 'retired' && (
										<button
											type="button"
											className={styles.pill}
											onClick={() =>
												run(`Retire ${s.name}`, (reason) =>
													call<Library>(
														`/api/packs/admin/library/skills/${s.id}/decision`,
														'POST',
														{ decision: 'retire', reason },
													),
												)
											}
										>
											Retire
										</button>
									)}
								</div>
							</div>
							<p className={styles.muted}>
								{sourceName(s.source)} · for{' '}
								{s.tools.map((t) => tools[t] ?? humanize(t)).join(', ')}
								{s.approved_at ? ` · approved ${when(s.approved_at)}` : ''}
								{!s.builtin && s.reason ? ` · “${s.reason}”` : ''}
							</p>
							{s.kind === 'format' && <Swatches s={s.settings} />}
							{s.body && <p className={styles.quote}>{s.body}</p>}
						</article>
					))}
					{!list.length && <p className={styles.muted}>Nothing here.</p>}
				</>
			)}
			{reasonDialog}
		</div>
	);
}

// ----------------------------------------------------------------------------------------------- prompts

type PromptDetail = {
	key: string;
	default: string;
	text: string;
	overridden: boolean;
	version: number;
	at: string | null;
	reason: string | null;
	used_by: string[];
	source: string;
	/** other prompts with the same name (flagged, never hidden) */
	duplicates?: string[];
	/** nothing uses it */
	orphan?: boolean;
};

export function AdminPrompts() {
	const [lib, setLib, error, setError] = useLibrary();
	const params = useSearchParams();
	const q = params?.get('q') ?? '';
	const [open, setOpen] = useState<PromptDetail | null>(null);
	const { askReason, reasonDialog } = useReasonDialog();
	const reload = useCallback(() => {
		call<Library>('/api/packs/admin/library')
			.then(setLib)
			.catch((e: Error) => setError(plainError(e)));
	}, [setLib, setError]);
	const load = useCallback(
		(key: string) => {
			setError(null);
			call<PromptDetail>(`/api/packs/admin/library/prompts/${key}`)
				.then((d) => setOpen(d))
				.catch((e: Error) => setError(plainError(e)));
		},
		[setError],
	);
	/** Go back to the shipped text from a legacy one-step override (non-critical prompts only). */
	const save = async () => {
		if (!open) return;
		setError(null);
		try {
			const reason = await askReason(`Go back to the shipped ${open.key}`, {
				confirm: 'Revert',
			});
			const d = await call<PromptDetail>(
				`/api/packs/admin/library/prompts/${open.key}`,
				'PUT',
				{
					text: null,
					reason,
				},
			);
			setOpen(d);
			reload();
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') setError((e as Error).message);
		}
	};
	const rows = (lib?.prompts ?? []).filter((p) => !q || p.key.includes(q));
	const groups = [...new Set(rows.map((p) => p.source))];
	return (
		<div className={styles.page}>
			<PageHeader
				title="Prompts"
				sub={
					<>
						The system prompts of the AI pipeline, one file each. Your
						organisation&apos;s own wording is a revision: tested, reviewed, approved
						and activated, and you can roll back. Prompts the decision preparer and the
						workflow reviewer run on need a second administrator. The locked platform
						policy and the grounding rules in the code always apply.
					</>
				}
				actions={<MigrateOverrides onDone={reload} />}
			/>
			{error && <p className={styles.error}>{error}</p>}
			{!lib && !error && <div className={styles.skeleton} />}
			{q && (
				<p className={styles.muted}>
					Showing prompts matching “{q}” ·{' '}
					<Link className={styles.link} href="/admin/prompts">
						all prompts
					</Link>
				</p>
			)}
			{groups.map((g) => (
				<section key={g} className={styles.panel} aria-label={g}>
					<h2>{sourceName(g)}</h2>
					<div className={styles.tableWrap}>
						<table className={styles.table}>
							<thead>
								<tr>
									<th>Prompt</th>
									<th>Used by</th>
									<th>In use</th>
									<th />
								</tr>
							</thead>
							<tbody>
								{rows
									.filter((p) => p.source === g)
									.map((p) => (
										<tr key={p.key}>
											<td>
												<b>
													{/^[a-z0-9_]+$/.test(p.name)
														? humanize(p.name)
														: p.name}
												</b>
												{!p.in_use && (
													<span className={styles.muted}>
														{' '}
														· its module is off
													</span>
												)}
												<div
													className={styles.muted}
													style={MONO}
													data-no-translate
												>
													{p.key}
												</div>
											</td>
											<td className={styles.muted}>
												{p.orphan ? (
													<span className={styles.down}>
														Orphan: nothing uses it
													</span>
												) : (
													names(p.used_by)
												)}
												{p.duplicates?.length ? (
													<div className={styles.down}>
														Same name as {p.duplicates.join(', ')}
													</div>
												) : null}
											</td>
											<td>
												{p.active_revision_id ? (
													<span className={styles.tag}>
														Active · v{p.active_revision}
													</span>
												) : p.overridden ? (
													<span
														className={styles.muted}
														title={p.reason ?? undefined}
													>
														Legacy override · v{p.version} ·{' '}
														{when(p.at)}
													</span>
												) : (
													<span className={styles.muted}>Shipped</span>
												)}
												<div className={styles.muted}>
													{p.locked
														? 'Locked platform policy'
														: p.critical
															? 'Decision-critical · four-eyes'
															: ''}
													{p.open_revisions
														? ` · ${p.open_revisions} open revision${p.open_revisions === 1 ? '' : 's'}`
														: ''}
												</div>
											</td>
											<td>
												<button
													type="button"
													className={styles.pill}
													onClick={() => load(p.key)}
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
			))}
			{open && (
				<PromptRevisions
					promptKey={open.key}
					shipped={open.default}
					current={open.text}
					legacy={open.overridden ? { version: open.version, reason: open.reason } : null}
					onRevertLegacy={() => save()}
					onClose={() => setOpen(null)}
					onChanged={reload}
				/>
			)}
			<TopLayer>{reasonDialog}</TopLayer>
		</div>
	);
}
