'use client';

/* Admin → Modules (owner, 20 Nov 2026): the product catalogue's modules on top, each its own card with its features
   and the one agent of each feature; under Budgeting & FP&A what runs for the organisation today (the FP&A cockpit's
   dashboards and the module's own settings), switched on or off and given its defaults there, and the workflows its
   workspaces run, each step opening its screen (ModuleWorkflows.tsx). The older modules are
   on their own tab, Deprecated, at the end. Every change asks for a reason and is recorded in the audit trail.
   The look is the Data & AI Flow Explorer's (hero, view tabs, filter bar, KPI cards; owner, 20 Nov 2026), and every
   module and every section in it is folded shut by default with a one-line summary (Fold, modules.module.css). */

import { useCallback, useEffect, useId, useState, type ReactNode } from 'react';
import { useReasonDialog } from '@components/predict/ReasonDialog';
import { AgentTable, type Agent } from './AgentTable';
import { DashboardPreview } from './DashboardPreview';
import { ModuleAgentsTable, ModuleRoster, type Roster } from './ModuleRoster';
import { ModuleWorkflows } from './ModuleWorkflows';
import { type Catalogue } from './ProductCatalogue';
import styles from './admin.module.css';
import fx from './flow/flow.module.css';
import m$ from './modules.module.css';
import { plainError } from '@lib/failText';
import { adminBrowserService } from '@core/services/browser/admin';
import { requestAdminMetrics } from '@core/services/browser/adminOperations';

type Mod = {
	id: string;
	title: string;
	description: string;
	status?: string;
	/** the product module it is part of (module.yaml store_module), e.g. the FP&A cockpit in Budgeting & FP&A */
	store_module?: string;
	/** a module package's features (module.yaml features): its dashboards, its agent, on or off for the organisation */
	features?: {
		code: string;
		name: string;
		dashboards: string[];
		agent: string | null;
		on: boolean;
	}[];
	function_labels: string[];
	enabled: boolean;
	available: boolean;
	dashboards: { id: string; title: string; fits_profile: boolean; default: boolean }[];
	start_dashboard: string | null;
	default_period: string | null;
	/** who may use the module: everyone in the organisation, or the people and business functions named */
	access?: { everyone: boolean; people: string[]; functions: string[] };
	/** the module's agents from the one registry (agents_registry.module_roster), with runs, tokens and cost */
	roster?: Roster | null;
	settings: Record<string, number>;
	/* each setting's unit: a manifest's settings are percentages (5 = 5 %), a SQL pack's thresholds shares (0.08) */
	settings_meta?: Record<
		string,
		{ unit: 'percent' | 'share' | 'amount'; label: string | null; min: number; max: number }
	>;
};
type View = {
	organisation: string;
	periods: { value: string; label: string }[];
	pack_default_period: string;
	modules: Mod[];
	product?: Catalogue | null;
	people?: { user_id: string; name: string; admin: boolean }[];
	functions?: { id: string; label: string }[];
};

/** A folding row (owner, 20 Nov 2026: "everything collapsed by default"): closed, it shows its title and a one-line
    summary; open, the body grows in with the liquid reveal. ``actions`` stay on the closed row (a module's switch). */
function Fold({
	title,
	summary,
	actions,
	big = false,
	children,
}: {
	title: ReactNode;
	summary?: ReactNode;
	actions?: ReactNode;
	big?: boolean;
	children: ReactNode;
}) {
	const [open, setOpen] = useState(false);
	const id = useId();
	return (
		<div className={big ? m$.card : m$.section} data-open={open}>
			<div className={m$.head}>
				<button
					type="button"
					className={m$.toggle}
					aria-expanded={open}
					aria-controls={id}
					onClick={() => setOpen((o) => !o)}
				>
					<span className={m$.chev} aria-hidden>
						›
					</span>
					<span className={m$.titles}>
						<span className={m$.title}>{title}</span>
						{summary ? <span className={m$.summary}>{summary}</span> : null}
					</span>
				</button>
				{actions ? <span className={m$.actions}>{actions}</span> : null}
			</div>
			<div id={id} className={m$.body} inert={!open}>
				<div className={m$.inner}>
					<div className={m$.content}>{children}</div>
				</div>
			</div>
		</div>
	);
}

