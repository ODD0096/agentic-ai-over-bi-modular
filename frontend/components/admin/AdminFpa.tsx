'use client';

/* Admin → FP&A settings (FP&A spec v2.0 B4, J1-J3, H3), in three parts:
   - Module: switch Budgeting & FP&A on or off for this organisation. Enabling runs the checks first and leaves the
     module off with a "Needs setup" list when a required one fails; every switch is a version with the person, the
     reason, the checks and the version it rolls back to. Disabling keeps plans, decisions, snapshots and logs.
   - Settings: the typed FP&A policy, a form generated from the server's JSON schema. Every save is a new version with
     a reason, refused when someone saved in between; a field with one allowed value is fixed by policy.
   - Data scopes: which figures each person sees. A person without a scope sees none (a missing scope is a deny);
     nobody changes their own scope, the API refuses it. */

import { PageHeader } from '@/components/work/ui';
import { useCallback, useMemo, useRef, useState, type KeyboardEvent } from 'react';
import { FpaError, fpa, post, put } from '@/components/fpa/api';
import f from '@/components/fpa/fpa.module.css';
import {
	Dialog,
	Loading,
	Problem,
	ReasonField,
	Section,
	Status,
	useFpa,
} from '@/components/fpa/ui';
import { when } from '@/components/work/ui';
import w from '@/components/work/work.module.css';
import styles from './admin.module.css';
import { plainError } from '@/lib/failText';

// ------------------------------------------------------------------------------------------------ API shapes

type Json = string | number | boolean | null | Json[] | { [k: string]: Json };
type Obj = { [k: string]: Json };
type Check = { id: string; label: string; ok: boolean; detail: string; required: boolean };
type SwitchVersion = {
	version: number;
	enabled: boolean;
	checks: Check[] | null;
	settings_version: number | null;
	reason: string;
	actor: string;
	rollback_to: number | null;
	at: string;
};
type Readiness = { entity: string; ok: boolean; rows: number; detail?: string };
type SettingsVersion = {
	version: number;
	hash: string;
	reason: string;
	changed_by: string | null;
	changed_at: string | null;
};
type Current = SettingsVersion & { settings: Obj };
type ModuleStatus = {
	enabled: boolean;
	history: SwitchVersion[];
	settings: Current;
	readiness: Readiness[];
	needs_setup: string | null;
};
type Schema = {
	type?: string | string[];
	const?: Json;
	enum?: Json[];
	anyOf?: Schema[];
	allOf?: Schema[];
	$ref?: string;
	items?: Schema;
	properties?: Record<string, Schema>;
	additionalProperties?: Schema | boolean;
	title?: string;
	description?: string;
	minimum?: number;
	maximum?: number;
	exclusiveMinimum?: number;
	exclusiveMaximum?: number;
	$defs?: Record<string, Schema>;
	definitions?: Record<string, Schema>;
};
type SettingsView = Current & { schema: Schema; history: SettingsVersion[] };
type Person = { id: string; name: string; email: string };
type People = Record<string, Person>;
type ScopeKind = 'all' | 'entity' | 'bu' | 'cost_center';
type ScopeRow = {
	user_id: string;
	kind: ScopeKind;
	ref: string;
	granted_by: string;
	granted_at: string;
};
type ScopesView = { scopes: ScopeRow[]; people: People; roles: Record<string, string[]> };
type WorkRoles = { roles: { id: string; label: string }[]; me: string };
type Loaded<T> = ReturnType<typeof useFpa<T>>;

const asFpa = (e: unknown) => (e instanceof FpaError ? e : new FpaError(500, plainError(e)));
function fromDetail<T>(e: FpaError, key: string): T[] {
	const v = e.detail?.[key];
	return Array.isArray(v) ? (v as T[]) : [];
}
const nameOf = (people: People, id: string | null | undefined) =>
	id ? (people[id]?.name ?? id) : '—';
const isObj = (v: Json | undefined): v is Obj =>
	typeof v === 'object' && v !== null && !Array.isArray(v);

// ------------------------------------------------------------------------------------------------ the page

const TABS = [
	{ id: 'module', label: 'Module' },
	{ id: 'settings', label: 'Settings' },
	{ id: 'scopes', label: 'Data scopes' },
] as const;
type TabId = (typeof TABS)[number]['id'];

export function AdminFpa() {
	const [tab, setTab] = useState<TabId>('module');
	const status = useFpa<ModuleStatus>('/fpa/admin/status');
	const settings = useFpa<SettingsView>('/fpa/admin/settings');
	const scopes = useFpa<ScopesView>('/fpa/admin/scopes');
	// the Work roles' labels and the signed-in administrator (for "nobody changes their own scope")
	const workRoles = useFpa<WorkRoles>('/admin/work-roles');
	const people = scopes.data?.people ?? {};
	const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);
	const onTabKey = (e: KeyboardEvent<HTMLDivElement>) => {
		const i = TABS.findIndex((t) => t.id === tab);
		const n = TABS.length;
		const next =
			e.key === 'ArrowRight'
				? (i + 1) % n
				: e.key === 'ArrowLeft'
					? (i - 1 + n) % n
					: e.key === 'Home'
						? 0
						: e.key === 'End'
							? n - 1
							: -1;
		if (next < 0) return;
		e.preventDefault();
		setTab(TABS[next].id);
		tabRefs.current[next]?.focus();
	};
	return (
		<div className={styles.page}>
			<PageHeader
				title="FP&A settings"
				sub="Switch Budgeting & FP&A on or off, set its policy and decide who sees which figures. Every change asks for a reason."
			/>
			<div
				role="tablist"
				aria-label="FP&A settings"
				className={styles.row}
				onKeyDown={onTabKey}
			>
				{TABS.map((t, i) => (
					<button
						key={t.id}
						ref={(el) => {
							tabRefs.current[i] = el;
						}}
						type="button"
						role="tab"
						id={`fpa-tab-${t.id}`}
						aria-selected={tab === t.id}
						aria-controls={`fpa-panel-${t.id}`}
						tabIndex={tab === t.id ? 0 : -1}
						className={tab === t.id ? styles.pillOn : styles.pill}
						onClick={() => setTab(t.id)}
					>
						{t.label}
					</button>
				))}
			</div>
			{/* every panel stays mounted (an unsaved settings draft survives a tab switch) */}
			<section
				role="tabpanel"
				id="fpa-panel-module"
				aria-labelledby="fpa-tab-module"
				hidden={tab !== 'module'}
			>
				<div className={styles.page} style={{ padding: 0 }}>
					<ModulePanel res={status} people={people} />
				</div>
			</section>
			<section
				role="tabpanel"
				id="fpa-panel-settings"
				aria-labelledby="fpa-tab-settings"
				hidden={tab !== 'settings'}
			>
				<div className={styles.page} style={{ padding: 0 }}>
					<SettingsPanel res={settings} people={people} />
				</div>
			</section>
			<section
				role="tabpanel"
				id="fpa-panel-scopes"
				aria-labelledby="fpa-tab-scopes"
				hidden={tab !== 'scopes'}
			>
				<div className={styles.page} style={{ padding: 0 }}>
					<ScopesPanel res={scopes} workRoles={workRoles.data} />
				</div>
			</section>
		</div>
	);
}

