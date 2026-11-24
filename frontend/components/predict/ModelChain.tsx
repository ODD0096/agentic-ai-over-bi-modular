'use client';

/* The full lineage of one model version, source to screen (owner, 20 Nov 2026: "keep this in the model governance part
   of every model, with the exact values of the sources"). Each layer is read from its own record by the API
   (predict/chain.py): the inputs and their Terms, the frozen dataset month by month against the source table now, the
   experiment, every approval, the deployment, the official run and where it is read. A month whose source no longer
   holds the trained value is marked; nothing is filled in here. */

import { useEffect, useState } from 'react';
import { engineName as readableEngine } from '@/components/packs/charts';
import { api } from '@/lib/predict/api';
import { plainError } from '@/lib/failText';

type Value = {
	period: string;
	value: number | null;
	rows: number | null;
	imputed: boolean;
	source_now: number | null;
	matches: boolean | null;
};
type Dataset = {
	id: number;
	data_version: string;
	rows: number;
	first_period: string;
	last_period: string;
	quality_status: string;
	created_at: string;
};
type Chain = {
	people: Record<string, string>;
	prediction: string;
	model: {
		id: number;
		version_label: string;
		engine: string;
		status: string;
		accuracy: number | null;
		back_tests: number | null;
		mlflow_run_id?: string | null;
	};
	inputs: {
		role: string;
		label: string;
		database?: string;
		schema?: string;
		table?: string;
		column?: string | null;
		term: { name: string; certified: boolean } | null;
	}[];
	dataset: Dataset | null;
	values: Value[];
	run_dataset: Dataset | null;
	run_values: Value[];
	experiment: {
		id: number;
		status: string;
		started_by: string;
		started_at: string;
		finished_at: string | null;
		versions: number;
	} | null;
	approvals: { role: string; decision: string; reason: string; by_user: string; at: string }[];
	deployments: {
		id: number;
		environment: string;
		status: string;
		authorized_by: string;
		reason: string;
		at: string;
		ended_at: string | null;
	}[];
	official_run: {
		id: number;
		prediction_as_of: string;
		data_version: string;
		created_at: string;
		/** its publication to the organisation's warehouse (FF-PF-05): only a published run is read by dashboards */
		publication_status?: 'pending' | 'published' | 'failed' | null;
		publication_error?: string | null;
		publication_attempts?: number;
		published_at?: string | null;
	} | null;
	forecast: {
		target_date: string;
		predicted_value: number;
		lower_80: number | null;
		upper_80: number | null;
		unit: string;
	}[];
	use: { where: string; how: string }[];
	redacted: boolean;
};

const num = (v: number | null | undefined, d = 1) =>
	v === null || v === undefined
		? '—'
		: v.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
const day = (s?: string | null) =>
	s ? new Date(s).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' }) : '—';
const month = (s: string) =>
	new Date(`${s.slice(0, 10)}T00:00:00`).toLocaleDateString('en-GB', {
		month: 'short',
		year: 'numeric',
	});

/** One layer of the chain: a coloured marker (data, ontology, platform, a person's decision), a title and its rows. */
function Layer({
	tone,
	title,
	children,
}: {
	tone: 'data' | 'ontology' | 'platform' | 'person';
	title: string;
	children: React.ReactNode;
}) {
	const colour = {
		data: 'bg-[#1D9E75]',
		ontology: 'bg-[#7F77DD]',
		platform: 'bg-[#888780]',
		person: 'bg-[#EF9F27]',
	}[tone];
	return (
		<li className="relative flex gap-3 pb-4 last:pb-0">
			<span className="flex flex-col items-center" aria-hidden="true">
				<i className={`mt-1 h-3 w-3 shrink-0 rounded-full ${colour}`} />
				<i className="w-px flex-1 bg-[var(--ff-border-subtle)]" />
			</span>
			<div className="min-w-0 flex-1">
				<h4 className="text-[13px] font-semibold text-[var(--ff-title)]">{title}</h4>
				<div className="mt-1 text-[12.5px] leading-relaxed text-[var(--ff-fg-muted)]">
					{children}
				</div>
			</div>
		</li>
	);
}