/** Who may use the module (owner, 20 Nov 2026; deny-default since B-04, 26 Nov 2026). Only the people and business
    functions named here, the CFO and the administrators; nobody else, also not someone who joins later. The API
    enforces it on the module's dashboards, routes, Work steps and agents from the next request on. */
function ModuleAccess({
	m,
	v,
	onSave,
}: {
	m: Mod;
	v: View;
	onSave: (patch: Record<string, unknown>, title: string) => Promise<void>;
}) {
	const a = m.access ?? { everyone: false, people: [], functions: [] };
	const named = [...a.functions, ...a.people];
	const [editing, setEditing] = useState(false);
	const [people, setPeople] = useState<string[]>(a.people);
	const [fns, setFns] = useState<string[]>(a.functions);
	const nameOf = (id: string) => v.people?.find((p) => p.user_id === id)?.name ?? id;
	const fnOf = (id: string) => v.functions?.find((f) => f.id === id)?.label ?? id;
	const flip = (list: string[], set: (x: string[]) => void, id: string) =>
		set(list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);
	return (
		<div>
			<p className={styles.muted} style={{ marginBottom: 6 }}>
				Who has access:{' '}
				<b>
					{a.everyone
						? 'everyone in the organisation today'
						: named.length
							? [...a.functions.map(fnOf), ...a.people.map(nameOf)].join(', ')
							: 'nobody named'}
				</b>
				{', and the CFO and administrators. Someone who joins later needs a grant.'}
			</p>
			{!editing ? (
				<button type="button" className={styles.pill} onClick={() => setEditing(true)}>
					Change who has access
				</button>
			) : (
				<div className={styles.panel}>
					<fieldset className={styles.row}>
						<legend className={styles.muted}>Business functions</legend>
						{(v.functions ?? []).map((f) => (
							<button
								key={f.id}
								type="button"
								aria-pressed={fns.includes(f.id)}
								className={fns.includes(f.id) ? styles.pillOn : styles.pill}
								onClick={() => flip(fns, setFns, f.id)}
							>
								{f.label}
							</button>
						))}
					</fieldset>
					<fieldset className={styles.row}>
						<legend className={styles.muted}>People</legend>
						{(v.people ?? [])
							.filter((p) => !p.admin)
							.map((p) => (
								<button
									key={p.user_id}
									type="button"
									aria-pressed={people.includes(p.user_id)}
									className={
										people.includes(p.user_id) ? styles.pillOn : styles.pill
									}
									onClick={() => flip(people, setPeople, p.user_id)}
								>
									{p.name}
								</button>
							))}
					</fieldset>
					<div className={styles.row}>
						<button
							type="button"
							className={styles.primaryBtn}
							onClick={() =>
								void onSave(
									{ access_people: people, access_functions: fns },
									`Change who has access to ${m.title}`,
								).then(() => setEditing(false))
							}
						>
							Save access
						</button>
						{!a.everyone && (
							<button
								type="button"
								className={styles.pill}
								onClick={() =>
									void onSave(
										{ access_open: true },
										`Give everyone in the organisation today access to ${m.title}`,
									).then(() => setEditing(false))
								}
							>
								Give everyone today access
							</button>
						)}
						<button
							type="button"
							className={styles.pill}
							onClick={() => setEditing(false)}
						>
							Cancel
						</button>
					</div>
				</div>
			)}
		</div>
	);
}

const LABEL: Record<string, string> = {
	stage3_critical: 'Stage 3 share: critical from',
	stage3_high: 'Stage 3 share: high from',
	stage3_medium: 'Stage 3 share: medium from',
	growth_weak: 'Growth: weak coverage from',
	growth_watch: 'Growth: needs improvement from',
};

/* the value as the person reads and types it (a share in %, a percentage or an amount as it is), and back to the
   module's own unit */
const asIs = (m: Mod, k: string) => m.settings_meta?.[k]?.unit !== 'share';
const toPct = (m: Mod, k: string, x: number) => (asIs(m, k) ? x : Math.round(x * 10000) / 100);
const fromPct = (m: Mod, k: string, x: number) => (asIs(m, k) ? x : x / 100);