// ------------------------------------------------------------------------------------------------ Module

function CheckList({ checks }: { checks: Check[] }) {
	if (!checks.length) return <p className={styles.muted}>No checks were recorded.</p>;
	return (
		<ul className={styles.list}>
			{checks.map((c) => (
				<li key={c.id}>
					<span style={{ minWidth: 0 }}>
						<b>{c.label}</b>
						<span
							className={styles.muted}
							style={{ display: 'block', overflowWrap: 'anywhere' }}
						>
							{c.detail}
						</span>
					</span>
					<span className={styles.row} style={{ flex: 'none' }}>
						<Status value={c.ok ? 'ok' : 'failed'} />
						<span className={styles.tag}>{c.required ? 'required' : 'optional'}</span>
					</span>
				</li>
			))}
		</ul>
	);
}

function ModulePanel({ res, people }: { res: Loaded<ModuleStatus>; people: People }) {
	const [checks, setChecks] = useState<{ at: string; list: Check[] } | null>(null);
	const [checking, setChecking] = useState(false);
	const [checkErr, setCheckErr] = useState<FpaError | null>(null);
	const [ask, setAsk] = useState<boolean | null>(null); // true: enable, false: disable
	const [refused, setRefused] = useState<Check[] | null>(null);
	const { setData, reload } = res;
	const close = useCallback(() => setAsk(null), []);
	const done = useCallback(
		(next: ModuleStatus) => {
			setAsk(null);
			setRefused(null);
			setData(next);
		},
		[setData],
	);
	const onRefused = useCallback(
		(list: Check[]) => {
			setAsk(null);
			setRefused(list);
			reload(); // the refused attempt is a version in the history too
		},
		[reload],
	);
	const runChecks = async () => {
		setChecking(true);
		setCheckErr(null);
		try {
			const list = await fpa<Check[]>('/fpa/admin/checks');
			setChecks({ at: new Date().toISOString(), list });
		} catch (e) {
			setCheckErr(asFpa(e));
		} finally {
			setChecking(false);
		}
	};
	if (res.error && !res.data) return <Problem error={res.error} />;
	if (!res.data) return <Loading what="Loading the module status…" />;
	const s = res.data;
	const failedRequired = checks?.list.filter((c) => c.required && !c.ok).length ?? 0;
	return (
		<>
			<article className={styles.panel} aria-label="Module status">
				<div className={styles.row} style={{ justifyContent: 'space-between' }}>
					<div style={{ minWidth: 0 }}>
						<h2>Budgeting &amp; FP&amp;A</h2>
						<p className={styles.muted}>
							<span className={styles.tag} data-status={s.enabled ? 'on' : 'off'}>
								{s.enabled ? 'Switched on' : 'Switched off'}
							</span>{' '}
							for this organisation · settings version {s.settings.version}
						</p>
					</div>
					<div className={styles.row}>
						<button
							type="button"
							className={styles.pill}
							onClick={() => void runChecks()}
							disabled={checking}
						>
							{checking ? 'Running the checks…' : 'Run checks'}
						</button>
						{s.enabled ? (
							<button
								type="button"
								className={styles.pill}
								onClick={() => setAsk(false)}
							>
								Disable…
							</button>
						) : (
							<button
								type="button"
								className={styles.primaryBtn}
								onClick={() => setAsk(true)}
							>
								Enable…
							</button>
						)}
					</div>
				</div>
				<p className={styles.muted}>
					Enabling runs the checks first: the manifest, the data binding of every contract
					entity, balancing opening balance sheets, the treasury policies, an engine run
					with its tie-outs and the isolation of this organisation. A failed required
					check leaves the module off with a Needs setup list, never with made-up figures.
					Every switch is recorded with who, when, the reason, the checks and the version
					it rolls back to.
				</p>
				<p className={styles.muted}>
					Disabling closes the module&apos;s screens, tools and agent reads for this
					organisation only. Its plans, decisions, snapshots and logs are kept.
				</p>
				{s.needs_setup && (
					<p className={styles.muted} role="status">
						<Status value="Needs setup" /> {s.needs_setup}
					</p>
				)}
			</article>

			{refused && (
				<article className={styles.panel} aria-label="Needs setup" role="status">
					<h2>Needs setup: the module stays off</h2>
					<p className={styles.muted}>
						Enabling was refused because a required check failed. Fix what is marked
						failed and required, then enable again.
					</p>
					<CheckList checks={refused} />
				</article>
			)}

			{(checks || checkErr) && (
				<article className={styles.panel} aria-label="Check results" aria-live="polite">
					<h2>Checks{checks ? ` · ${when(checks.at)}` : ''}</h2>
					{checkErr ? (
						<Problem error={checkErr} />
					) : checks ? (
						<>
							<p className={styles.muted}>
								{failedRequired === 0
									? 'Every required check passes: the module can be switched on.'
									: `${failedRequired} required check${failedRequired === 1 ? '' : 's'} failed: enabling would leave the module off (Needs setup).`}
							</p>
							<CheckList checks={checks.list} />
						</>
					) : null}
				</article>
			)}

			{s.readiness.length > 0 && (
				<article className={styles.panel} aria-label="Data readiness">
					<h2>Data readiness</h2>
					<p className={styles.muted}>
						Per entity of the data contract: can it be read for this organisation, and
						how many rows it has.
					</p>
					<ul className={styles.list}>
						{s.readiness.map((r) => (
							<li key={r.entity}>
								<span style={{ minWidth: 0 }}>
									<b className={f.mono}>{r.entity}</b>
									{r.detail && (
										<span
											className={styles.muted}
											style={{ display: 'block', overflowWrap: 'anywhere' }}
										>
											{r.detail}
										</span>
									)}
								</span>
								<span className={styles.row} style={{ flex: 'none' }}>
									<span className={styles.muted}>{r.rows} rows</span>
									<Status value={r.ok ? 'ok' : 'Needs setup'} />
								</span>
							</li>
						))}
					</ul>
				</article>
			)}

			<article className={styles.panel} aria-label="Switch history">
				<h2>Switch history</h2>
				{s.history.length === 0 ? (
					<p className={styles.muted}>
						Never switched yet. Every switch, including a refused one, is recorded here
						as a version.
					</p>
				) : (
					<>
						<p className={styles.muted}>
							The last {s.history.length} versions, newest first.
						</p>
						<ul className={styles.feed}>
							{s.history.map((h) => {
								const list = h.checks ?? [];
								return (
									<li key={h.version} className={styles.feedItem}>
										<div
											className={styles.row}
											style={{ justifyContent: 'space-between' }}
										>
											<span className={styles.row}>
												<b>Version {h.version}</b>
												<span
													className={styles.tag}
													data-status={h.enabled ? 'on' : 'off'}
												>
													{h.enabled ? 'on' : 'off'}
												</span>
											</span>
											<span className={styles.muted}>
												<span data-no-translate>
													{nameOf(people, h.actor)}
												</span>{' '}
												· {when(h.at)}
											</span>
										</div>
										<p
											className={styles.muted}
											style={{ overflowWrap: 'anywhere' }}
										>
											{h.reason}
										</p>
										<p className={styles.muted}>
											Settings version {h.settings_version ?? '—'} · rolls
											back to{' '}
											{h.rollback_to
												? `version ${h.rollback_to}`
												: 'nothing (the first switch)'}
										</p>
										{list.length ? (
											<details>
												<summary className={styles.muted}>
													{list.filter((c) => c.ok).length} of{' '}
													{list.length} checks passed
												</summary>
												<CheckList checks={list} />
											</details>
										) : (
											<p className={styles.muted}>
												No checks (disabling runs none).
											</p>
										)}
									</li>
								);
							})}
						</ul>
					</>
				)}
			</article>
			{ask !== null && (
				<SwitchDialog on={ask} onClose={close} onDone={done} onRefused={onRefused} />
			)}
		</>
	);
}