/** A frozen dataset's exact values next to the source now; months the source no longer holds come first. */
function Values({ title, ds, values }: { title: string; ds: Dataset; values: Value[] }) {
	const [open, setOpen] = useState(false);
	const differ = values.filter((v) => v.matches === false);
	const rows = open ? [...differ, ...values.filter((v) => v.matches !== false)] : [];
	return (
		<div className="mt-1">
			<p>
				{title} {ds.id} · {ds.rows} months, {month(ds.first_period)} –{' '}
				{month(ds.last_period)} · quality {ds.quality_status} · data version{' '}
				<code>{ds.data_version}</code> · frozen {day(ds.created_at)}
			</p>
			<p className={differ.length ? 'text-[#b42318]' : 'text-[#157347]'}>
				{differ.length
					? `${differ.length} of ${values.length} months differ from the source now: the source changed after this dataset was frozen.`
					: `All ${values.length} months match the source now.`}{' '}
				<button
					type="button"
					onClick={() => setOpen((o) => !o)}
					className="underline"
					aria-expanded={open}
				>
					{open ? 'Hide the exact values' : 'Show the exact values'}
				</button>
			</p>
			{open && (
				<div className="mt-2 max-h-[260px] overflow-auto rounded-[10px] border border-[var(--ff-border-subtle)]">
					<table className="w-full text-[12px] tabular-nums">
						<thead className="sticky top-0 bg-[var(--ff-surface)]">
							<tr className="text-left text-[var(--ff-fg-muted)]">
								<th className="px-3 py-1.5 font-medium">Month</th>
								<th className="px-3 py-1.5 text-right font-medium">
									In the dataset
								</th>
								<th className="px-3 py-1.5 text-right font-medium">
									In the source now
								</th>
								<th className="px-3 py-1.5 text-right font-medium">Source rows</th>
								<th className="px-3 py-1.5 font-medium">Check</th>
							</tr>
						</thead>
						<tbody>
							{rows.map((v) => (
								<tr
									key={v.period}
									className={`border-t border-[var(--ff-border-subtle)] ${v.matches === false ? 'bg-[rgba(226,72,77,0.08)]' : ''}`}
								>
									<td className="px-3 py-1">{month(v.period)}</td>
									<td className="px-3 py-1 text-right">{num(v.value, 3)}</td>
									<td className="px-3 py-1 text-right">{num(v.source_now, 3)}</td>
									<td className="px-3 py-1 text-right">{v.rows ?? '—'}</td>
									<td className="px-3 py-1">
										{v.matches === null
											? 'not read'
											: v.matches
												? 'matches'
												: 'differs'}
										{v.imputed ? ' · filled in' : ''}
									</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
			)}
		</div>
	);
}

export function ModelChain({
	modelId,
	who: whoProp,
	engineName = readableEngine,
}: {
	modelId: number;
	/** names people by id; without it the names the API returns are used */
	who?: (id?: string) => string;
	engineName?: (e: string) => string;
}) {
	const [c, setC] = useState<Chain | null>(null);
	const [error, setError] = useState<string | null>(null);
	useEffect(() => {
		let live = true;
		api<Chain>(`/api/predict/models/${modelId}/chain`)
			.then((x) => live && setC(x))
			.catch((e: Error) => live && setError(plainError(e)));
		return () => {
			live = false;
		};
	}, [modelId]);
	if (error) return <p className="text-[12.5px] text-[#b42318]">{error}</p>;
	if (!c) return <p className="text-[12.5px] text-[var(--ff-fg-muted)]">Reading the lineage…</p>;
	const run = c.official_run;
	const who = (id?: string) => (id && c.people[id]) || whoProp?.(id) || 'a person';
	return (
		<ol className="mt-2" aria-label={`Lineage of ${c.prediction}`}>
			<Layer tone="data" title="Sources">
				{c.inputs.map((i) => (
					<p key={`${i.role}-${i.label}`}>
						{i.role === 'target' ? 'Target' : 'Driver'}{' '}
						<b className="text-[var(--ff-title)]">{i.label}</b>
						{c.redacted
							? ''
							: ` · ${i.database}.${i.schema}.${i.table}, column ${i.column ?? '—'}`}
					</p>
				))}
			</Layer>
			<Layer tone="ontology" title="Ontology">
				{c.inputs.map((i) => (
					<p key={`t-${i.label}`}>
						{i.label}:{' '}
						{i.term ? (
							<b className="text-[var(--ff-title)]">{i.term.name}</b>
						) : (
							'no Term'
						)}
						{i.term ? (i.term.certified ? ' · certified' : ' · not certified yet') : ''}
					</p>
				))}
			</Layer>
			<Layer tone="data" title="Training data">
				{c.dataset ? (
					<Values title="Dataset" ds={c.dataset} values={c.values} />
				) : (
					<p>No dataset recorded for this version.</p>
				)}
			</Layer>
			<Layer tone="platform" title="Model">
				<p>
					Version {c.model.version_label} · {engineName(c.model.engine)} ·{' '}
					{c.model.status}
					{c.model.accuracy !== null
						? ` · ${num(c.model.accuracy, 2)}% back-test accuracy over ${c.model.back_tests} points`
						: ''}
				</p>
				{c.experiment && (
					<p>
						Experiment {c.experiment.id}: {c.experiment.versions} versions, started by{' '}
						{who(c.experiment.started_by)} on {day(c.experiment.started_at)},{' '}
						{c.experiment.status} {day(c.experiment.finished_at)}
					</p>
				)}
			</Layer>
			<Layer tone="person" title="Approval">
				{c.approvals.length ? (
					c.approvals.map((a, k) => (
						<p key={k}>
							{a.decision === 'approve' ? 'Approved' : a.decision} as {a.role} by{' '}
							<b className="text-[var(--ff-title)]">{who(a.by_user)}</b>, {day(a.at)}:
							“{a.reason}”
						</p>
					))
				) : (
					<p>Not approved: awaiting a person in Admin → Predictive.</p>
				)}
			</Layer>
			<Layer tone="platform" title="Deployment">
				{c.deployments.length ? (
					c.deployments.map((d) => (
						<p key={d.id}>
							Deployment {d.id} · {d.environment} · {d.status}, authorised by{' '}
							{who(d.authorized_by)} on {day(d.at)}: “{d.reason}”
						</p>
					))
				) : (
					<p>Not deployed.</p>
				)}
			</Layer>
			<Layer tone="platform" title="Official forecast">
				{run ? (
					<>
						<p>
							Run {run.id} on data to {month(run.prediction_as_of)}, made{' '}
							{day(run.created_at)} · data version <code>{run.data_version}</code>
						</p>
						{run.publication_status === 'published' ? (
							<p>
								Published to the organisation&apos;s warehouse on{' '}
								{day(run.published_at ?? run.created_at)}.
							</p>
						) : (
							<p className="text-[#b42318]">
								Not published to the organisation&apos;s warehouse
								{run.publication_status === 'failed'
									? ` (attempt ${run.publication_attempts ?? 1}): ${run.publication_error ?? 'no reason recorded'}`
									: ': publication pending'}
								. Dashboards, AI insights and the Chief of Staff do not read this
								run until it is published.
							</p>
						)}
						{c.run_dataset && (
							<Values
								title="The run refitted on dataset"
								ds={c.run_dataset}
								values={c.run_values}
							/>
						)}
						<div className="mt-2 flex flex-wrap gap-1.5">
							{c.forecast.slice(0, 6).map((f) => (
								<span
									key={f.target_date}
									className="rounded-[8px] border border-[var(--ff-border-subtle)] px-2 py-1 tabular-nums"
									title={`80% band ${num(f.lower_80)} – ${num(f.upper_80)}`}
								>
									{month(f.target_date)}{' '}
									<b className="text-[var(--ff-title)]">
										{num(f.predicted_value)}
									</b>{' '}
									{f.unit}
								</span>
							))}
						</div>
					</>
				) : (
					<p>No official run yet: the dashboards do not show this version.</p>
				)}
			</Layer>
			<Layer tone="platform" title="Where it is used">
				{c.use.length ? (
					c.use.map((u) => (
						<p key={u.where}>
							<b className="text-[var(--ff-title)]">{u.where}</b>: {u.how}
						</p>
					))
				) : (
					<p>
						{run
							? 'Nowhere yet: the official run is not published to the warehouse.'
							: 'Nowhere yet: only an approved, officially run forecast is read.'}
					</p>
				)}
			</Layer>
		</ol>
	);
}