function ModuleCard({
	agents,
	m,
	v,
	onSave,
	switchable = true,
}: {
	agents: Agent[];
	m: Mod;
	v: View;
	onSave: (patch: Record<string, unknown>, title: string) => Promise<void>;
	/** false under a product module, whose row already carries the switch (owner, 20 Nov 2026: "still overlap") */
	switchable?: boolean;
}) {
	const [dd, setDd] = useState<string[]>(m.dashboards.filter((d) => d.default).map((d) => d.id));
	// the order of the dashboards (the API returns them in the saved order): toggle bar and All dashboards follow it
	const [order, setOrder] = useState<string[]>(m.dashboards.map((d) => d.id));
	const [dragging, setDragging] = useState<string | null>(null);
	const [preview, setPreview] = useState<string | null>(null);
	const move = (id: string, to: number) =>
		setOrder((o) => {
			const from = o.indexOf(id);
			if (from < 0 || to < 0 || to >= o.length || from === to) return o;
			const next = o.filter((x) => x !== id);
			next.splice(to, 0, id);
			return next;
		});
	const toggle = (id: string) =>
		setDd((x) => (x.includes(id) ? x.filter((i) => i !== id) : [...x, id]));
	const byId = Object.fromEntries(m.dashboards.map((d) => [d.id, d]));
	const [start, setStart] = useState(m.start_dashboard ?? '');
	const [period, setPeriod] = useState(m.default_period ?? '');
	const [thr, setThr] = useState<Record<string, string>>(
		Object.fromEntries(Object.entries(m.settings).map(([k, x]) => [k, String(toPct(m, k, x))])),
	);
	const outOfRange = (k: string) => {
		const meta = m.settings_meta?.[k];
		const n = Number(thr[k]);
		return (
			thr[k].trim() === '' ||
			!Number.isFinite(n) ||
			n < toPct(m, k, meta?.min ?? 0) ||
			n > toPct(m, k, meta?.max ?? (meta?.unit === 'share' ? 1 : 100))
		);
	};
	const bad = Object.keys(thr).some(outOfRange);
	const changed =
		dd.join() !==
			m.dashboards
				.filter((d) => d.default)
				.map((d) => d.id)
				.join() ||
		order.join() !== m.dashboards.map((d) => d.id).join() ||
		start !== (m.start_dashboard ?? '') ||
		period !== (m.default_period ?? '') ||
		Object.entries(thr).some(
			([k, x]) => Math.abs(fromPct(m, k, Number(x)) - m.settings[k]) > 1e-9,
		);
	const onCount = order.filter((id) => dd.includes(id)).length;
	const access = m.access ?? { everyone: false, people: [], functions: [] };
	const nAgents = m.roster ? m.roster.agents.length : agents.length;
	const nShown =
		m.roster && !switchable
			? m.roster.agents.filter((a) => a.kind !== 'feature').length
			: nAgents;
	return (
		<Fold
			title={m.title}
			summary={[
				m.enabled ? 'On' : m.available ? 'Off' : 'Not set up',
				m.dashboards.length ? `${onCount} of ${m.dashboards.length} dashboards on` : null,
				m.enabled
					? access.everyone
						? 'everyone today has access'
						: access.people.length || access.functions.length
							? 'limited access'
							: 'CFO and administrators only'
					: null,
				`${nAgents} agent${nAgents === 1 ? '' : 's'}`,
			]
				.filter(Boolean)
				.join(' · ')}
			actions={
				switchable ? (
					<Toggle
						on={m.enabled}
						label={`${m.enabled ? 'Switch off' : 'Switch on'} ${m.title}`}
						disabled={!m.available && !m.enabled}
						why={
							!m.available
								? 'No dashboards are set up for this module in your organisation yet'
								: undefined
						}
						onFlip={() =>
							void onSave(
								{ enabled: !m.enabled },
								`${m.enabled ? 'Switch off' : 'Switch on'} ${m.title}`,
							)
						}
					/>
				) : undefined
			}
		>
			<p className={styles.muted}>
				{m.description} · For {m.function_labels.join(', ')}
			</p>
			{m.enabled && (
				<Fold
					title="Who has access"
					summary={
						access.everyone
							? 'Everyone in the organisation today, the CFO and administrators'
							: `${access.functions.length} function${access.functions.length === 1 ? '' : 's'} · ${access.people.length} ${access.people.length === 1 ? 'person' : 'people'}, the CFO and administrators`
					}
				>
					<ModuleAccess m={m} v={v} onSave={onSave} />
				</Fold>
			)}
			{m.enabled && m.dashboards.length > 0 && (
				<Fold
					title="Dashboards and defaults"
					summary={`${onCount} of ${m.dashboards.length} on by default · starts on ${(start && byId[start]?.title) || 'the first in the list'} · ${changed ? 'unsaved changes' : 'saved'}`}
				>
					<div>
						<p className={styles.muted} style={{ marginBottom: 6 }}>
							Dashboards on by default
						</p>
						<p className={styles.muted} id={`order-help-${m.id}`}>
							Press a dashboard to preview it and switch it on or off. Drag to change
							the order, or focus one and press Alt with the arrow keys; the dashboard
							toggle bar and All dashboards follow this order.
						</p>
						<ul className={styles.sortList} aria-label="Dashboards, in order">
							{order.map((id, i) => {
								const d = byId[id];
								if (!d) return null;
								return (
									<li
										key={id}
										className={styles.sortItem}
										draggable
										data-dragging={dragging === id}
										onDragStart={(e) => {
											setDragging(id);
											e.dataTransfer.effectAllowed = 'move';
										}}
										onDragEnd={() => setDragging(null)}
										onDragOver={(e) => {
											e.preventDefault();
											if (dragging && dragging !== id) move(dragging, i);
										}}
										onDrop={(e) => e.preventDefault()}
									>
										<span className={styles.sortHandle} aria-hidden>
											⋮⋮
										</span>
										<button
											type="button"
											className={
												dd.includes(id) ? styles.pillOn : styles.pill
											}
											aria-describedby={`order-help-${m.id}`}
											aria-label={`${d.title}, ${dd.includes(id) ? 'on' : 'off'} by default, position ${i + 1} of ${order.length}`}
											title={
												d.fits_profile
													? undefined
													: 'Hidden for this type of organisation'
											}
											onClick={() => setPreview(id)}
											onKeyDown={(e) => {
												if (!e.altKey) return;
												if (e.key === 'ArrowUp' || e.key === 'ArrowLeft') {
													e.preventDefault();
													move(id, i - 1);
												} else if (
													e.key === 'ArrowDown' ||
													e.key === 'ArrowRight'
												) {
													e.preventDefault();
													move(id, i + 1);
												}
											}}
										>
											{d.title}
										</button>
									</li>
								);
							})}
						</ul>
						{preview && byId[preview] ? (
							<DashboardPreview
								id={preview}
								title={byId[preview].title}
								on={dd.includes(preview)}
								onToggle={() => toggle(preview)}
								onClose={() => setPreview(null)}
							/>
						) : null}
					</div>
					<div className={styles.row} style={{ gap: 14 }}>
						<label className={styles.muted}>
							Start dashboard{' '}
							<select
								className={styles.select}
								value={start}
								onChange={(e) => setStart(e.target.value)}
							>
								<option value="">First in the list</option>
								{order
									.map((id) => byId[id])
									.filter((d) => d && dd.includes(d.id))
									.map((d) => (
										<option key={d.id} value={d.id}>
											{d.title}
										</option>
									))}
							</select>
						</label>
						<label className={styles.muted}>
							Default period{' '}
							<select
								className={styles.select}
								value={period}
								onChange={(e) => setPeriod(e.target.value)}
							>
								<option value="">{`Default (${v.periods.find((p) => p.value === v.pack_default_period)?.label ?? ''})`}</option>
								{v.periods.map((p) => (
									<option key={p.value} value={p.value}>
										{p.label}
									</option>
								))}
							</select>
						</label>
					</div>
					{Object.keys(thr).length > 0 && (
						<div>
							<p className={styles.muted} style={{ marginBottom: 6 }}>
								Thresholds (the organisation&apos;s policy; a person can set their
								own in Personalization)
							</p>
							<div className={styles.row} style={{ gap: 14 }}>
								{Object.keys(thr).map((k) => (
									<label key={k} className={styles.muted}>
										{m.settings_meta?.[k]?.label ??
											LABEL[k] ??
											k.replace(/_/g, ' ')}{' '}
										<input
											className={styles.select}
											style={{ width: 70 }}
											inputMode="decimal"
											aria-invalid={outOfRange(k)}
											value={thr[k]}
											onChange={(e) =>
												setThr((x) => ({ ...x, [k]: e.target.value }))
											}
										/>
										{m.settings_meta?.[k]?.unit === 'amount' ? 'USD m' : '%'}
									</label>
								))}
							</div>
						</div>
					)}
					<div className={styles.row} style={{ justifyContent: 'flex-end' }}>
						<button
							type="button"
							className={styles.primaryBtn}
							disabled={!changed || bad || dd.length === 0}
							title={bad ? 'A threshold is outside its range' : undefined}
							onClick={() =>
								onSave(
									{
										default_dashboards: dd,
										dashboard_order: order,
										start_dashboard: start,
										default_period: period,
										settings: Object.fromEntries(
											Object.entries(thr).map(([k, x]) => [
												k,
												fromPct(m, k, Number(x)),
											]),
										),
									},
									`Save the defaults of ${m.title}`,
								)
							}
						>
							Save defaults
						</button>
					</div>
				</Fold>
			)}
			{switchable ? (
				<Fold
					title="Agents of this module"
					summary={`${nShown} agent${nShown === 1 ? '' : 's'}${!switchable && m.roster ? ' · a feature’s agent is in its feature’s row' : ''}${!m.enabled && nShown > 0 ? ' · they work once the module is on' : ''}`}
				>
					{m.roster ? (
						<ModuleRoster roster={m.roster} />
					) : agents.length === 0 ? (
						<p className={styles.muted}>
							This module has no agents of its own; the default agents serve it.
						</p>
					) : (
						<AgentTable agents={agents} table="ai_agent_run" />
					)}
				</Fold>
			) : null}
		</Fold>
	);
}