function SwitchDialog({
	on,
	onClose,
	onDone,
	onRefused,
}: {
	on: boolean;
	onClose: () => void;
	onDone: (s: ModuleStatus) => void;
	onRefused: (checks: Check[]) => void;
}) {
	const [reason, setReason] = useState('');
	const [busy, setBusy] = useState(false);
	const [err, setErr] = useState<string | null>(null);
	const go = async () => {
		setBusy(true);
		setErr(null);
		try {
			onDone(await post<ModuleStatus>('/fpa/admin/enable', { on, reason: reason.trim() }));
		} catch (e) {
			const x = asFpa(e);
			const checks = x.status === 409 ? fromDetail<Check>(x, 'checks') : [];
			if (checks.length) {
				onRefused(checks);
				return;
			}
			setErr(x.message);
			setBusy(false);
		}
	};
	return (
		<Dialog
			title={on ? 'Enable Budgeting & FP&A' : 'Disable Budgeting & FP&A'}
			sub="For this organisation only"
			onClose={onClose}
		>
			<p className={w.small}>
				{on
					? 'The checks run first. The module is switched on only when every required check passes; otherwise it stays off and you get the Needs setup list.'
					: 'Disabling closes the module’s screens, tools and agent reads for this organisation. Plans, decisions, snapshots and logs are kept.'}
			</p>
			<ReasonField value={reason} onChange={setReason} min={10} />
			{err && (
				<p className={w.error} role="alert">
					{err}
				</p>
			)}
			<div className={w.row}>
				<button
					type="button"
					className={on ? w.primary : w.danger}
					disabled={busy || reason.trim().length < 10}
					onClick={() => void go()}
				>
					{busy
						? on
							? 'Running the checks…'
							: 'Switching off…'
						: on
							? 'Run the checks and enable'
							: 'Disable'}
				</button>
				<button type="button" className={w.ghost} onClick={onClose}>
					Cancel
				</button>
			</div>
		</Dialog>
	);
}

// ------------------------------------------------------------------------------------------------ Settings form

type Spec =
	| { kind: 'fixed'; value: Json }
	| { kind: 'bool' }
	| { kind: 'enum'; options: string[] }
	| { kind: 'number'; integer: boolean; lo?: number; hi?: number; loEx: boolean; hiEx: boolean }
	| { kind: 'text' }
	| { kind: 'multi'; options: string[]; ordered: boolean }
	| { kind: 'list'; item: 'string' | 'integer' | 'number' }
	| { kind: 'map'; item: 'string' | 'integer' | 'number' }
	| { kind: 'other' };
type Field = {
	key: string; // section.name, as the API's error locations say it
	section: string;
	name: string;
	label: string;
	nullable: boolean;
	fact: boolean; // a fact about the company rather than a policy
	spec: Spec;
};
type Sec = { id: string; label: string; fields: Field[] };
type Pair = [string, string];
type DraftValue = string | boolean | string[] | Pair[];
type Draft = Record<string, DraftValue>;

const SECTION_LABEL: Record<string, string> = {
	general: 'General',
	planning: 'Planning & budget',
	forecasting: 'Forecasting',
	scenarios: 'Scenarios',
	treasury: 'Treasury & budget control',
	workforce: 'Workforce',
	workflow: 'Workspaces & gates',
	peer_benchmarking: 'Peer intelligence',
	ai_trust: 'AI & data trust',
};
const SECTION_NOTE: Record<string, string> = {
	treasury:
		'The values marked “company fact” are facts about the company, not policy defaults: they come from its own plan or from you. Leave one empty when it is not known: not set → the screens say Needs setup instead of using a made-up value.',
	workflow:
		'The post-gate agent review is mandatory after every gate and a hard control is never overridden: these are fixed by policy.',
};
const WORD: Record<string, string> = {
	fpa: 'FP&A',
	fx: 'FX',
	pct: '%',
	ebitda: 'EBITDA',
	pr: 'PR',
	ai: 'AI',
	hr: 'HR',
	id: 'id',
	abs: '(absolute)',
	s: '(seconds)',
	postgate: 'post-gate',
	sec: 'SEC',
	edgar: 'EDGAR',
	esef: 'ESEF',
};
const OPTION_LABEL: Record<string, string> = {
	companies_house: 'Companies House',
	en: 'English',
	nl: 'Dutch',
	ar: 'Arabic',
};
const FIELD_HINT: Record<string, string> = {
	'treasury.dividend_schedule': 'Month (YYYY-MM) and amount.',
	'treasury.pr_reserves_budget': 'Open purchase requisitions reserve budget.',
};
function human(s: string): string {
	const t = s
		.split(/[_\s]+/)
		.filter(Boolean)
		.map((x) => WORD[x] ?? x)
		.join(' ');
	return t ? t[0].toUpperCase() + t.slice(1) : s;
}
const optionLabel = (o: string) => OPTION_LABEL[o] ?? human(o.replace(/\./g, ' › '));

function deref(s: Schema, root: Schema): Schema {
	let cur = s;
	for (let i = 0; i < 5; i++) {
		const ref = cur.$ref ?? (cur.allOf?.length === 1 ? cur.allOf[0].$ref : undefined);
		if (!ref) return cur;
		const key = ref.split('/').pop() ?? '';
		const next = root.$defs?.[key] ?? root.definitions?.[key];
		if (!next) return cur;
		cur = next;
	}
	return cur;
}
const typeOf = (s: Schema) => (Array.isArray(s.type) ? s.type.find((t) => t !== 'null') : s.type);
const scalar = (s: Schema): 'string' | 'integer' | 'number' | null => {
	const t = typeOf(s);
	return t === 'string' || t === 'integer' || t === 'number' ? t : null;
};
const allStrings = (xs: Json[]): xs is string[] => xs.every((x) => typeof x === 'string');

