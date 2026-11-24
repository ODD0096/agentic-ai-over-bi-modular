'use client';

/* Admin → Processes (spec §3.5, §13): the organisation's process templates and the modules' catalogue; the designer
   draws a draft's steps as a graph (React Flow), edits a step in the inspector or the whole definition as JSON,
   validates it on the server, simulates a scenario (a missing role, a failed check, a self-approval) and publishes
   an immutable version with a reason. Publication is refused while the server finds an error. */

import {
	Background,
	Controls,
	MarkerType,
	ReactFlow,
	type Edge,
	type Node,
	type NodeMouseHandler,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { workApi } from '@components/work/api';
import {
	ErrorBox,
	PageHeader,
	ReasonDialog,
	humanize,
	moduleName,
	useLoad,
	when,
} from '@components/work/ui';

/** A template's name for people: its title, never its snake_case code (audit AD7). */
const nameOf = (name: unknown, code: unknown): string => {
	const n = String(name ?? '');
	return n && !/^[a-z0-9]+(_[a-z0-9]+)+$/.test(n) ? n : humanize(String(code ?? n));
};

const STATUS: Record<string, string> = {
	active: 'Active',
	draft: 'Draft',
	retired: 'Retired',
	archived: 'Archived',
};
const statusName = (s: unknown): string => STATUS[String(s)] ?? humanize(String(s ?? ''));
import styles from '../work.module.css';

type Step = Record<string, unknown> & { key: string; type: string; title?: string };
type Def = Record<string, unknown> & {
	id: string;
	title: string;
	module_id: string;
	steps: Step[];
	layout?: Record<string, { x: number; y: number }>;
};
type Ref = {
	roles: { id: string; label: string }[];
	step_types: { id: string; label: string }[];
	not_yet: string[];
	checks: { name: string; label: string; params: Record<string, string> }[];
	excludes: string[];
	modules: string[];
};

export function ProcessTemplates() {
	const router = useRouter();
	const [n, setN] = useState(0);
	const { data, error } = useLoad(() => workApi.templates(), [n]);
	const [err, setErr] = useState<unknown>(null);
	const d = data as
		| (Ref & { templates: Record<string, unknown>[]; catalog: Record<string, unknown>[] })
		| null;
	const adopt = (m: string, f: string) =>
		workApi
			.adopt(m, f)
			.then((t) => router.push(`/admin/processes/${t.id}`))
			.catch(setErr);
	const blank = () =>
		workApi
			.newTemplate({
				id: `process_${Date.now().toString(36)}`,
				title: 'New process',
				module_id: d?.modules[0] ?? '',
				startable_by: [],
				steps: [
					{ key: 'start', type: 'START', next: 'done' },
					{ key: 'done', type: 'END' },
				],
			})
			.then((t) => {
				setN((x) => x + 1);
				router.push(`/admin/processes/${t.id}`);
			})
			.catch(setErr);
	return (
		<div className={styles.inner}>
			<PageHeader
				title="Processes"
				sub="Templates your people can start. A published version never changes; running processes keep theirs."
				actions={
					<button
						type="button"
						className={styles.cockpitBtn}
						onClick={() => void blank()}
					>
						New template
					</button>
				}
			/>
			<ErrorBox error={error ?? err} />
			{d && (
				<>
					<section className={styles.tile}>
						<h2 className={styles.h2}>Your templates</h2>
						{d.templates.length ? (
							<div className={styles.tableWrap}>
								<table className={styles.table}>
									<thead>
										<tr>
											<th>Template</th>
											<th>Module</th>
											<th>Status</th>
											<th>Published</th>
											<th>Running</th>
										</tr>
									</thead>
									<tbody>
										{d.templates.map((t) => (
											<tr key={String(t.id)}>
												<td>
													<Link
														href={`/admin/processes/${String(t.id)}`}
														className={styles.link}
													>
														{nameOf(t.name, t.code)}
													</Link>
													<div
														className={styles.small}
														style={{
															fontFamily:
																'var(--font-geist-mono), monospace',
														}}
														data-no-translate
													>
														{String(t.code)}
													</div>
												</td>
												<td>{moduleName(String(t.module_id))}</td>
												<td>{statusName(t.status)}</td>
												<td>
													{t.latest_version
														? `v${String(t.latest_version)} · ${when(String(t.published_at))}`
														: 'Draft only'}
												</td>
												<td>{String(t.running ?? 0)}</td>
											</tr>
										))}
									</tbody>
								</table>
							</div>
						) : (
							<p className={styles.empty}>
								No templates yet: adopt one from your modules below, or start a new
								one.
							</p>
						)}
					</section>
					<section className={styles.tile}>
						<h2 className={styles.h2}>From your modules</h2>
						<ul className={styles.list}>
							{d.catalog.map((c) => (
								<li
									key={`${String(c.module_id)}/${String(c.file)}`}
									className={styles.listRow}
								>
									<span className={styles.listMain}>
										<span className={styles.listTitle}>
											{c.title
												? String(c.title)
												: humanize(String(c.file).replace(/\.ya?ml$/, ''))}
										</span>
										<span className={styles.small}>
											{moduleName(String(c.module_id))} ·{' '}
											{String(c.description ?? c.error ?? '')}
										</span>
									</span>
									<button
										type="button"
										className={styles.ghost}
										disabled={!c.ok}
										onClick={() =>
											void adopt(String(c.module_id), String(c.file))
										}
									>
										Adopt as a draft
									</button>
								</li>
							))}
						</ul>
					</section>
				</>
			)}
		</div>
	);
}

function layoutOf(def: Def): Record<string, { x: number; y: number }> {
	if (def.layout && def.steps.every((s) => def.layout![s.key])) return def.layout;
	// a simple left-to-right layering from START
	const by = Object.fromEntries(def.steps.map((s) => [s.key, s]));
	const depth: Record<string, number> = {};
	const start = def.steps.find((s) => s.type === 'START')?.key;
	const q: [string, number][] = start ? [[start, 0]] : [];
	while (q.length) {
		const [k, d] = q.shift()!;
		if (depth[k] !== undefined || !by[k]) continue;
		depth[k] = d;
		for (const t of targets(by[k]!)) q.push([t, d + 1]);
	}
	const rows: Record<number, number> = {};
	const out: Record<string, { x: number; y: number }> = {};
	for (const s of def.steps) {
		const d = depth[s.key] ?? 0;
		const r = (rows[d] = (rows[d] ?? -1) + 1);
		out[s.key] = { x: d * 250, y: r * 120 };
	}
	return out;
}

function targets(s: Step): string[] {
	const out = ['next', 'on_success', 'on_failure'].map((k) => s[k]).filter(Boolean) as string[];
	for (const r of (s.routes as { next?: string }[] | undefined) ?? [])
		if (r.next) out.push(r.next);
	return out;
}

function edgesOf(def: Def): Edge[] {
	const out: Edge[] = [];
	for (const s of def.steps) {
		const add = (to: unknown, label: string, color?: string) =>
			to &&
			out.push({
				id: `${s.key}-${label}-${String(to)}`,
				source: s.key,
				target: String(to),
				label,
				markerEnd: { type: MarkerType.ArrowClosed },
				style: color ? { stroke: color } : undefined,
				labelStyle: { fontSize: 10 },
			});
		add(s.next, 'next');
		add(s.on_success, 'pass', 'var(--ff-ok-fill)');
		add(s.on_failure, 'fail', 'var(--ff-bad-fill)');
		for (const r of (s.routes as { key: string; next: string }[] | undefined) ?? [])
			add(r.next, r.key);
	}
	return out;
}

export function ProcessDesigner({ id }: { id: string }) {
	const [n, setN] = useState(0);
	const { data, error } = useLoad(() => workApi.template(id), [id, n]);
	const t = (data as { template: Record<string, unknown> } | null)?.template;
	const ref = data as unknown as Ref | null;
	const [def, setDef] = useState<Def | null>(null);
	const [rev, setRev] = useState(0);
	const [sel, setSel] = useState<string | null>(null);
	const [json, setJson] = useState<string | null>(null);
	const [report, setReport] = useState<{
		ok: boolean;
		errors: string[];
		warnings: string[];
	} | null>(null);
	const [sim, setSim] = useState<{ trace: Record<string, unknown>[]; errors?: string[] } | null>(
		null,
	);
	const [scenario, setScenario] = useState(
		'{\n  "checks": {"data_fresh": true},\n  "role_holders": null\n}',
	);
	const [err, setErr] = useState<unknown>(null);
	const [dirty, setDirty] = useState(false);
	const [publishing, setPublishing] = useState(false);
	const [retiring, setRetiring] = useState(false);

	useEffect(() => {
		if (!t) return;
		setDef(t.draft as Def);
		setRev(Number(t.draft_rev));
		setReport((data as { report: typeof report }).report);
		setDirty(false);
	}, [t, data]);

	const nodes: Node[] = useMemo(() => {
		if (!def) return [];
		const pos = layoutOf(def);
		return def.steps.map((s) => ({
			id: s.key,
			position: pos[s.key] ?? { x: 0, y: 0 },
			data: {
				label: (
					<span>
						<b>{s.title ?? s.key}</b>
						<br />
						<span className={styles.small}>
							{s.type.replace(/_/g, ' ').toLowerCase()}
							{(s.assignee as { role?: string } | undefined)?.role
								? ` · ${(s.assignee as { role: string }).role.replace(/_/g, ' ')}`
								: ''}
						</span>
					</span>
				),
			},
			className: `${styles.node} ${sel === s.key ? styles.nodeOn : ''}`,
		}));
	}, [def, sel]);
	const edges = useMemo(() => (def ? edgesOf(def) : []), [def]);

	const update = useCallback((fn: (d: Def) => Def) => {
		setDef((d) => (d ? fn(structuredClone(d)) : d));
		setDirty(true);
		setReport(null);
	}, []);
	const onNodeDragStop: NodeMouseHandler = (_e, node) =>
		update((d) => ({
			...d,
			layout: {
				...layoutOf(d),
				[node.id]: { x: Math.round(node.position.x), y: Math.round(node.position.y) },
			},
		}));

	const save = async () => {
		if (!def) return;
		try {
			const r = await workApi.saveDraft(id, def, rev);
			setRev(r.draft_rev);
			setDirty(false);
			setReport(await workApi.validate(id));
			setErr(null);
		} catch (e) {
			setErr(e);
		}
	};
	const step = def?.steps.find((s) => s.key === sel) ?? null;
	const setStep = (patch: Record<string, unknown>) =>
		update((d) => ({
			...d,
			steps: d.steps.map((s) => (s.key === sel ? { ...s, ...patch } : s)),
		}));
	const addStep = (type: string) =>
		update((d) => {
			let i = d.steps.length;
			while (d.steps.some((s) => s.key === `step_${i}`)) i++;
			const s: Step = {
				key: `step_${i}`,
				type,
				title: ref?.step_types.find((x) => x.id === type)?.label ?? type,
			};
			if (type.startsWith('HUMAN')) s.assignee = { role: ref?.roles[0]?.id };
			if (type === 'HUMAN_DECISION' || type === 'HUMAN_APPROVAL') s.routes = [];
			setSel(s.key);
			return { ...d, steps: [...d.steps, s] };
		});
	const keys = def?.steps.map((s) => s.key) ?? [];

	if (error) return <ErrorBox error={error} />;
	if (!def || !t || !ref) return <p className={styles.muted}>Opening the template…</p>;
	return (
		<div className={styles.inner}>
			<Link href="/admin/processes" className={styles.link}>
				← Processes
			</Link>
			<PageHeader
				title={nameOf(def.title, t.code)}
				sub={`${moduleName(def.module_id)} · ${statusName(t.status)} · draft revision ${rev}${dirty ? ' · unsaved changes' : ''}`}
				actions={
					<div className={styles.row}>
						<button
							type="button"
							className={styles.ghost}
							onClick={() =>
								setJson(json === null ? JSON.stringify(def, null, 2) : null)
							}
						>
							{json === null ? 'Edit as JSON' : 'Back to the graph'}
						</button>
						<button
							type="button"
							className={styles.ghost}
							disabled={!dirty}
							onClick={() => void save()}
						>
							Save draft
						</button>
						<button
							type="button"
							className={styles.primary}
							disabled={dirty || !report?.ok}
							onClick={() => setPublishing(true)}
						>
							Publish
						</button>
						{String(t.status) === 'active' && (
							<button
								type="button"
								className={styles.danger}
								onClick={() => setRetiring(true)}
							>
								Retire
							</button>
						)}
					</div>
				}
			/>
			<ErrorBox error={err} />
			{report && (
				<div className={report.ok ? styles.note : styles.error} role="status">
					{report.ok
						? 'The server validates this draft.'
						: 'The server refuses this draft:'}
					{report.errors.length > 0 && (
						<ul>
							{report.errors.map((e) => (
								<li key={e}>{e}</li>
							))}
						</ul>
					)}
					{report.warnings.length > 0 && (
						<ul>
							{report.warnings.map((e) => (
								<li key={e}>Warning: {e}</li>
							))}
						</ul>
					)}
				</div>
			)}
			{json !== null ? (
				<div className={styles.stack}>
					<textarea
						className={`${styles.textarea} ${styles.code}`}
						style={{ minHeight: 480 }}
						value={json}
						onChange={(e) => setJson(e.target.value)}
						aria-label="Definition as JSON"
					/>
					<button
						type="button"
						className={styles.ghost}
						onClick={() => {
							try {
								setDef(JSON.parse(json) as Def);
								setDirty(true);
								setJson(null);
								setErr(null);
							} catch {
								setErr(new Error('That is not valid JSON.'));
							}
						}}
					>
						Apply the JSON
					</button>
				</div>
			) : (
				<div className={styles.studio}>
					<div className={styles.canvas}>
						<ReactFlow
							nodes={nodes}
							edges={edges}
							fitView
							onNodeClick={(_e, node) => setSel(node.id)}
							onNodeDragStop={onNodeDragStop}
							nodesConnectable={false}
							proOptions={{ hideAttribution: false }}
						>
							<Background />
							<Controls showInteractive={false} />
						</ReactFlow>
					</div>
					<aside className={styles.inspector} aria-label="Step inspector">
						<p className={styles.h2}>Add a step</p>
						<div className={styles.row}>
							{ref.step_types
								.filter((s) => s.id !== 'START')
								.map((s) => (
									<button
										key={s.id}
										type="button"
										className={styles.ghost}
										onClick={() => addStep(s.id)}
									>
										+ {s.label}
									</button>
								))}
						</div>
						<p className={styles.small}>
							Not supported by this runtime yet:{' '}
							{ref.not_yet.join(', ').toLowerCase().replace(/_/g, ' ')}.
						</p>
						{step ? (
							<StepInspector
								key={step.key}
								step={step}
								keys={keys}
								ref_={ref}
								onChange={setStep}
								onRemove={() =>
									update((d) => ({
										...d,
										steps: d.steps.filter((s) => s.key !== sel),
									}))
								}
							/>
						) : (
							<p className={styles.muted}>Select a step on the graph to edit it.</p>
						)}
						<p className={styles.h2}>Process</p>
						<label className={styles.label}>
							Title
							<input
								className={styles.input}
								value={def.title}
								onChange={(e) => update((d) => ({ ...d, title: e.target.value }))}
							/>
						</label>
						<label className={styles.label}>
							Who may start it (roles)
							<select
								multiple
								className={styles.select}
								value={(def.startable_by as string[]) ?? []}
								onChange={(e) =>
									update((d) => ({
										...d,
										startable_by: [...e.target.selectedOptions].map(
											(o) => o.value,
										),
									}))
								}
							>
								{ref.roles.map((r) => (
									<option key={r.id} value={r.id}>
										{r.label}
									</option>
								))}
							</select>
						</label>
					</aside>
				</div>
			)}
			<section className={styles.tile} aria-label="Simulation">
				<h2 className={styles.h2}>Simulate</h2>
				<p className={styles.small}>
					A dry run on this draft: checks pass or fail as you say (<code>checks</code>),
					routes follow <code>routes</code>, roles are held by <code>role_holders</code>{' '}
					(null: who holds them now), and
					<code> actors</code> names who acts at a step (try the starter on an approval).
				</p>
				<textarea
					className={`${styles.textarea} ${styles.code}`}
					value={scenario}
					onChange={(e) => setScenario(e.target.value)}
					aria-label="Scenario"
				/>
				<button
					type="button"
					className={styles.ghost}
					onClick={() => {
						try {
							workApi
								.simulate(id, JSON.parse(scenario), def)
								.then(setSim)
								.catch(setErr);
						} catch {
							setErr(new Error('The scenario is not valid JSON.'));
						}
					}}
				>
					Run the simulation
				</button>
				{sim && (
					<div className={styles.tableWrap}>
						{sim.errors && <ErrorBox error={new Error(sim.errors.join(' '))} />}
						<table className={styles.table}>
							<thead>
								<tr>
									<th>Step</th>
									<th>Who</th>
									<th>Outcome</th>
								</tr>
							</thead>
							<tbody>
								{sim.trace.map((s, i) => (
									<tr key={i}>
										<td>
											{String(s.title)}{' '}
											<span className={styles.small}>
												({String(s.type).toLowerCase().replace(/_/g, ' ')})
											</span>
										</td>
										<td className={styles.small}>
											{s.assigned_to
												? String(s.assigned_to)
												: (s.queue as string[] | undefined)?.length
													? `queue: ${(s.queue as string[]).join(', ')}`
													: s.role
														? String(s.role)
														: '—'}
										</td>
										<td className={s.blocked ? styles.blocked : styles.small}>
											{String(
												s.blocked ??
													s.outcome ??
													(s.route ? `route ${String(s.route)}` : 'done'),
											)}
										</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
				)}
			</section>
			<section className={styles.tile} aria-label="Versions">
				<h2 className={styles.h2}>Published versions</h2>
				{(t.versions as Record<string, unknown>[]).length ? (
					<ul className={styles.list}>
						{(t.versions as Record<string, unknown>[]).map((v) => (
							<li key={String(v.id)} className={styles.small}>
								v{String(v.version)} · {when(String(v.published_at))} · by{' '}
								{String(v.publisher_id)} · “{String(v.reason)}” · hash{' '}
								{String(v.hash).slice(0, 12)}
							</li>
						))}
					</ul>
				) : (
					<p className={styles.muted}>Not published yet.</p>
				)}
			</section>
			{publishing && (
				<ReasonDialog
					title="Publish a new version"
					label="Why this version"
					confirm="Publish"
					onCancel={() => setPublishing(false)}
					onConfirm={(r) => {
						setPublishing(false);
						workApi
							.publish(id, r, rev)
							.then(() => setN((x) => x + 1))
							.catch(setErr);
					}}
				/>
			)}
			{retiring && (
				<ReasonDialog
					title="Retire this template"
					label="Why (running processes carry on)"
					confirm="Retire"
					onCancel={() => setRetiring(false)}
					onConfirm={(r) => {
						setRetiring(false);
						workApi
							.retire(id, r)
							.then(() => setN((x) => x + 1))
							.catch(setErr);
					}}
				/>
			)}
		</div>
	);
}

function StepInspector({
	step,
	keys,
	ref_,
	onChange,
	onRemove,
}: {
	step: Step;
	keys: string[];
	ref_: Ref;
	onChange: (p: Record<string, unknown>) => void;
	onRemove: () => void;
}) {
	const t = step.type;
	const human = t.startsWith('HUMAN');
	const assignee = (step.assignee as { role?: string; exclude?: string[] } | undefined) ?? {};
	const routes =
		(step.routes as { key: string; title: string; next: string }[] | undefined) ?? [];
	const target = (field: string, label: string) => (
		<label className={styles.label}>
			{label}
			<select
				className={styles.select}
				value={String(step[field] ?? '')}
				onChange={(e) => onChange({ [field]: e.target.value || undefined })}
			>
				<option value="">—</option>
				{keys
					.filter((k) => k !== step.key)
					.map((k) => (
						<option key={k} value={k}>
							{k}
						</option>
					))}
			</select>
		</label>
	);
	const [checksJson, setChecksJson] = useState(
		JSON.stringify(step.checks ?? step.gates ?? [], null, 1),
	);
	const [formJson, setFormJson] = useState(step.form ? JSON.stringify(step.form, null, 1) : '');
	return (
		<div className={styles.stack}>
			<p className={styles.h2}>
				Step {step.key} · {t.replace(/_/g, ' ').toLowerCase()}
			</p>
			<label className={styles.label}>
				Title
				<input
					className={styles.input}
					value={String(step.title ?? '')}
					onChange={(e) => onChange({ title: e.target.value })}
				/>
			</label>
			{['START', 'HUMAN_FORM', 'HUMAN_REVIEW', 'AGENT_PREPARE', 'GATE'].includes(t) &&
				target('next', t === 'GATE' ? 'When it passes' : 'Next')}
			{t === 'SYSTEM_VALIDATE' && (
				<>
					{target('on_success', 'When it passes')}
					{target('on_failure', 'When it fails')}
				</>
			)}
			{t === 'GATE' && target('on_failure', 'When it fails')}
			{human && (
				<>
					<label className={styles.label}>
						Who does it (role)
						<select
							className={styles.select}
							value={assignee.role ?? ''}
							onChange={(e) =>
								onChange({ assignee: { ...assignee, role: e.target.value } })
							}
						>
							{ref_.roles.map((r) => (
								<option key={r.id} value={r.id}>
									{r.label}
								</option>
							))}
						</select>
					</label>
					<fieldset className={styles.row} style={{ border: 0, padding: 0 }}>
						<legend className={styles.small}>Segregation of duties: not for</legend>
						{ref_.excludes.map((x) => (
							<label key={x} className={styles.small}>
								<input
									type="checkbox"
									checked={(assignee.exclude ?? []).includes(x)}
									onChange={(e) =>
										onChange({
											assignee: {
												...assignee,
												exclude: e.target.checked
													? [...(assignee.exclude ?? []), x]
													: (assignee.exclude ?? []).filter(
															(y) => y !== x,
														),
											},
										})
									}
								/>{' '}
								{x.replace(/_/g, ' ')}
							</label>
						))}
					</fieldset>
					<label className={styles.label}>
						Due after (days)
						<input
							className={styles.input}
							type="number"
							min={0}
							value={Number(step.due_in_days ?? 0) || ''}
							onChange={(e) =>
								onChange({
									due_in_days: e.target.value
										? Number(e.target.value)
										: undefined,
								})
							}
						/>
					</label>
				</>
			)}
			{(t === 'HUMAN_DECISION' || t === 'HUMAN_APPROVAL') && (
				<>
					<label className={styles.small}>
						<input
							type="checkbox"
							checked={!!step.preparation}
							onChange={(e) =>
								onChange({
									preparation: e.target.checked
										? { agent: 'work_preparer', trigger: 'on_ready' }
										: undefined,
								})
							}
						/>{' '}
						The agent prepares this decision
					</label>
					<p className={styles.h2}>Routes</p>
					{routes.map((r, i) => (
						<div key={i} className={styles.row}>
							<input
								className={styles.input}
								style={{ width: 110 }}
								value={r.key}
								aria-label="Route key"
								onChange={(e) =>
									onChange({
										routes: routes.map((x, j) =>
											j === i ? { ...x, key: e.target.value } : x,
										),
									})
								}
							/>
							<input
								className={styles.input}
								style={{ flex: 1 }}
								value={r.title}
								aria-label="Route title"
								onChange={(e) =>
									onChange({
										routes: routes.map((x, j) =>
											j === i ? { ...x, title: e.target.value } : x,
										),
									})
								}
							/>
							<select
								className={styles.select}
								value={r.next}
								aria-label="Then"
								onChange={(e) =>
									onChange({
										routes: routes.map((x, j) =>
											j === i ? { ...x, next: e.target.value } : x,
										),
									})
								}
							>
								<option value="">then…</option>
								{keys.map((k) => (
									<option key={k} value={k}>
										{k}
									</option>
								))}
							</select>
							<button
								type="button"
								className={styles.link}
								onClick={() =>
									onChange({ routes: routes.filter((_x, j) => j !== i) })
								}
							>
								Remove
							</button>
						</div>
					))}
					<button
						type="button"
						className={styles.link}
						onClick={() =>
							onChange({
								routes: [
									...routes,
									{
										key: `route_${routes.length + 1}`,
										title: 'New route',
										next: '',
									},
								],
							})
						}
					>
						+ Add a route
					</button>
				</>
			)}
			{(t === 'SYSTEM_VALIDATE' ||
				t === 'GATE' ||
				t === 'HUMAN_DECISION' ||
				t === 'HUMAN_APPROVAL' ||
				t === 'HUMAN_FORM' ||
				t === 'HUMAN_REVIEW') && (
				<label className={styles.label}>
					{t === 'SYSTEM_VALIDATE' || t === 'GATE' ? 'Checks' : 'Gates'} (registered
					checks: {ref_.checks.map((c) => c.name).join(', ')})
					<textarea
						className={`${styles.textarea} ${styles.code}`}
						value={checksJson}
						onChange={(e) => setChecksJson(e.target.value)}
						onBlur={() => {
							try {
								onChange({
									[t === 'SYSTEM_VALIDATE' || t === 'GATE' ? 'checks' : 'gates']:
										JSON.parse(checksJson || '[]'),
								});
							} catch {
								/* kept as typed until it is valid JSON */
							}
						}}
					/>
				</label>
			)}
			{(t === 'HUMAN_FORM' || t === 'HUMAN_REVIEW') && (
				<label className={styles.label}>
					Form (JSON Schema; the server checks the supported keywords)
					<textarea
						className={`${styles.textarea} ${styles.code}`}
						value={formJson}
						onChange={(e) => setFormJson(e.target.value)}
						onBlur={() => {
							try {
								onChange({
									form: formJson.trim() ? JSON.parse(formJson) : undefined,
								});
							} catch {
								/* kept as typed until it is valid JSON */
							}
						}}
					/>
				</label>
			)}
			{t !== 'START' && (
				<button type="button" className={styles.danger} onClick={onRemove}>
					Remove this step
				</button>
			)}
		</div>
	);
}