/** The one agent of a feature: the Chief of Staff's specialist placed there, else a working module agent. */
type FeatureAgent = { name: string; role: string; on: boolean; soon?: boolean };
type TeamRow = {
	id: string;
	name: string;
	figure: string;
	role: string;
	enabled: boolean;
	store_module?: string | null;
	store_feature?: string | null;
};
const PERSON: Record<string, string> = {
	mariam: 'Mariam',
	noura: 'Noura',
	youssef: 'Youssef',
	salma: 'Salma',
	faisal: 'Faisal',
	nour: 'Nour',
	khalid: 'Khalid',
	rashid: 'Rashid',
	omar: 'Omar',
	aisha: 'Aisha',
};

/** The on/off switch of Admin → Modules (owner, 20 Nov 2026: "a yellow toggle on the right to switch them on and
    off"): yellow when on; disabled, with the reason in its tooltip, when there is nothing to switch. */
function Toggle({
	on,
	label,
	disabled = false,
	why,
	onFlip,
}: {
	on: boolean;
	label: string;
	disabled?: boolean;
	why?: string;
	onFlip: (on: boolean) => void;
}) {
	return (
		<button
			type="button"
			role="switch"
			aria-checked={on}
			aria-label={label}
			title={why ?? (on ? 'On · switch off' : 'Off · switch on')}
			disabled={disabled}
			className={m$.switch}
			onClick={(e) => {
				e.stopPropagation();
				onFlip(!on);
			}}
		>
			<span className={m$.knob} aria-hidden />
		</button>
	);
}