function specOf(raw: Schema, root: Schema, name: string): { spec: Spec; nullable: boolean } {
	let s = deref(raw, root);
	let nullable = Array.isArray(s.type) && s.type.includes('null');
	if (s.anyOf) {
		const rest = s.anyOf.filter((x) => x.type !== 'null');
		nullable = nullable || rest.length < s.anyOf.length;
		if (rest.length !== 1) return { spec: { kind: 'other' }, nullable };
		s = deref(rest[0], root);
	}
	if (s.const !== undefined) return { spec: { kind: 'fixed', value: s.const }, nullable };
	if (s.enum?.length === 1) return { spec: { kind: 'fixed', value: s.enum[0] }, nullable };
	if (s.enum)
		return {
			spec: allStrings(s.enum) ? { kind: 'enum', options: s.enum } : { kind: 'other' },
			nullable,
		};
	const t = typeOf(s);
	if (t === 'boolean') return { spec: { kind: 'bool' }, nullable };
	if (t === 'integer' || t === 'number')
		return {
			spec: {
				kind: 'number',
				integer: t === 'integer',
				lo: s.exclusiveMinimum ?? s.minimum,
				hi: s.exclusiveMaximum ?? s.maximum,
				loEx: s.exclusiveMinimum !== undefined,
				hiEx: s.exclusiveMaximum !== undefined,
			},
			nullable,
		};
	if (t === 'string') return { spec: { kind: 'text' }, nullable };
	if (t === 'array' && s.items) {
		const it = deref(s.items, root);
		if (it.enum && allStrings(it.enum))
			return {
				spec: { kind: 'multi', options: it.enum, ordered: name.endsWith('_order') },
				nullable,
			};
		const item = scalar(it);
		if (item) return { spec: { kind: 'list', item }, nullable };
	}
	if (t === 'object' && !s.properties && typeof s.additionalProperties === 'object') {
		const item = scalar(deref(s.additionalProperties, root));
		if (item) return { spec: { kind: 'map', item }, nullable };
	}
	return { spec: { kind: 'other' }, nullable };
}

function sectionsOf(root: Schema): { sections: Sec[]; top: Field[] } {
	const sections: Sec[] = [];
	const top: Field[] = [];
	for (const [id, raw] of Object.entries(root.properties ?? {})) {
		const d = deref(raw, root);
		if (d.properties) {
			const fields = Object.entries(d.properties).map(([name, p]): Field => {
				const { spec, nullable } = specOf(p, root, name);
				return {
					key: `${id}.${name}`,
					section: id,
					name,
					label: human(name),
					nullable,
					fact: id === 'treasury' && (nullable || spec.kind === 'map'),
					spec,
				};
			});
			sections.push({ id, label: SECTION_LABEL[id] ?? human(id), fields });
		} else {
			const { spec, nullable } = specOf(raw, root, id);
			top.push({
				key: id,
				section: '',
				name: id,
				label: human(id),
				nullable,
				fact: false,
				spec,
			});
		}
	}
	return { sections, top };
}

const isPairs = (d: DraftValue | undefined): d is Pair[] =>
	Array.isArray(d) && d.length > 0 && Array.isArray(d[0]);
const isStrings = (d: DraftValue | undefined): d is string[] =>
	Array.isArray(d) && (d.length === 0 || typeof d[0] === 'string');
const str = (d: DraftValue | undefined) => (typeof d === 'string' ? d : '');

function toDraft(fl: Field, v: Json | undefined): DraftValue | undefined {
	switch (fl.spec.kind) {
		case 'bool':
			return v === true;
		case 'enum':
		case 'text':
			return typeof v === 'string' ? v : '';
		case 'number':
			return typeof v === 'number' ? String(v) : '';
		case 'multi':
			return Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : [];
		case 'list':
			return Array.isArray(v) ? v.map((x) => String(x)).join(', ') : '';
		case 'map':
			return isObj(v) ? Object.entries(v).map(([k, x]): Pair => [k, String(x ?? '')]) : [];
		default:
			return undefined; // fixed and unknown kinds are not edited here
	}
}

function initialDraft(sections: Sec[], settings: Obj): Draft {
	const out: Draft = {};
	for (const sec of sections) {
		const src = settings[sec.id];
		for (const fl of sec.fields) {
			const d = toDraft(fl, isObj(src) ? src[fl.name] : undefined);
			if (d !== undefined) out[fl.key] = d;
		}
	}
	return out;
}

const parseNum = (t: string, item: 'integer' | 'number'): number | null => {
	const n = Number(t);
	return t !== '' && Number.isFinite(n) && (item === 'number' || Number.isInteger(n)) ? n : null;
};

function fromDraft(fl: Field, d: DraftValue): { value: Json } | { error: string } {
	const s = fl.spec;
	switch (s.kind) {
		case 'bool':
			return { value: d === true };
		case 'enum':
			return str(d)
				? { value: str(d) }
				: fl.nullable
					? { value: null }
					: { error: 'Choose a value.' };
		case 'text': {
			const t = str(d).trim();
			return { value: !t && fl.nullable ? null : t };
		}
		case 'number': {
			const t = str(d).trim();
			if (!t) return fl.nullable ? { value: null } : { error: 'Enter a number.' };
			const n = parseNum(t, s.integer ? 'integer' : 'number');
			return n === null
				? { error: s.integer ? 'Enter a whole number.' : 'Enter a number.' }
				: { value: n };
		}
		case 'multi':
			return { value: isStrings(d) ? d : [] };
		case 'list': {
			const parts = str(d)
				.split(',')
				.map((x) => x.trim())
				.filter(Boolean);
			if (s.item === 'string') return { value: parts };
			const nums = parts.map((x) => parseNum(x, s.item === 'integer' ? 'integer' : 'number'));
			return nums.some((n) => n === null)
				? {
						error:
							s.item === 'integer'
								? 'Whole numbers, separated by commas.'
								: 'Numbers, separated by commas.',
					}
				: { value: nums };
		}
		case 'map': {
			const out: Obj = {};
			for (const [k0, v0] of isPairs(d) ? d : []) {
				const k = k0.trim();
				const v = v0.trim();
				if (!k && !v) continue;
				if (!k) return { error: 'Every row needs a key.' };
				if (k in out) return { error: `${k} appears twice.` };
				if (s.item === 'string') out[k] = v;
				else {
					const n = parseNum(v, s.item);
					if (n === null) return { error: `${k}: enter a number.` };
					out[k] = n;
				}
			}
			return { value: out };
		}
		default:
			return { error: 'Not editable here.' };
	}
}

function build(sections: Sec[], base: Obj, draft: Draft) {
	const value: Obj = { ...base };
	const errors: Record<string, string> = {};
	for (const sec of sections) {
		const src = base[sec.id];
		const out: Obj = isObj(src) ? { ...src } : {};
		for (const fl of sec.fields) {
			const d = draft[fl.key];
			if (d === undefined) continue;
			const r = fromDraft(fl, d);
			if ('error' in r) errors[fl.key] = r.error;
			else out[fl.name] = r.value;
		}
		value[sec.id] = out;
	}
	return { value, errors };
}