/** A feature switched on or off for the organisation: its dashboards leave the switcher and its agent is not called. */
function FeatureSwitch({
	sw,
	onFlip,
}: {
	sw: NonNullable<Mod['features']>[number] | undefined;
	onFlip: (on: boolean) => void;
}) {
	if (!sw) return null;
	return (
		<Toggle
			on={sw.on}
			label={`${sw.on ? 'Switch off' : 'Switch on'} ${sw.name}`}
			why={
				sw.dashboards.length
					? `Dashboards: ${sw.dashboards.join(', ')}`
					: 'No dashboards yet'
			}
			onFlip={onFlip}
		/>
	);
}

function ProductModuleCard({
	m,
	agentOf,
	switches,
	onFeature,
	pkgOn,
	onPackage,
	roster,
	children,
}: {
	m: Catalogue['modules'][number];
	agentOf: (moduleId: string, code: string) => FeatureAgent | null;
	/** the organisation's package of this module: its features, each switched on or off */
	switches?: Mod['features'];
	onFeature?: (code: string, on: boolean) => void;
	/** the organisation's package of this module: on or off, switched from the row */
	pkgOn?: boolean;
	onPackage?: (on: boolean) => void;
	/** the package's agents with their use: a feature's agent shows its runs and cost in its row */
	roster?: Roster;
	children?: React.ReactNode;
}) {
	const placed = m.features.map((f) => agentOf(m.id, f.code));
	const working = placed.filter((a) => a && !a.soon).length;
	const soon = placed.filter((a) => a?.soon).length;
	const featuresOn = switches?.filter((x) => x.on).length;
	const summary = [
		`${m.features.length} features`,
		featuresOn !== undefined && switches?.length
			? `${featuresOn} on for the organisation`
			: null,
		`${working} with a working agent`,
		soon ? `${soon} coming soon` : null,
		`${m.domain} domain`,
	]
		.filter(Boolean)
		.join(' · ');
	return (
		<Fold
			big
			title={m.name}
			summary={summary}
			actions={
				<Toggle
					on={!!pkgOn}
					label={`${pkgOn ? 'Switch off' : 'Switch on'} ${m.name}`}
					disabled={!onPackage}
					why={
						onPackage
							? undefined
							: 'Not set up for your organisation yet: its features have no package to switch on'
					}
					onFlip={(on) => onPackage?.(on)}
				/>
			}
		>
			<Fold
				title="Features and their agents"
				summary={`${m.features.length} features · ${working} agents working${soon ? ` · ${soon} coming soon` : ''}${roster ? ` · ${roster.agents.filter((x) => x.kind !== 'feature').length} across the module` : ''}`}
			>
				<ModuleAgentsTable
					features={m.features.map((f) => ({
						code: f.code,
						name: f.name,
						agent: agentOf(m.id, f.code),
					}))}
					roster={roster ?? null}
					link={(name) => `/admin/agents?agent=${encodeURIComponent(name)}`}
					toggle={
						switches?.length
							? (code) => (
									<FeatureSwitch
										sw={switches.find((x) => x.code === code)}
										onFlip={(on) => onFeature?.(code, on)}
									/>
								)
							: undefined
					}
				/>
			</Fold>
			{children}
		</Fold>
	);
}

export function AdminModules() {
	const [v, setV] = useState<View | null>(null);
	const [agents, setAgents] = useState<Agent[]>([]);
	const [team, setTeam] = useState<TeamRow[]>([]);
	const [tab, setTab] = useState<'modules' | 'deprecated'>('modules');
	const [q, setQ] = useState('');
	const [show, setShow] = useState<'all' | 'on' | 'off'>('all');
	useEffect(() => {
		adminBrowserService
			.getSidekickTeam()
			.then((r) => (r.ok ? r.json() : { agents: [] }))
			.then((d) => setTeam(d.agents ?? []))
			.catch(() => setTeam([]));
	}, []);
	useEffect(() => {
		adminBrowserService
			.listAgents()
			.then((r) => (r.ok ? r.json() : { agents: [] }))
			.then((d) => setAgents(d.agents ?? []))
			.catch(() => setAgents([]));
	}, []);
	const [error, setError] = useState<string | null>(null);
	const [version, setVersion] = useState(0);
	const { askReason, reasonDialog } = useReasonDialog();
	const load = useCallback(() => {
		requestAdminMetrics<View>('/api/packs/admin/modules', 'GET')
			.then((x) => {
				setV(x);
				setVersion((n) => n + 1);
			})
			.catch((e: Error) => setError(plainError(e)));
	}, []);
	useEffect(load, [load]);
	const save = async (id: string, patch: Record<string, unknown>, title: string) => {
		setError(null);
		try {
			const reason = await askReason(title, { confirm: 'Save' });
			const x = await requestAdminMetrics<View>(
				`/api/packs/admin/modules/${encodeURIComponent(id)}`,
				'PUT',
				{
					...patch,
					reason,
				},
			);
			setV(x);
			setVersion((n) => n + 1);
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') setError((e as Error).message);
		}
	};
	const deprecated = (v?.modules ?? []).filter((m) => m.status === 'deprecated');
	// one agent per feature: the specialist placed on it, else a working module agent placed on it
	const agentOf = (moduleId: string, code: string): FeatureAgent | null => {
		const fromRoster = (v?.modules ?? [])
			.find((m) => m.id === moduleId)
			?.roster?.agents.find((a) => a.feature_code === code);
		if (fromRoster) {
			const teamRow = team.find((x) => `team:${x.id}` === fromRoster.key);
			return {
				name: fromRoster.person ?? fromRoster.title,
				role: fromRoster.title,
				on: teamRow ? teamRow.enabled : fromRoster.status === 'active',
			};
		}
		const t = team.find((x) => x.store_module === moduleId && x.store_feature === code);
		if (t) return { name: PERSON[t.figure] ?? t.name, role: t.name, on: t.enabled };
		const r = agents.find(
			(x) =>
				x.store_module === moduleId &&
				x.store_feature === code &&
				x.status !== 'deprecated',
		);
		if (r?.status === 'coming_soon')
			return {
				name: r.person ?? r.name.split(' — ')[0]!,
				role: r.name.split(' — ').slice(-1)[0] ?? r.name,
				on: false,
				soon: true,
			};
		return r
			? { name: r.name.split(' — ').slice(-1)[0] ?? r.name, role: r.purpose, on: r.active }
			: null;
	};
	const card = (m: Mod, switchable = true) => (
		<ModuleCard
			key={`${m.id}-${version}`}
			agents={agents.filter((a) => a.scope === m.id)}
			m={m}
			v={v!}
			onSave={(p, t) => save(m.id, p, t)}
			switchable={switchable}
		/>
	);
	const product = v?.product?.modules ?? [];
	const live = (v?.modules ?? []).filter((m) => m.status !== 'deprecated');
	const needle = q.trim().toLowerCase();
	const shown = product.filter(
		(pm) =>
			(!needle ||
				`${pm.name} ${pm.domain} ${pm.features.map((f) => f.name).join(' ')}`
					.toLowerCase()
					.includes(needle)) &&
			(show === 'all' ||
				(show === 'on') ===
					live.some((m) => (m.store_module ?? m.id) === pm.id && m.enabled)),
	);
	const allFeatures = product.flatMap((pm) => pm.features.map((f) => agentOf(pm.id, f.code)));
	return (
		<div className={fx.page}>
			<header className={fx.hero}>
				<div>
					<p className={fx.eyebrow}>Admin · Modules</p>
					<h1>Modules</h1>
					<p className={fx.lede}>
						A business function&apos;s dashboards, agents and workflows. Switch on the
						ones {v?.organisation ?? 'your organisation'} uses, decide who may use them
						and set their defaults. Every change asks for a reason and is audited.
					</p>
				</div>
				{v ? (
					<div className={fx.heroSide}>
						<span className={fx.heroBadge}>{v.organisation}</span>
						<span className={fx.heroBadge}>
							{live.filter((m) => m.enabled).length} of {live.length} module packages
							on
						</span>
					</div>
				) : null}
			</header>
			{error && <p className={styles.error}>{error}</p>}
			{!v && !error && <div className={styles.skeleton} />}
			{v ? (
				<div className={fx.kpis}>
					{(
						[
							[product.length, 'Product modules', 'in the catalogue'],
							[
								live.filter((m) => m.enabled).length,
								'Packages on',
								`of ${live.length} for ${v.organisation}`,
							],
							[
								allFeatures.filter((a) => a && !a.soon).length,
								'Features with a working agent',
								`of ${allFeatures.length} features`,
							],
							[
								allFeatures.filter((a) => a?.soon).length,
								'Agents coming soon',
								'named, not yet built',
							],
						] as const
					).map(([n, label, sub]) => (
						<div key={label} className={fx.kpi}>
							<div>
								<b>{n}</b>
								<span>{label}</span>
								<small>{sub}</small>
							</div>
						</div>
					))}
				</div>
			) : null}
			<div className={fx.viewRow}>
				<div className={fx.viewTabs} role="tablist" aria-label="Modules">
					{(
						[
							['modules', 'Modules', v?.product?.modules.length ?? 0],
							['deprecated', 'Deprecated', deprecated.length],
						] as const
					).map(([k, label, n]) => (
						<button
							key={k}
							type="button"
							role="tab"
							aria-selected={tab === k}
							className={`${fx.viewTab} ${tab === k ? fx.viewTabOn : ''}`}
							onClick={() => setTab(k)}
						>
							{label} · {n}
						</button>
					))}
				</div>
			</div>
			{tab === 'modules' ? (
				<div className={fx.filters}>
					<label className={fx.field}>
						Find
						<input
							value={q}
							onChange={(e) => setQ(e.target.value)}
							placeholder="Module or feature"
							aria-label="Find a module or feature"
						/>
					</label>
					<span className={fx.sep} aria-hidden />
					<label className={fx.field}>
						Show
						<select
							value={show}
							onChange={(e) => setShow(e.target.value as 'all' | 'on' | 'off')}
						>
							<option value="all">All modules</option>
							<option value="on">In use</option>
							<option value="off">Not in use</option>
						</select>
					</label>
				</div>
			) : null}
			<div className={m$.list}>
				{v && tab === 'modules'
					? shown.map((pm) => {
							const runs = v.modules.filter(
								(m) =>
									m.status !== 'deprecated' && (m.store_module ?? m.id) === pm.id,
							);
							// the organisation's package of this module, whose features are switched here
							const pkg = runs.find((m) => m.id === pm.id && m.features?.length);
							return (
								<ProductModuleCard
									key={pm.id}
									m={pm}
									agentOf={agentOf}
									switches={pkg?.features}
									roster={pkg?.roster ?? undefined}
									pkgOn={pkg?.enabled}
									onPackage={
										pkg
											? (on) =>
													void save(
														pkg.id,
														{ enabled: on },
														`${on ? 'Switch on' : 'Switch off'} ${pm.name}`,
													)
											: undefined
									}
									onFeature={(code, on) => {
										if (!pkg) return;
										void save(
											pkg.id,
											{
												features_off: (pkg.features ?? [])
													.filter((x) => (x.code === code ? !on : !x.on))
													.map((x) => x.code),
											},
											`${on ? 'Switch on' : 'Switch off'} ${code} in ${pm.name}`,
										);
									}}
								>
									{runs.length ? (
										<section
											className={m$.list}
											aria-label={`What runs for ${v.organisation}`}
										>
											{runs.map((m) => card(m, false))}
										</section>
									) : (
										<section
											className={m$.list}
											aria-label={`What runs for ${v.organisation}`}
										>
											<Fold
												title={`${pm.name} for ${v.organisation}`}
												summary="Not set up yet · who has access, dashboards and defaults come with its package"
											>
												<p className={styles.muted}>
													This module has no package for {v.organisation}{' '}
													yet. Once it is set up, its switch turns it on,
													and who has access, its dashboards and defaults
													and its agents are set here, as for Budgeting
													&amp; FP&amp;A.
												</p>
											</Fold>
										</section>
									)}
									<Fold
										title="Workflows"
										summary="The processes its workspaces run; a step opens its screen"
									>
										<ModuleWorkflows
											moduleIds={[pm.id, ...runs.map((m) => m.id)]}
										/>
									</Fold>
								</ProductModuleCard>
							);
						})
					: null}
				{v && tab === 'deprecated' ? (
					<>
						<p className={styles.muted}>
							The modules before the product catalogue: their code and dashboards
							stay, their agents are no longer called (owner, 20 Nov 2026).
						</p>
						{deprecated.map((m) => card(m))}
					</>
				) : null}
				{v && tab === 'modules' && shown.length === 0 ? (
					<p className={styles.muted}>No module matches.</p>
				) : null}
			</div>
			{reasonDialog}
		</div>
	);
}