function show(v: Json | undefined): string {
	if (v === null || v === undefined) return 'not set';
	if (v === true) return 'yes';
	if (v === false) return 'no';
	if (Array.isArray(v)) return v.length ? v.map((x) => show(x)).join(', ') : 'none';
	if (typeof v === 'object')
		return Object.keys(v).length
			? Object.entries(v)
					.map(([k, x]) => `${k}: ${show(x)}`)
					.join(', ')
			: 'none';
	return typeof v === 'string' ? optionLabel(v) : String(v);
}

function rangeHint(s: Extract<Spec, { kind: 'number' }>): string {
	const lo = s.lo === undefined ? '' : `${s.loEx ? 'above' : 'from'} ${s.lo}`;
	const hi = s.hi === undefined ? '' : `${s.hiEx ? 'below' : 'up to'} ${s.hi}`;
	const r = [lo, hi].filter(Boolean).join(', ');
	return [s.integer ? 'Whole number' : '', r].filter(Boolean).join(', ');
}

function SettingsPanel({ res, people }: { res: Loaded<SettingsView>; people: People }) {
	const [saved, setSaved] = useState<number | null>(null);
	const { reload } = res;
	const onSaved = useCallback(
		(c: Current) => {
			setSaved(c.version);
			reload();
		},
		[reload],
	);
	if (res.error && !res.data) return <Problem error={res.error} />;
	if (!res.data) return <Loading what="Loading the settings…" />;
	const d = res.data;
	return (
		<>
			{saved !== null && saved === d.version && (
				<p className={styles.muted} role="status">
					<Status value="Saved" /> Saved as version {saved}.
				</p>
			)}
			{/* a new version remounts the form, so its draft starts from what was saved */}
			<SettingsForm
				key={`${d.version}-${d.hash}`}
				view={d}
				people={people}
				onSaved={onSaved}
				onReload={reload}
			/>
			<article className={styles.panel} aria-label="Settings versions">
				<h2>Versions</h2>
				{d.history.length === 0 ? (
					<p className={styles.muted}>
						No version saved yet: the form shows the proposed defaults.
					</p>
				) : (
					<ul className={styles.list}>
						{d.history.map((h) => (
							<li key={h.version}>
								<span style={{ minWidth: 0 }}>
									<b>Version {h.version}</b>
									<span
										className={styles.muted}
										style={{ display: 'block', overflowWrap: 'anywhere' }}
									>
										{h.reason}
									</span>
								</span>
								<span className={styles.muted} style={{ textAlign: 'right' }}>
									<span data-no-translate>{nameOf(people, h.changed_by)}</span> ·{' '}
									{when(h.changed_at)}
									<br />
									<span className={f.mono} title={h.hash}>
										{h.hash.slice(0, 12)}
									</span>
								</span>
							</li>
						))}
					</ul>
				)}
			</article>
		</>
	);
}

function SettingsForm({
	view,
	people,
	onSaved,
	onReload,
}: {
	view: SettingsView;
	people: People;
	onSaved: (c: Current) => void;
	onReload: () => void;
}) {
	const { sections, top } = useMemo(() => sectionsOf(view.schema), [view.schema]);
	const [draft, setDraft] = useState<Draft>(() => initialDraft(sections, view.settings));
	const [serverErr, setServerErr] = useState<Record<string, string>>({});
	const [formErr, setFormErr] = useState<string[]>([]);
	const [stale, setStale] = useState<string | null>(null);
	const [asking, setAsking] = useState(false);
	const built = useMemo(
		() => build(sections, view.settings, draft),
		[sections, view.settings, draft],
	);
	const changes = useMemo(() => {
		const out: { key: string; label: string; from: string; to: string }[] = [];
		for (const sec of sections)
			for (const fl of sec.fields) {
				if (built.errors[fl.key] || draft[fl.key] === undefined) continue;
				const a = view.settings[sec.id];
				const b = built.value[sec.id];
				const from = isObj(a) ? a[fl.name] : undefined;
				const to = isObj(b) ? b[fl.name] : undefined;
				if (JSON.stringify(from ?? null) !== JSON.stringify(to ?? null))
					out.push({
						key: fl.key,
						label: `${sec.label} · ${fl.label}`,
						from: show(from),
						to: show(to),
					});
			}
		return out;
	}, [sections, built, draft, view.settings]);
	const localErrors = Object.keys(built.errors).length;
	const set = (key: string, v: DraftValue) => {
		setDraft((x) => ({ ...x, [key]: v }));
		setServerErr((x) => {
			if (!(key in x)) return x;
			const rest = { ...x };
			delete rest[key];
			return rest;
		});
	};
	const close = useCallback(() => setAsking(false), []);
	const onStale = useCallback((message: string) => {
		setAsking(false);
		setStale(message);
	}, []);
	const onInvalid = useCallback(
		(errs: { loc: string; msg: string }[]) => {
			setAsking(false);
			const keys = sections.flatMap((s) => s.fields.map((x) => x.key));
			const byField: Record<string, string> = {};
			const general: string[] = [];
			for (const e of errs) {
				const k = keys.find((x) => e.loc === x || e.loc.startsWith(`${x}.`));
				if (k) byField[k] = byField[k] ? `${byField[k]} ${e.msg}` : e.msg;
				else general.push(e.loc ? `${e.loc}: ${e.msg}` : e.msg);
			}
			setServerErr(byField);
			setFormErr(general);
		},
		[sections],
	);
	const schemaVersion = top.find((t) => t.name === 'schema_version');
	return (
		<>
			<article className={styles.panel} aria-label="Current settings version">
				<h2>
					Version {view.version}
					{view.version === 0 ? ' · the proposed defaults' : ''}
				</h2>
				<p className={styles.muted}>
					{view.changed_by ? (
						<>
							Saved by{' '}
							<span data-no-translate>{nameOf(people, view.changed_by)}</span> ·{' '}
							{when(view.changed_at)}
						</>
					) : (
						'Nothing saved yet: these are the proposed policy defaults, not facts about the company.'
					)}
				</p>
				<p className={styles.muted} style={{ overflowWrap: 'anywhere' }}>
					Reason: {view.reason}
				</p>
				<p className={styles.muted}>
					Hash <span className={f.mono}>{view.hash}</span>
					{schemaVersion?.spec.kind === 'fixed'
						? ` · schema ${show(schemaVersion.spec.value)}`
						: ''}
				</p>
				<p className={styles.muted}>
					Saving makes a new version with your reason; an earlier version is never
					rewritten, and workspaces and reviews keep the version they ran under. A field
					marked “fixed by policy” is a hard rule and cannot be changed here.
				</p>
			</article>
			{stale && (
				<div className={styles.panel} role="alert">
					<p className={styles.error}>
						Someone saved in between: reload.{' '}
						<span className={styles.muted}>{stale}</span>
					</p>
					<div className={styles.row}>
						<button type="button" className={styles.primaryBtn} onClick={onReload}>
							Reload (discards your unsaved changes)
						</button>
					</div>
				</div>
			)}
			{formErr.length > 0 && (
				<div className={styles.panel} role="alert">
					<p className={styles.error}>The settings were not saved:</p>
					<ul className={styles.muted}>
						{formErr.map((m) => (
							<li key={m}>{m}</li>
						))}
					</ul>
				</div>
			)}
			{sections.map((sec) => (
				<article
					key={sec.id}
					className={styles.panel}
					aria-labelledby={`fpa-sec-${sec.id}`}
				>
					<h2 id={`fpa-sec-${sec.id}`}>{sec.label}</h2>
					{SECTION_NOTE[sec.id] && <p className={styles.muted}>{SECTION_NOTE[sec.id]}</p>}
					<div className={f.formGrid}>
						{sec.fields.map((fl) => (
							<FieldInput
								key={fl.key}
								fl={fl}
								value={draft[fl.key]}
								fixed={(() => {
									const src = view.settings[sec.id];
									return isObj(src) ? src[fl.name] : undefined;
								})()}
								error={built.errors[fl.key] ?? serverErr[fl.key]}
								onChange={(v) => set(fl.key, v)}
							/>
						))}
					</div>
				</article>
			))}
			<div
				className={styles.panel}
				style={{ position: 'sticky', bottom: 0, zIndex: 2 }}
				role="region"
				aria-label="Save the settings"
			>
				<div className={styles.row} style={{ justifyContent: 'space-between' }}>
					<p className={styles.muted} aria-live="polite">
						{localErrors
							? `Fix the ${localErrors} marked field${localErrors === 1 ? '' : 's'} first.`
							: changes.length
								? `${changes.length} change${changes.length === 1 ? '' : 's'} not saved yet.`
								: 'No changes.'}
					</p>
					<div className={styles.row}>
						<button
							type="button"
							className={styles.pill}
							disabled={!changes.length && !localErrors}
							onClick={() => {
								setDraft(initialDraft(sections, view.settings));
								setServerErr({});
								setFormErr([]);
							}}
						>
							Discard changes
						</button>
						<button
							type="button"
							className={styles.primaryBtn}
							disabled={!changes.length || localErrors > 0 || !!stale}
							onClick={() => {
								setFormErr([]);
								setAsking(true);
							}}
						>
							Save as new version…
						</button>
					</div>
				</div>
			</div>
			{asking && (
				<SaveDialog
					version={view.version}
					settings={built.value}
					changes={changes}
					onClose={close}
					onSaved={onSaved}
					onStale={onStale}
					onInvalid={onInvalid}
				/>
			)}
		</>
	);
}

function FieldInput({
	fl,
	value,
	fixed,
	error,
	onChange,
}: {
	fl: Field;
	value: DraftValue | undefined;
	fixed: Json | undefined;
	error: string | undefined;
	onChange: (v: DraftValue) => void;
}) {
	const id = `fpa-f-${fl.key.replace(/\./g, '-')}`;
	const hintId = `${id}-hint`;
	const errId = `${id}-err`;
	const s = fl.spec;
	const hints = [
		fl.fact ? 'Company fact' : '',
		FIELD_HINT[fl.key] ?? '',
		s.kind === 'number' ? rangeHint(s) : '',
		s.kind === 'list' ? 'Separate values with commas' : '',
		fl.nullable
			? fl.fact
				? 'empty: not set → the screens say Needs setup'
				: 'empty: not set'
			: '',
	].filter(Boolean);
	const described = [hints.length ? hintId : '', error ? errId : ''].filter(Boolean).join(' ');
	const foot = (
		<>
			{hints.length > 0 && (
				<span id={hintId} className={styles.muted}>
					{hints.join(' · ')}
				</span>
			)}
			{error && (
				<span id={errId} className={styles.error} style={{ fontSize: 12 }}>
					{error}
				</span>
			)}
		</>
	);
	const input = { width: '100%', boxSizing: 'border-box' as const };
	const aria = {
		'aria-invalid': error ? true : undefined,
		'aria-describedby': described || undefined,
	};
	switch (s.kind) {
		case 'fixed':
			return (
				<div className={f.field}>
					<span>{fl.label}</span>
					<span className={styles.row}>
						<b>{show(fixed ?? s.value)}</b>
						<span className={styles.tag}>fixed by policy</span>
					</span>
				</div>
			);
		case 'other':
			return (
				<div className={f.field}>
					<span>{fl.label}</span>
					<span className={f.mono}>{JSON.stringify(fixed ?? null)}</span>
					<span className={styles.muted}>Not editable on this page.</span>
				</div>
			);
		case 'bool':
			return (
				<div className={f.field}>
					<label className={styles.row} htmlFor={id}>
						<input
							id={id}
							type="checkbox"
							checked={value === true}
							onChange={(e) => onChange(e.target.checked)}
							{...aria}
						/>
						<span>{fl.label}</span>
					</label>
					{foot}
				</div>
			);
		case 'enum':
			return (
				<div className={f.field}>
					<label htmlFor={id}>{fl.label}</label>
					<select
						id={id}
						className={styles.select}
						style={input}
						value={str(value)}
						onChange={(e) => onChange(e.target.value)}
						{...aria}
					>
						{fl.nullable && <option value="">Not set</option>}
						{s.options.map((o) => (
							<option key={o} value={o}>
								{optionLabel(o)}
							</option>
						))}
					</select>
					{foot}
				</div>
			);
		case 'number':
			return (
				<div className={f.field}>
					<label htmlFor={id}>{fl.label}</label>
					<input
						id={id}
						type="number"
						inputMode={s.integer ? 'numeric' : 'decimal'}
						step={s.integer ? 1 : 'any'}
						min={s.loEx ? undefined : s.lo}
						max={s.hiEx ? undefined : s.hi}
						className={styles.select}
						style={input}
						value={str(value)}
						placeholder={fl.nullable ? 'Not set' : undefined}
						onChange={(e) => onChange(e.target.value)}
						{...aria}
					/>
					{foot}
				</div>
			);
		case 'text':
		case 'list':
			return (
				<div className={f.field}>
					<label htmlFor={id}>{fl.label}</label>
					<input
						id={id}
						type="text"
						className={styles.select}
						style={input}
						value={str(value)}
						placeholder={fl.nullable ? 'Not set' : undefined}
						onChange={(e) => onChange(e.target.value)}
						{...aria}
					/>
					{foot}
				</div>
			);
		case 'multi': {
			const cur = isStrings(value) ? value : [];
			const move = (i: number) => {
				const n = [...cur];
				const a = n[i - 1];
				const b = n[i];
				if (a === undefined || b === undefined) return;
				n[i - 1] = b;
				n[i] = a;
				onChange(n);
			};
			return (
				<fieldset
					className={f.field}
					style={{ border: 0, padding: 0, margin: 0, minWidth: 0 }}
					aria-describedby={described || undefined}
				>
					<legend style={{ padding: 0 }}>{fl.label}</legend>
					<div className={styles.row}>
						{s.options.map((o) => (
							<label key={o} className={styles.row} style={{ gap: 4 }}>
								<input
									type="checkbox"
									checked={cur.includes(o)}
									onChange={(e) =>
										onChange(
											e.target.checked
												? [...cur, o]
												: cur.filter((x) => x !== o),
										)
									}
								/>
								{optionLabel(o)}
							</label>
						))}
					</div>
					{s.ordered && cur.length > 1 && (
						<ol className={styles.muted} style={{ margin: 0, paddingInlineStart: 18 }}>
							{cur.map((o, i) => (
								<li key={o}>
									{optionLabel(o)}{' '}
									{i > 0 && (
										<button
											type="button"
											className={styles.pill}
											aria-label={`Move ${optionLabel(o)} up`}
											onClick={() => move(i)}
										>
											↑ up
										</button>
									)}
								</li>
							))}
						</ol>
					)}
					{foot}
				</fieldset>
			);
		}
		case 'map': {
			const rows = isPairs(value) ? value : [];
			const setRow = (i: number, p: Pair) => onChange(rows.map((r, j) => (j === i ? p : r)));
			return (
				<fieldset
					className={f.field}
					style={{ border: 0, padding: 0, margin: 0, minWidth: 0 }}
					aria-describedby={described || undefined}
				>
					<legend style={{ padding: 0 }}>{fl.label}</legend>
					{rows.length === 0 && <span className={styles.muted}>Nothing set.</span>}
					{rows.map(([k, v], i) => (
						<div key={i} className={styles.row} style={{ flexWrap: 'nowrap' }}>
							<input
								type="text"
								aria-label={`${fl.label}: key ${i + 1}`}
								className={styles.select}
								style={{ ...input, flex: 1, minWidth: 0 }}
								value={k}
								onChange={(e) => setRow(i, [e.target.value, v])}
							/>
							<input
								type={s.item === 'string' ? 'text' : 'number'}
								step={s.item === 'integer' ? 1 : 'any'}
								aria-label={`${fl.label}: value ${i + 1}`}
								className={styles.select}
								style={{ ...input, flex: 1, minWidth: 0 }}
								value={v}
								onChange={(e) => setRow(i, [k, e.target.value])}
							/>
							<button
								type="button"
								className={styles.pill}
								aria-label={`Remove row ${i + 1} of ${fl.label}`}
								onClick={() => onChange(rows.filter((_, j) => j !== i))}
							>
								×
							</button>
						</div>
					))}
					<span>
						<button
							type="button"
							className={styles.pill}
							onClick={() => onChange([...rows, ['', '']])}
						>
							Add a row
						</button>
					</span>
					{foot}
				</fieldset>
			);
		}
	}
}

function SaveDialog({
	version,
	settings,
	changes,
	onClose,
	onSaved,
	onStale,
	onInvalid,
}: {
	version: number;
	settings: Obj;
	changes: { key: string; label: string; from: string; to: string }[];
	onClose: () => void;
	onSaved: (c: Current) => void;
	onStale: (message: string) => void;
	onInvalid: (errs: { loc: string; msg: string }[]) => void;
}) {
	const [reason, setReason] = useState('');
	const [busy, setBusy] = useState(false);
	const [err, setErr] = useState<string | null>(null);
	const go = async () => {
		setBusy(true);
		setErr(null);
		try {
			onSaved(
				await put<Current>('/fpa/admin/settings', {
					settings,
					reason: reason.trim(),
					expected_version: version,
				}),
			);
		} catch (e) {
			const x = asFpa(e);
			setBusy(false);
			if (x.status === 409 && x.code === 'STALE_VERSION') return onStale(x.message);
			const errs = fromDetail<{ loc: string; msg: string }>(x, 'errors');
			if (x.status === 422 && errs.length) return onInvalid(errs);
			setErr(x.message);
		}
	};
	return (
		<Dialog
			title="Save the FP&A settings as a new version"
			sub={`Version ${version + 1}, after version ${version}`}
			onClose={onClose}
		>
			<Section title={`What changes (${changes.length})`}>
				<ul className={f.evidence}>
					{changes.map((c) => (
						<li key={c.key}>
							<b>{c.label}</b>: {c.from} → {c.to}
						</li>
					))}
				</ul>
			</Section>
			<ReasonField value={reason} onChange={setReason} min={10} />
			{err && (
				<p className={w.error} role="alert">
					{err}
				</p>
			)}
			<div className={w.row}>
				<button
					type="button"
					className={w.primary}
					disabled={busy || reason.trim().length < 10}
					onClick={() => void go()}
				>
					{busy ? 'Saving…' : `Save version ${version + 1}`}
				</button>
				<button type="button" className={w.ghost} onClick={onClose}>
					Cancel
				</button>
			</div>
		</Dialog>
	);
}

// ------------------------------------------------------------------------------------------------ Data scopes

const KIND_LABEL: Record<ScopeKind, string> = {
	all: 'All of the organisation',
	entity: 'Entity',
	bu: 'Business unit',
	cost_center: 'Cost centre',
};
const KINDS: ScopeKind[] = ['all', 'entity', 'bu', 'cost_center'];
const scopeText = (k: ScopeKind, ref: string) =>
	k === 'all' ? KIND_LABEL.all : `${KIND_LABEL[k]} ${ref}`;
type Pending = { user: string; name: string; kind: ScopeKind; ref: string; on: boolean };

function ScopesPanel({ res, workRoles }: { res: Loaded<ScopesView>; workRoles: WorkRoles | null }) {
	const [pending, setPending] = useState<Pending | null>(null);
	const [done, setDone] = useState<string | null>(null);
	const { reload } = res;
	const close = useCallback(() => setPending(null), []);
	const onDone = useCallback(
		(message: string) => {
			setPending(null);
			setDone(message);
			reload();
		},
		[reload],
	);
	if (res.error && !res.data) return <Problem error={res.error} />;
	if (!res.data) return <Loading what="Loading the people and their scopes…" />;
	const d = res.data;
	const me = workRoles?.me ?? null;
	const roleLabel = (r: string) => workRoles?.roles.find((x) => x.id === r)?.label ?? human(r);
	const byUser: Record<string, ScopeRow[]> = {};
	for (const r of d.scopes) (byUser[r.user_id] ??= []).push(r);
	const ids = [...new Set([...Object.keys(d.people), ...Object.keys(byUser)])].sort((a, b) =>
		nameOf(d.people, a).localeCompare(nameOf(d.people, b)),
	);
	return (
		<>
			<article className={styles.panel} aria-label="About data scopes">
				<h2>Who sees which FP&amp;A figures</h2>
				<p className={styles.muted}>
					A business role says what a person may do (granted on{' '}
					<a className={styles.link} href="/admin/work-roles">
						Work roles
					</a>
					); a data scope says which figures they see: all of the organisation, an entity,
					a business unit or a cost centre. A grant on a parent covers its children.
				</p>
				<p className={styles.muted}>
					<b>A person without a scope sees no FP&amp;A figure</b>: a missing scope is a
					deny, never “all”. Nobody changes their own scope; another administrator does,
					with a reason.
				</p>
			</article>
			{done && (
				<p className={styles.muted} role="status">
					<Status value="Done" /> {done}
				</p>
			)}
			{KINDS.filter((k) => k !== 'all').map((k) => (
				<datalist key={k} id={`fpa-refs-${k}`}>
					{[...new Set(d.scopes.filter((r) => r.kind === k).map((r) => r.ref))].map(
						(r) => (
							<option key={r} value={r} />
						),
					)}
				</datalist>
			))}
			{ids.length === 0 ? (
				<p className={styles.muted}>Nobody in this organisation yet.</p>
			) : (
				<ul className={styles.feed} aria-label="People and their FP&A scopes">
					{ids.map((id) => (
						<PersonScopes
							key={id}
							id={id}
							person={d.people[id] ?? null}
							roles={(d.roles[id] ?? []).map(roleLabel)}
							scopes={byUser[id] ?? []}
							self={id === me}
							granter={(g) => nameOf(d.people, g)}
							onAsk={setPending}
						/>
					))}
				</ul>
			)}
			{pending && <ScopeDialog p={pending} onClose={close} onDone={onDone} />}
		</>
	);
}

function PersonScopes({
	id,
	person,
	roles,
	scopes,
	self,
	granter,
	onAsk,
}: {
	id: string;
	person: Person | null;
	roles: string[];
	scopes: ScopeRow[];
	self: boolean;
	granter: (id: string) => string;
	onAsk: (p: Pending) => void;
}) {
	const [kind, setKind] = useState<ScopeKind>('entity');
	const [ref, setRef] = useState('');
	const name = person?.name ?? id;
	const member = person !== null;
	const editable = member && !self;
	const kindId = `fpa-kind-${id}`;
	const refId = `fpa-ref-${id}`;
	return (
		<li className={styles.feedItem}>
			<div className={styles.row} style={{ justifyContent: 'space-between' }}>
				<span style={{ minWidth: 0, overflowWrap: 'anywhere' }}>
					<b data-no-translate>{name}</b>{' '}
					{person?.email && (
						<span className={styles.muted} data-no-translate>
							{person.email}
						</span>
					)}
				</span>
				{self && <span className={styles.tag}>You</span>}
				{!member && <span className={styles.tag}>Not a member of the organisation</span>}
			</div>
			<div className={styles.row}>
				<span className={styles.muted}>Work roles:</span>
				{roles.length ? (
					roles.map((r) => (
						<span key={r} className={styles.tag}>
							{r}
						</span>
					))
				) : (
					<span className={styles.muted}>none</span>
				)}
			</div>
			<div className={styles.row}>
				<span className={styles.muted}>FP&amp;A scope:</span>
				{scopes.length === 0 ? (
					<Status value="Needs a scope: sees no FP&A figure" />
				) : (
					scopes.map((s) => (
						<span
							key={`${s.kind}:${s.ref}`}
							className={styles.pillOn}
							style={{ cursor: 'default', display: 'inline-flex', gap: 6 }}
							title={`Granted by ${granter(s.granted_by)} · ${when(s.granted_at)}`}
						>
							<span data-no-translate>{scopeText(s.kind, s.ref)}</span>
							{editable && (
								<button
									type="button"
									className={styles.link}
									style={{
										background: 'none',
										border: 0,
										padding: 0,
										cursor: 'pointer',
									}}
									aria-label={`Remove the scope ${scopeText(s.kind, s.ref)} from ${name}`}
									onClick={() =>
										onAsk({
											user: id,
											name,
											kind: s.kind,
											ref: s.ref,
											on: false,
										})
									}
								>
									×
								</button>
							)}
						</span>
					))
				)}
			</div>
			{self ? (
				<p className={styles.muted}>Nobody changes their own FP&amp;A scope.</p>
			) : editable ? (
				<form
					className={styles.row}
					onSubmit={(e) => {
						e.preventDefault();
						onAsk({
							user: id,
							name,
							kind,
							ref: kind === 'all' ? '*' : ref.trim(),
							on: true,
						});
					}}
				>
					<label className={styles.muted} htmlFor={kindId}>
						Grant
					</label>
					<select
						id={kindId}
						className={styles.select}
						value={kind}
						onChange={(e) => setKind(e.target.value as ScopeKind)}
					>
						{KINDS.map((k) => (
							<option key={k} value={k}>
								{KIND_LABEL[k]}
							</option>
						))}
					</select>
					{kind !== 'all' && (
						<>
							<label className={styles.muted} htmlFor={refId}>
								id
							</label>
							<input
								id={refId}
								className={styles.select}
								style={{ width: 140, maxWidth: '100%' }}
								list={`fpa-refs-${kind}`}
								value={ref}
								onChange={(e) => setRef(e.target.value)}
								required
								aria-describedby={`${refId}-hint`}
							/>
							<span id={`${refId}-hint`} className={styles.muted}>
								as in the company data; an unknown id is refused
							</span>
						</>
					)}
					<button
						type="submit"
						className={styles.pill}
						disabled={kind !== 'all' && !ref.trim()}
					>
						Grant…
					</button>
				</form>
			) : null}
		</li>
	);
}

function ScopeDialog({
	p,
	onClose,
	onDone,
}: {
	p: Pending;
	onClose: () => void;
	onDone: (message: string) => void;
}) {
	const [reason, setReason] = useState('');
	const [busy, setBusy] = useState(false);
	const [err, setErr] = useState<string | null>(null);
	const what = scopeText(p.kind, p.ref);
	const go = async () => {
		setBusy(true);
		setErr(null);
		try {
			await post<{ ok: boolean }>('/fpa/admin/scopes', {
				user_id: p.user,
				kind: p.kind,
				ref: p.ref,
				on: p.on,
				reason: reason.trim(),
			});
			onDone(p.on ? `${p.name} now sees ${what}.` : `${what} removed from ${p.name}.`);
		} catch (e) {
			setErr(asFpa(e).message);
			setBusy(false);
		}
	};
	return (
		<Dialog
			title={p.on ? 'Grant an FP&A data scope' : 'Remove an FP&A data scope'}
			sub={
				<>
					<span data-no-translate>{p.name}</span> · {what}
				</>
			}
			onClose={onClose}
		>
			<p className={w.small}>
				{p.on
					? 'The person then sees the FP&A figures of this scope (and of everything under it), within what their business roles allow.'
					: 'Without any scope left, the person sees no FP&A figure.'}
			</p>
			<ReasonField value={reason} onChange={setReason} min={5} />
			{err && (
				<p className={w.error} role="alert">
					{err}
				</p>
			)}
			<div className={w.row}>
				<button
					type="button"
					className={p.on ? w.primary : w.danger}
					disabled={busy || reason.trim().length < 5}
					onClick={() => void go()}
				>
					{busy ? 'Saving…' : p.on ? 'Grant' : 'Remove'}
				</button>
				<button type="button" className={w.ghost} onClick={onClose}>
					Cancel
				</button>
			</div>
		</Dialog>
	);
}
