'use client';

/* The Model Governance Center: discover, configure, experiment, govern and monitor predictions for the signed-in
   person's organisation. AI proposes candidates and prepares analyses; people decide. Which buttons work depends on the
   person's role, and the API enforces the same rules (separation of duties, approvals by tier, reasons). */

import { prettyName, prettySource, withoutCodes } from '@/lib/predict/format';
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { fmtDate, monthYear } from '@/components/packs/charts';
import shared from '@/components/packs/packs.module.css';
import { PageHeader } from '@/components/work/ui';
import { api } from '@/lib/predict/api';
import { AcceptanceList, acceptanceSummary, type Criterion } from './Acceptance';
import { CandidateGrid } from './CandidateCards';
import { ConfigureForm } from './ConfigureForm';
import { DriverImpact } from './DriverImpact';
import { StudioTestTabs } from './StudioTestTabs';
import { ProductionMonitor } from './ProductionMonitor';
import { ApprovalQueue } from './ApprovalQueue';
import { BusinessSetup } from './BusinessSetup';
import { DriverLineage } from './DriverLineage';
import { ModelChain } from './ModelChain';
import { ExternalDrivers } from './ExternalDrivers';
import { AutomlCard } from './AutomlCard';
import { QualityPolicyCard } from './QualityPolicy';
import { RiskChecks, reviewCount, type RiskCheck } from './RiskChecks';
import { useReasonDialog } from './ReasonDialog';
import {
	PredictionPicker,
	QuickHelp,
	STEP_HEAD,
	STUDIO_STEPS,
	LAB_STEPS,
	StudioRail,
	type StudioTab,
} from './Studio';
import { TestOverview } from './TestOverview';
import st from './studio.module.css';
import { RunsView } from './RunsView';
import { TrainingData } from './TrainingData';
import { WidgetStudio } from './WidgetStudio';
import styles from './predict.module.css';
import cand from './candidates.module.css';
import { RegistryView, useMlflow, type MlflowStatus } from './RegistryView';

type Person = { user_id: string; email: string; roles: string[] };
type Overview = {
	roles: string[];
	people: Person[];
	counts: Record<string, number>;
	engines: {
		id: string;
		name: string;
		family: string;
		baseline: boolean;
		available: boolean;
		note: string;
	}[];
	settings: Record<string, unknown> & { min_history_periods: number };
	tenant: { synthetic: boolean; display_name: string };
};
type Candidate = {
	id: number;
	kind: 'forecast' | 'classification';
	name: string;
	business_definition: string;
	target: Record<string, unknown> & { table: string };
	proposal: Record<string, unknown> & {
		business_value?: string;
		risk_class?: string;
		risks?: string;
		horizon_months?: number;
		use?: string;
		validation_method?: string;
		unit?: string;
	};
	feasibility: Record<string, unknown>;
	feasibility_status: string;
	status: string;
	discovered_at: string;
};
type Spec = {
	id: number;
	name: string;
	status: string;
	config: Record<string, unknown> & {
		horizon_months: number;
		approval_tier: number;
		purpose: string;
		business_owner?: { name: string };
	};
	created_at: string;
	experiments: number;
	deployed_version: number | null;
};
type Experiment = {
	id: number;
	spec_id: number;
	spec: string;
	status: string;
	steps: {
		step: string;
		status: string;
		detail: string;
		at: string;
		data?: { engines?: { id: string; available: boolean; note: string; chosen: boolean }[] };
	}[];
	started_at: string;
	finished_at: string | null;
	error: string | null;
	mlflow_experiment: string | null;
	dataset_id: number | null;
};
type Metrics = {
	rolling: Record<string, number | null>;
	holdout: Record<string, number | null>;
	stability_wape_sd?: number | null;
};
type ModelRow = {
	id: number;
	spec_id: number;
	spec?: string;
	version_label: string;
	engine: string;
	is_baseline?: boolean;
	status: string;
	metrics: Metrics;
	acceptance: { all_pass: boolean; criteria?: Criterion[] } | null;
	overrides?: { criterion: string; by: string; reason: string; at: string }[];
	created_by: string;
	risk?: RiskCheck[];
	risk_recorded?: boolean;
	history?: { months: number; first: string; last: string } | null;
};

/** The model's criteria with any administrator override folded in. */
const withOverrides = (m: ModelRow): Criterion[] =>
	(m.acceptance?.criteria ?? []).map((c) => {
		const o = m.overrides?.find((x) => x.criterion === c.criterion);
		return { ...c, overridden: o ? { by: o.by, reason: o.reason, at: o.at } : null };
	});
type Passport = {
	id: number;
	label: string;
	status: string;
	engine: string;
	sections: {
		business_purpose: Record<string, unknown> & { owner?: { user_id: string; name: string } };
		data: Record<string, unknown> & {
			checks?: { check: string; status: string; detail: string }[];
		};
		methodology: Record<string, unknown>;
		backtesting: {
			rolling: Record<string, number | null>;
			holdout: Record<string, number | null>;
			per_origin: { origin: string; wape: number }[];
			/** the backtest evidence behind each interval level (PF-P1-02) */
			interval_support?: Record<
				string,
				{
					status: 'supported' | 'thin' | 'unavailable';
					origins_per_month: number;
					points: number;
					min_origins: number;
					coverage: number | null;
				}
			>;
		};
		benchmarking: {
			models: {
				id: number;
				version: string;
				engine: string;
				baseline: boolean;
				wape: number;
				bias: number;
				coverage80: number | null;
				holdout_wape: number;
				status: string;
			}[];
			acceptance: {
				criteria: { criterion: string; observed: number | null; pass: boolean }[];
			};
		};
		explainability: {
			method: string;
			form: string;
			features: { feature: string; importance: number }[];
			note: string;
		};
		robustness: Record<string, number | null>;
		limitations: string[];
		monitoring: { checks: string[] };
		governance: {
			tier: number;
			acceptance?: Criterion[];
			approval?: {
				approved_at: string | null;
				expires_at: string | null;
				expired: boolean;
			} | null;
			mode?: 'admin' | 'separated';
			items: { item: string; ok: boolean; detail?: string }[];
			blocked_by: string[];
			validation: {
				validator: string;
				conclusion: string;
				reason: string;
				at: string;
			} | null;
			approvals: {
				role: string;
				decision: string;
				reason: string;
				by_user: string;
				at: string;
			}[];
		};
		lineage: Record<string, unknown>;
	};
};
type Check = {
	spec: string;
	spec_id: number;
	check_name: string;
	status: string;
	detail: string;
	at: string;
};
type Audit = {
	id: number;
	at: string;
	actor: string;
	action: string;
	object_type: string;
	object_id: string;
	detail: Record<string, unknown>;
};

const ENGINE: Record<string, string> = {
	gbm_drivers: 'Gradient boosting with drivers',
	autogluon: 'AutoGluon',
	gbm_lags: 'Lag-feature gradient boosting',
	auto_ets: 'AutoETS',
	auto_arima: 'AutoARIMA',
	auto_theta: 'AutoTheta',
	naive: 'Naive',
	seasonal_naive: 'Seasonal naive',
};
const pct = (v: unknown) => (typeof v === 'number' ? `${(v * 100).toFixed(1)}%` : '—');
const TABS = [
	['discover', 'Discover', 'build'],
	['configure', 'Configure', 'build'],
	['experiments', 'Experiments', 'build'],
	['approvals', 'Approvals', 'build'],
	['governance', 'Governance', 'govern'],
	['monitoring', 'Monitoring', 'govern'],
	['runs', 'Runs & registry', 'govern'],
	['widgets', 'Widgets', 'govern'],
	['people', 'People & audit', 'govern'],
] as const;
export type ModelsArea = 'build' | 'govern' | 'all' | 'studio';
/** On /models the nine work areas sit in three groups (audit T2); a group shows its own tabs. The admin pages
    (area build / govern) are already one group each. */
const GROUPS: [string, string, string[]][] = [
	['build', 'Build', ['discover', 'configure', 'experiments', 'approvals']],
	['govern', 'Govern', ['governance', 'monitoring']],
	['publish', 'Publish & audit', ['runs', 'widgets', 'people']],
];
const AREA_TITLE: Record<ModelsArea, [string, string]> = {
	build: [
		'New predictions',
		'Find, configure, test and approve new predictions. AI proposes targets and runs the experiments; people validate, approve and authorise.',
	],
	govern: [
		'Governance & Monitoring',
		'The models in production: their governance, health and runs, and the approved forecasts published to people.',
	],
	studio: [
		'Predictive Intelligence',
		'Discover, configure, test, approve and publish forecasts. AI discovers and tests; people decide what goes live.',
	],
	all: [
		'Models',
		'Discover, configure, test, govern and monitor predictions. AI proposes and prepares; people validate, approve and authorise.',
	],
};
const SECTIONS = [
	'Business purpose',
	'Data',
	'Methodology',
	'Backtesting',
	'Benchmarking',
	'Explainability',
	'Robustness',
	'Limitations',
	'Monitoring',
	'Governance',
];

/** "leena.haddad@demo.example" → "Leena Haddad". */
const nameOf = (email: string) =>
	email
		.split('@')[0]
		.split(/[._-]+/)
		.filter(Boolean)
		.map((w) => w.charAt(0).toUpperCase() + w.slice(1))
		.join(' ');

/** A check's name as words, in sentence case: "approval_expiry" → "Approval expiry". */
const sentence = (k: string) => {
	const w = k.replace(/_/g, ' ');
	return w.charAt(0).toUpperCase() + w.slice(1);
};

const Chip = ({ s, children }: { s: string; children?: ReactNode }) => (
	<span className={`${styles.chip} ${styles[`chip_${s}`] ?? styles.chip_neutral}`}>
		{children ?? s.replace(/_/g, ' ')}
	</span>
);

function Card({
	title,
	note,
	right,
	children,
	bare = false,
}: {
	title: string;
	note?: string;
	right?: ReactNode;
	children: ReactNode;
	/** no header of its own: the page header already names the screen (the studio) */
	bare?: boolean;
}) {
	if (bare)
		return (
			<section className={shared.card} aria-label={title}>
				<div className={shared.cardBody}>{children}</div>
			</section>
		);
	return (
		<section className={shared.card} aria-label={title}>
			<header className={shared.cardHead}>
				<div>
					<h2 className={shared.cardTitle}>{title}</h2>
					{note && <p className={shared.cardNote}>{note}</p>}
				</div>
				{right}
			</header>
			<div className={shared.cardBody}>{children}</div>
		</section>
	);
}

export function ModelsView({ area = 'all' }: { area?: ModelsArea }) {
	const router = useRouter();
	const pathname = usePathname();
	const params = useSearchParams();
	const allTabs = TABS.filter((t) => area === 'all' || area === 'studio' || t[2] === area);
	const asked = params.get('tab');
	// the V3 studio (Admin → New predictions) opens on its Overview and reaches every screen from its rail
	const studio = area === 'studio';
	const studioTabs = [...STUDIO_STEPS, ...LAB_STEPS].map((x) => x.tab as string);
	const tab =
		asked && (studio ? studioTabs : allTabs.map((t) => t[0] as string)).includes(asked)
			? asked
			: studio
				? 'overview'
				: allTabs[0][0];
	const group = GROUPS.find((g) => g[2].includes(tab)) ?? GROUPS[0];
	const tabs = area === 'all' ? allTabs.filter((t) => group[2].includes(t[0])) : allTabs;
	const { askReason, reasonDialog } = useReasonDialog();
	const [openData, setOpenData] = useState<number | null>(null);
	const [openLog, setOpenLog] = useState<number | null>(null);
	const [driverPick, setDriverPick] = useState<Record<number, number>>({});
	const [ov, setOv] = useState<Overview | null>(null);
	// the MLflow workspace is the model team's (the API answers 403 to anyone else): ask only for a seat in it, so a
	// CFO opening Models sees no failed request in the console (audit T2)
	const modelTeam = !!ov?.roles.some((r) =>
		['model_developer', 'validator', 'approver', 'admin'].includes(r),
	);
	const [mlflow, reloadMlflow] = useMlflow(area !== 'build' && modelTeam);
	const [cands, setCands] = useState<Candidate[]>([]);
	const [specs, setSpecs] = useState<Spec[]>([]);
	const [exps, setExps] = useState<Experiment[]>([]);
	const [models, setModels] = useState<ModelRow[]>([]);
	const [expModels, setExpModels] = useState<Record<number, ModelRow[]>>({});
	const [checks, setChecks] = useState<Check[]>([]);
	const [audit, setAudit] = useState<Audit[]>([]);
	const [busy, setBusy] = useState<string | null>(null);
	const [toast, setToast] = useState<{ text: string; bad?: boolean } | null>(null);
	// a scan result opens 02 Configure in the studio (?c=<candidate>), as in the reference: no wizard pop-up
	const configureCand = Number(params.get('c') ?? 0) || null;
	const openWizard = (id: number) => {
		const q = new URLSearchParams(params.toString());
		q.set('tab', 'configure');
		q.set('c', String(id));
		q.delete('wizard');
		router.replace(`${pathname}?${q}`, { scroll: false });
	};
	const afterConfigure = (tab: string, spec: number | null) => {
		const q = new URLSearchParams(params.toString());
		q.set('tab', tab);
		q.delete('c');
		if (spec) q.set('p', String(spec));
		router.replace(`${pathname}?${q}`, { scroll: false });
		reload();
	};
	const [wizards, setWizards] = useState<
		{
			candidate_id: number;
			step: number;
			name: string;
			updated_at: string;
			spec_status: string | null;
		}[]
	>([]);

	const [passport, setPassport] = useState<Passport | null>(null);
	const [version, setVersion] = useState(0);
	useEffect(() => {
		api<typeof wizards>('/api/predict/insights/wizards')
			.then(setWizards)
			.catch(() => setWizards([]));
	}, [version]);

	const roles = useMemo(() => new Set(ov?.roles ?? []), [ov]);
	const can = (...r: string[]) => r.some((x) => roles.has(x));
	// a person by name, never by e-mail (as tenancy.display_name: the e-mail's local part as words)
	const who = useCallback(
		(id?: string) => {
			const email = ov?.people.find((p) => p.user_id === id)?.email;
			return email ? nameOf(email) : (id ?? '—');
		},
		[ov],
	);
	const reload = () => setVersion((v) => v + 1);
	const say = (text: string, bad = false) => {
		setToast({ text, bad });
		setTimeout(() => setToast(null), 5000);
	};
	const act = async (label: string, fn: () => Promise<unknown>, ok?: string) => {
		setBusy(label);
		try {
			await fn();
			if (ok) say(ok);
			reload();
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') say((e as Error).message, true);
		} finally {
			setBusy(null);
		}
	};

	useEffect(() => {
		let live = true;
		Promise.all([
			api<Overview>('/api/predict/overview'),
			api<Candidate[]>('/api/predict/candidates'),
			api<Spec[]>('/api/predict/specs'),
			api<Experiment[]>('/api/predict/experiments'),
			api<ModelRow[]>('/api/predict/models'),
			api<Check[]>('/api/predict/monitoring'),
			api<Audit[]>('/api/predict/audit'),
		])
			.then(([o, c, s, e, m, ch, a]) => {
				if (!live) return;
				setOv(o);
				setCands(c);
				setSpecs(s);
				setExps(e);
				setModels(m);
				setChecks(ch);
				setAudit(a);
			})
			.catch((e: Error) => live && say(e.message, true));
		return () => {
			live = false;
		};
	}, [version]);

	// the newest experiment per specification, with its models
	const latestExp = useMemo(() => {
		const out: Record<number, Experiment> = {};
		for (const e of exps) if (!out[e.spec_id] || e.id > out[e.spec_id].id) out[e.spec_id] = e;
		return out;
	}, [exps]);
	// each experiment's models are asked for once: re-running this effect while a request is still out used to send it
	// again on every state change (hundreds of requests on a page with ten experiments)
	const modelsAsked = useRef(new Set<number>());
	useEffect(() => {
		for (const e of Object.values(latestExp))
			if (e.status === 'done' && !expModels[e.id] && !modelsAsked.current.has(e.id)) {
				modelsAsked.current.add(e.id);
				api<ModelRow[]>(`/api/predict/experiments/${e.id}/models`)
					.then((m) => setExpModels((x) => ({ ...x, [e.id]: m })))
					.catch(() => modelsAsked.current.delete(e.id));
			}
	}, [latestExp, expModels]);
	// a running experiment refreshes itself
	useEffect(() => {
		if (!exps.some((e) => e.status === 'running' || e.status === 'queued')) return;
		const t = setTimeout(reload, 3000);
		return () => clearTimeout(t);
	}, [exps]);

	const openPassport = async (id: number) => {
		try {
			setPassport(await api<Passport>(`/api/predict/models/${id}`));
		} catch (e) {
			say((e as Error).message, true);
		}
	};
	useEffect(() => {
		const sp = Number(params.get('spec') ?? 0);
		if (!sp || !models.length || passport) return;
		const m =
			[...models].reverse().find((x) => x.spec_id === sp && x.status !== 'candidate') ??
			models.find((x) => x.spec_id === sp);
		if (m) void openPassport(m.id);
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [models]);

	const bu = params.get('bu') ?? '';
	const pv = params.get('var') ?? '';
	const setFilter = (k: 'bu' | 'var', v: string) => {
		const q = new URLSearchParams(params.toString());
		if (v) q.set(k, v);
		else q.delete(k);
		if (k === 'bu') q.delete('var');
		router.replace(`${pathname}?${q}`, { scroll: false });
	};
	const specMeta = useMemo(() => {
		const out: Record<number, { unit: string; variable: string; label: string }> = {};
		for (const s of specs) {
			const t = (s.config.target ?? {}) as Record<string, unknown>;
			const variable = String(t.measure_column ?? t.state_column ?? s.name);
			out[s.id] = {
				unit: String(s.config.business_unit ?? 'Company-wide'),
				variable,
				label: `${variable}${t.unit ? ` (${String(t.unit)})` : ''} · ${String(t.table ?? '')}`,
			};
		}
		return out;
	}, [specs]);
	const unitOptions = [...new Set(Object.values(specMeta).map((m) => m.unit))].sort();
	const varOptions = [
		...new Map(
			Object.values(specMeta)
				.filter((m) => !bu || m.unit === bu)
				.map((m) => [m.variable, m.label]),
		).entries(),
	].sort((a, b) => a[1].localeCompare(b[1]));
	const visibleSpec = (id: number) => {
		const m = specMeta[id];
		return !m || ((!bu || m.unit === bu) && (!pv || m.variable === pv));
	};
	const go = (t: string) => {
		const q = new URLSearchParams(params.toString());
		q.set('tab', t);
		q.delete('spec');
		router.replace(`${pathname}?${q}`, { scroll: false });
	};
	// the studio's steps follow ONE prediction (owner, 19 Nov 2026): ?p=<spec id>, the most recent one by default
	const selected = studio ? Number(params.get('p')) || specs[0]?.id || null : null;
	const pickPrediction = (id: number) => {
		const q = new URLSearchParams(params.toString());
		q.set('p', String(id));
		q.delete('c');
		router.replace(`${pathname}?${q}`, { scroll: false });
	};
	const forSelected = (specId: number) => !selected || specId === selected;
	// the picker from Configure on: on the scan nothing is chosen yet
	const onStep = STUDIO_STEPS.some((x) => x.n && x.tab === tab && x.tab !== 'discover');
	const openCands = cands.filter((c) => c.status === 'candidate');
	const scan = () =>
		act(
			'discover',
			() => api('/api/predict/discover', { method: 'POST' }),
			'Scan finished: new candidates below.',
		);
	const selSpec = specs.find((x) => x.id === selected);
	const selExp = selected ? latestExp[selected] : undefined;
	const selModels = selExp ? (expModels[selExp.id] ?? []) : [];
	// the version that meets every criterion and is not yet submitted: what "Submit for approval" sends
	const recommended = selModels.find(
		(m) => !m.is_baseline && m.acceptance?.all_pass && m.status === 'candidate',
	);
	const inFlow = selModels.some(
		(m) =>
			!m.is_baseline && ['submitted', 'validated', 'approved', 'deployed'].includes(m.status),
	);
	const runChecksBtn = (
		<button
			type="button"
			className={styles.btnPrimary}
			disabled={!can('model_developer', 'validator', 'approver', 'admin') || !!busy}
			onClick={() =>
				act(
					'mon',
					() => api('/api/predict/monitoring/run', { method: 'POST' }),
					'Checks run.',
				)
			}
		>
			Run checks
		</button>
	);
	const studioActions = (
		<div className={st.headActions}>
			{onStep && !configureCand && (
				<PredictionPicker
					predictions={specs.map((x) => ({
						id: x.id,
						// several predictions can share a name (one per configuration): the date and number tell them apart
						name: `${x.name} · ${fmtDate(x.created_at)} · #${x.id}`,
					}))}
					selected={selected}
					onSelect={pickPrediction}
				/>
			)}
			{tab === 'overview' && (
				<button type="button" className={styles.btnPrimary} onClick={() => go('discover')}>
					Scan the ontology →
				</button>
			)}
			{tab === 'discover' && (
				<button
					type="button"
					className={styles.btnPrimary}
					disabled={!can('model_developer', 'admin') || !!busy}
					title={`The model proposes; feasibility is measured on your data against the screening rule of ${ov?.settings.min_history_periods ?? '—'} months.`}
					onClick={scan}
				>
					{busy === 'discover' ? 'Scanning the ontology…' : 'Scan ontology ↻'}
				</button>
			)}
			{tab === 'configure' && !configureCand && selSpec && selSpec.status !== 'approved' && (
				<button
					type="button"
					className={styles.btnPrimary}
					disabled={!can('admin') || !!busy}
					title={can('admin') ? undefined : 'An administrator approves the specification'}
					onClick={() =>
						act(
							'spec',
							async () =>
								api(`/api/predict/specs/${selSpec.id}/approve`, {
									method: 'POST',
									body: {
										reason: await askReason(
											`Approve the specification “${selSpec.name}”`,
											{
												hint: 'You confirm the target, horizon, owner, tier and acceptance criteria. The reason is stored in the audit trail.',
												confirm: 'Approve specification',
											},
										),
									},
								}),
							'Specification approved.',
						)
					}
				>
					Approve specification →
				</button>
			)}
			{tab === 'configure' && configureCand && (
				// submits the Configure form (ConfigureForm, form id "configure-form"): the reference's one header action
				<button
					type="submit"
					form="configure-form"
					className={styles.btnPrimary}
					disabled={!can('model_developer', 'admin') || !!busy}
				>
					{can('admin') ? 'Save & test model →' : 'Save for approval →'}
				</button>
			)}
			{tab === 'configure' && !configureCand && selSpec?.status === 'approved' && (
				<button
					type="button"
					className={styles.btnPrimary}
					disabled={!can('model_developer', 'admin') || !!busy}
					onClick={async () => {
						await act(
							`exp${selSpec.id}`,
							() =>
								api(`/api/predict/specs/${selSpec.id}/experiments`, {
									method: 'POST',
								}),
							'Experiment started: follow it under Test & drivers.',
						);
						go('experiments');
					}}
				>
					Run experiment →
				</button>
			)}
			{tab === 'experiments' && (
				<button
					type="button"
					className={styles.btnPrimary}
					disabled={!recommended || !can('model_developer', 'admin') || !!busy}
					title={
						recommended
							? `Submit ${ENGINE[recommended.engine] ?? recommended.engine} ${recommended.version_label} for validation and approval`
							: inFlow
								? 'A version of this prediction is already in the approval flow'
								: 'No version meets every criterion yet'
					}
					onClick={() =>
						recommended &&
						act(
							'submit',
							() =>
								api(`/api/predict/models/${recommended.id}/submit`, {
									method: 'POST',
								}),
							`${ENGINE[recommended.engine] ?? recommended.engine} ${recommended.version_label} submitted for approval.`,
						)
					}
				>
					Submit for approval →
				</button>
			)}
		</div>
	);

	return (
		<div className={shared.page}>
			<div className={shared.inner}>
				{studio && <p className={st.pageEyebrow}>Predictive intelligence / Admin</p>}
				<PageHeader
					title={studio ? STEP_HEAD[tab as StudioTab][0] : AREA_TITLE[area][0]}
					sub={studio ? STEP_HEAD[tab as StudioTab][1] : AREA_TITLE[area][1]}
					actions={
						studio ? (
							studioActions
						) : (
							<div className={styles.actions}>
								{[...roles]
									.filter((r) => r !== 'admin')
									.map((r) => (
										<Chip key={r} s="neutral">
											{r.replace(/_/g, ' ')}
										</Chip>
									))}
								{roles.has('admin') && <Chip s="approved">admin</Chip>}
							</div>
						)
					}
				/>
				<div className={studio ? st.frame : st.flat}>
					{studio && (
						<StudioRail
							tab={tab}
							go={go}
							roles={[...roles]}
							selected={tab === 'discover' || configureCand ? null : selected}
							refresh={version}
						/>
					)}
					<div className={studio ? st.main : st.flat}>
						{(studio ? tab === 'overview' : area !== 'govern') && (
							<QualityPolicyCard
								askReason={askReason}
								onSaved={(t) => (say(t), reload())}
							/>
						)}
						{ov && (!studio || tab === 'overview') && (
							<section className={shared.kpis} aria-label="Model work">
								{(
									[
										['Open candidates', ov.counts.candidates, 'build'],
										['Predictions configured', ov.counts.specs, 'build'],
										['Experiments', ov.counts.experiments, 'build'],
										[
											'Awaiting validation',
											ov.counts.awaiting_validation,
											'build',
										],
										['In production', ov.counts.in_production, 'govern'],
									] as const
								)
									.filter((k) => area === 'all' || studio || k[2] === area)
									.map(([l, v]) => (
										<div key={String(l)} className={shared.kpi}>
											<span className={shared.kpiLabel}>{l}</span>
											<span className={shared.kpiVal}>{v}</span>
										</div>
									))}
							</section>
						)}
						{area === 'all' && (
							<div
								className={shared.pills}
								role="radiogroup"
								aria-label="Model work groups"
							>
								{GROUPS.map(([id, label, ids]) => (
									<button
										key={id}
										type="button"
										role="radio"
										aria-checked={group[0] === id}
										className={group[0] === id ? shared.pillOn : shared.pill}
										onClick={() => group[0] !== id && go(ids[0])}
									>
										{label}
									</button>
								))}
							</div>
						)}
						{!studio && (
							<nav className={shared.tabs} aria-label="Model work areas">
								{tabs.map(([k, l]) => (
									<button
										key={k}
										type="button"
										className={tab === k ? shared.tabOn : shared.tab}
										onClick={() => go(k)}
										aria-current={tab === k ? 'page' : undefined}
									>
										{l}
									</button>
								))}
							</nav>
						)}
						{/* in the studio Approvals follows the selected prediction, so its filters are not needed */}
						{(tab === 'governance' ||
							tab === 'monitoring' ||
							(tab === 'approvals' && !studio)) && (
							<div className={styles.actions} role="group" aria-label="Filters">
								<label
									className={styles.small}
									style={{ display: 'flex', gap: 6, alignItems: 'center' }}
								>
									Business unit
									<select
										className={styles.input}
										value={bu}
										onChange={(e) => setFilter('bu', e.target.value)}
										aria-label="Business unit"
									>
										<option value="">All business units</option>
										{unitOptions.map((u) => (
											<option key={u} value={u}>
												{u}
											</option>
										))}
									</select>
								</label>
								<label
									className={styles.small}
									style={{ display: 'flex', gap: 6, alignItems: 'center' }}
								>
									Prediction variable
									<select
										className={styles.input}
										value={pv}
										onChange={(e) => setFilter('var', e.target.value)}
										aria-label="Prediction variable"
										style={{ maxWidth: 360 }}
									>
										<option value="">All variables</option>
										{varOptions.map(([v, l]) => (
											<option key={v} value={v}>
												{l}
											</option>
										))}
									</select>
								</label>
								{(bu || pv) && (
									<button
										type="button"
										className={styles.btn}
										onClick={() => setFilter('bu', '')}
									>
										Clear filters
									</button>
								)}
							</div>
						)}

						{(studio ? tab === 'overview' : area !== 'govern') &&
							wizards.length > 0 && (
								<section
									className={styles.warnBox}
									aria-label="Wizards in progress"
									style={{ display: 'flex', flexDirection: 'column', gap: 6 }}
								>
									<b>Continue where you stopped</b>
									<div className={styles.actions}>
										{/* newest first, dated, one per prediction name */}
										{[...wizards]
											.sort((a, b) =>
												b.updated_at.localeCompare(a.updated_at),
											)
											// one per prediction name: the most recent (others are earlier tries of the same)
											.filter(
												(x, i, all) =>
													all.findIndex((y) => y.name === x.name) === i,
											)
											.slice(0, 6)
											.map((x) => (
												<button
													key={x.candidate_id}
													type="button"
													className={styles.btn}
													onClick={() => openWizard(x.candidate_id)}
												>
													{x.name} · {fmtDate(x.updated_at)}
												</button>
											))}
									</div>
								</section>
							)}

						{tab === 'discover' && (
							<>
								{studio && (
									<section
										className={st.countTiles}
										aria-label="Opportunities by readiness"
									>
										{(
											[
												[
													'Open opportunities',
													openCands.length,
													'from your catalog, pre-tested on your data',
												],
												[
													'Ready to configure',
													openCands.filter(
														(c) => c.feasibility_status === 'feasible',
													).length,
													'meets the screening',
												],
												[
													'Review recommended',
													openCands.filter((c) =>
														[
															'below_criteria',
															'below_screening_rule',
														].includes(c.feasibility_status),
													).length,
													'below the criteria or the screening rule',
												],
												[
													'Insufficient data',
													openCands.filter(
														(c) =>
															c.feasibility_status === 'insufficient',
													).length,
													'below the hard minimum',
												],
											] as const
										).map(([l, n, sub], i) => (
											<div
												key={l}
												className={i === 0 ? st.countLead : st.count}
											>
												<span className={st.countLabel}>{l}</span>
												<strong className={st.countValue}>
													{String(n).padStart(2, '0')}
												</strong>
												<span className={st.countSub}>{sub}</span>
											</div>
										))}
									</section>
								)}
								{studio && (
									<header className={st.sectionHead}>
										<p className={st.pageEyebrow}>Scan results</p>
										<h2 className={st.sectionTitle}>Choose what to predict.</h2>
									</header>
								)}
								{!studio && (
									<div className={styles.actions}>
										<button
											type="button"
											className={styles.btnPrimary}
											disabled={!can('model_developer', 'admin') || !!busy}
											onClick={() =>
												act(
													'discover',
													() =>
														api('/api/predict/discover', {
															method: 'POST',
														}),
													'Scan finished: new candidates below.',
												)
											}
										>
											{busy === 'discover'
												? 'Scanning the ontology…'
												: 'Scan the ontology for opportunities'}
										</button>
										<span className={styles.small}>
											The model proposes; feasibility is measured on your data
											against the screening rule of{' '}
											{ov?.settings.min_history_periods} months
											(configurable).
										</span>
									</div>
								)}
								<CandidateGrid
									cands={cands.filter((c) => c.status === 'candidate')}
									canAct={can('model_developer', 'admin')}
									onConfigure={(c) => openWizard(c.id)}
									onDismiss={(c) =>
										act(
											'dismiss',
											async () =>
												api(`/api/predict/candidates/${c.id}/dismiss`, {
													method: 'POST',
													body: {
														reason: await askReason(
															`Dismiss “${c.name}”`,
															{
																confirm: 'Dismiss',
															},
														),
													},
												}),
											'Dismissed.',
										)
									}
								/>
								{!cands.some((c) => c.status === 'candidate') && (
									<p className={shared.empty}>
										No open candidates. Scan the ontology to find opportunities.
									</p>
								)}
								{studio && (
									<AutomlCard
										isAdmin={can('admin')}
										askReason={askReason}
										say={say}
									/>
								)}
							</>
						)}

						{studio && tab === 'configure' && configureCand && ov && (
							<ConfigureForm
								key={configureCand}
								candidateId={configureCand}
								people={ov.people}
								engines={ov.engines}
								units={unitOptions}
								canApprove={can('admin')}
								askReason={askReason}
								say={say}
								onSaved={(id, tested) =>
									afterConfigure(tested ? 'experiments' : 'configure', id)
								}
								onDismissed={() => afterConfigure('discover', null)}
							/>
						)}
						{studio && tab === 'configure' && !configureCand && selSpec && (
							<BusinessSetup
								spec={selSpec}
								ownerName={
									selSpec.config.business_owner?.name
										? nameOf(String(selSpec.config.business_owner.name))
										: null
								}
								historyMonths={
									selModels.find((m) => m.history)?.history?.months ?? null
								}
							/>
						)}
						{!studio && tab === 'configure' && (
							<div className={styles.oppGrid}>
								{specs
									.filter((s) => forSelected(s.id))
									.map((s) => (
										<Card
											key={s.id}
											title={s.name}
											note={`${String(s.config.business_unit ?? 'Company-wide')} · Tier ${s.config.approval_tier} · ${s.config.horizon_months} months ahead · owner ${s.config.business_owner?.name ?? '—'}`}
											right={<Chip s={s.status} />}
										>
											<p
												className={styles.small}
												style={{ color: 'var(--ff-fg)', marginTop: 0 }}
											>
												{s.config.purpose}
											</p>
											<dl className={styles.kv}>
												<dt>Target</dt>
												<dd>
													<span
														title={`${String((s.config.target as Record<string, unknown>)?.table)}.${String((s.config.target as Record<string, unknown>)?.measure_column)}`}
													>
														{prettySource(
															(
																s.config.target as Record<
																	string,
																	unknown
																>
															)?.table,
															(
																s.config.target as Record<
																	string,
																	unknown
																>
															)?.measure_column,
														)}
													</span>
												</dd>
												<dt>Acceptance</dt>
												<dd>
													{(() => {
														const a = s.config.acceptance as Record<
															string,
															number
														>;
														return `beat best baseline by ${pct(a?.min_improvement_vs_baseline)}${typeof a?.holdout_tolerance === 'number' ? `, holdout within +${pct(a.holdout_tolerance)} of it` : ''}, 80% coverage within ±${pct(Math.min(a?.max_coverage_gap ?? 0.1, 0.1))}, |bias| ≤ ${pct(a?.max_abs_bias)}`;
													})()}
												</dd>
												<dt>Retraining</dt>
												<dd>
													{String(s.config.retraining).replace(/_/g, ' ')}{' '}
													(never promoted automatically)
												</dd>
												<dt>Residency</dt>
												<dd>{String(s.config.data_residency)}</dd>
												{typeof s.config.override_reason === 'string' && (
													<>
														<dt>Override</dt>
														<dd>{s.config.override_reason}</dd>
													</>
												)}
											</dl>
											{s.status === 'draft' && (
												<div
													className={styles.actions}
													style={{ marginTop: 10 }}
												>
													<button
														type="button"
														className={styles.btnPrimary}
														disabled={!can('admin')}
														onClick={() =>
															act(
																'spec',
																async () =>
																	api(
																		`/api/predict/specs/${s.id}/approve`,
																		{
																			method: 'POST',
																			body: {
																				reason: await askReason(
																					`Approve the specification “${s.name}”`,
																					{
																						hint: 'You confirm the target, horizon, owner, tier and acceptance criteria. The reason is stored in the audit trail.',
																						confirm:
																							'Approve specification',
																					},
																				),
																			},
																		},
																	),
																'Specification approved.',
															)
														}
													>
														Approve specification
													</button>
												</div>
											)}
										</Card>
									))}
								{!specs.length && (
									<p className={shared.empty}>
										Nothing configured yet: pick a candidate under Discover.
									</p>
								)}
							</div>
						)}

						{tab === 'experiments' && (
							<div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
								{specs
									.filter((s) => forSelected(s.id))
									.map((s) => {
										const e = latestExp[s.id];
										const ms = e ? (expModels[e.id] ?? []) : [];
										const runBtn = (
											<button
												type="button"
												className={studio ? styles.btn : styles.btnPrimary}
												disabled={
													!can('model_developer', 'admin') ||
													s.status !== 'approved' ||
													!!busy
												}
												title={
													s.status !== 'approved'
														? 'Approve the specification first'
														: undefined
												}
												onClick={() =>
													act(
														`exp${s.id}`,
														() =>
															api(
																`/api/predict/specs/${s.id}/experiments`,
																{
																	method: 'POST',
																},
															),
														'Experiment started.',
													)
												}
											>
												Run experiment
											</button>
										);

										// the driver analysis: candidates, the picked model and one picker for every driver view

										const cands = ms.filter((m) => !m.is_baseline);

										const best = [...cands].sort(
											(a, b) =>
												(a.metrics.rolling.wape ?? 9) -
												(b.metrics.rolling.wape ?? 9),
										)[0];
										// open on the model with business drivers when the experiment has one
										const withDrivers = cands.find(
											(m) => m.engine === 'gbm_drivers',
										);
										const pick =
											driverPick[s.id] ?? withDrivers?.id ?? best?.id;

										const driverPicker = cands.length ? (
											<select
												className={styles.input}
												style={{ maxWidth: 300 }}
												aria-label="Model for the driver analysis"
												value={pick}
												onChange={(x) =>
													setDriverPick((d) => ({
														...d,
														[s.id]: Number(x.target.value),
													}))
												}
											>
												{cands.map((m) => (
													<option key={m.id} value={m.id}>
														{ENGINE[m.engine] ?? m.engine}{' '}
														{m.version_label}
														{m.id === best.id ? ' (lowest error)' : ''}
														{m.engine === 'gbm_drivers'
															? ' (business drivers)'
															: ''}
													</option>
												))}
											</select>
										) : null;
										const versionTable = ms.length > 0 && (
											<div
												className={shared.tableWrap}
												style={{ marginTop: 12 }}
											>
												<table className={shared.table}>
													<thead>
														<tr>
															<th>Model</th>
															<th className={shared.num}>WAPE</th>
															{/* in the studio bias and coverage are in the summary and the risk cards: the table stays in view */}
															{!studio && (
																<>
																	<th className={shared.num}>
																		Bias
																	</th>
																	<th className={shared.num}>
																		80% coverage
																	</th>
																</>
															)}
															<th className={shared.num}>
																{studio
																	? 'Holdout'
																	: 'Holdout WAPE'}
															</th>
															<th>Acceptance</th>
															<th>Risk</th>
															<th>Status</th>
															<th />
														</tr>
													</thead>
													<tbody>
														{ms.map((m) => (
															<tr key={m.id}>
																<td>
																	{ENGINE[m.engine] ?? m.engine}{' '}
																	<span className={styles.small}>
																		{m.version_label}
																	</span>
																</td>
																<td className={shared.num}>
																	{pct(m.metrics.rolling.wape)}
																</td>
																{!studio && (
																	<>
																		<td className={shared.num}>
																			{pct(
																				m.metrics.rolling
																					.bias,
																			)}
																		</td>
																		<td className={shared.num}>
																			{pct(
																				m.metrics.rolling
																					.coverage80,
																			)}
																		</td>
																	</>
																)}
																<td className={shared.num}>
																	{pct(m.metrics.holdout.wape)}
																</td>
																<td>
																	{m.is_baseline ? (
																		<Chip s="neutral">
																			baseline
																		</Chip>
																	) : (
																		<Chip
																			s={
																				m.acceptance
																					?.all_pass
																					? 'pass'
																					: 'fail'
																			}
																		>
																			{m.acceptance?.all_pass
																				? 'met'
																				: 'not met'}
																		</Chip>
																	)}
																</td>
																<td>
																	{m.is_baseline ||
																	!m.risk?.length ? (
																		<span
																			className={styles.small}
																		>
																			—
																		</span>
																	) : reviewCount(m) > 0 ? (
																		<Chip s="fail">
																			{reviewCount(m)} to
																			review
																		</Chip>
																	) : (
																		<Chip s="pass">clear</Chip>
																	)}
																</td>
																<td>
																	<Chip s={m.status} />
																</td>
																<td>
																	<button
																		type="button"
																		className={styles.btn}
																		aria-label={`Passport of ${ENGINE[m.engine] ?? m.engine} ${m.version_label}`}
																		onClick={() =>
																			openPassport(m.id)
																		}
																	>
																		{studio ? '→' : 'Passport'}
																	</button>
																</td>
															</tr>
														))}
													</tbody>
												</table>
												<p className={shared.check}>
													A lower error alone is not enough: compare
													interval coverage, the holdout, stability and
													robustness in the passport before submitting.
												</p>
											</div>
										);
										return (
											<Card
												key={s.id}
												title={`${s.name}: AutoML experiment`}
												note={
													e
														? `Run on ${fmtDate(e.started_at)} · every model is in Run tracking`
														: 'No experiment yet'
												}
												right={runBtn}
												bare={studio}
											>
												{studio && ms.length > 0 && (
													<TestOverview
														models={ms}
														engineName={(en) => ENGINE[en] ?? en}
													/>
												)}
												<div className={studio ? st.runLine : undefined}>
													{e && (
														<ol className={styles.steps}>
															{(openLog === e.id ||
															e.status === 'running' ||
															e.status === 'queued'
																? e.steps
																: e.steps.slice(-1)
															).map((st, i) => (
																<li key={i}>
																	<Chip s={st.status}>
																		{st.status === 'pass'
																			? '✓ done'
																			: undefined}
																	</Chip>
																	<span>
																		{withoutCodes(st.detail)}
																	</span>
																</li>
															))}
															{(e.status === 'running' ||
																e.status === 'queued') && (
																<li>
																	<Chip s="running" />
																	<span>Working…</span>
																</li>
															)}
														</ol>
													)}
													{e &&
														e.steps.length > 1 &&
														e.status !== 'running' &&
														e.status !== 'queued' && (
															<button
																type="button"
																className={styles.btn}
																style={{
																	alignSelf: 'flex-start',
																	marginTop: 8,
																}}
																aria-expanded={openLog === e.id}
																onClick={() =>
																	setOpenLog(
																		openLog === e.id
																			? null
																			: e.id,
																	)
																}
															>
																{openLog === e.id
																	? 'Hide the run log'
																	: `Show the run log (${e.steps.length} steps)`}
															</button>
														)}
													{studio && runBtn}
												</div>
												{studio &&
													e &&
													e.status === 'done' &&
													(() => {
														// whether AutoGluon ran in this experiment, and if not, why (the router step)
														const ag = e.steps
															.find((st) => st.step === 'router')
															?.data?.engines?.find(
																(x) => x.id === 'autogluon',
															);
														const ran = ms.some(
															(m) => m.engine === 'autogluon',
														);
														const bt = e.steps.find(
															(st) =>
																st.step === 'backtest:autogluon',
														);
														const text = ran
															? 'AutoGluon ran in this experiment: its version is in the table, with the same backtests and checks.'
															: ag?.chosen
																? `AutoGluon was tried but gave no version: ${bt ? withoutCodes(bt.detail) : 'no backtest result.'}`
																: `AutoGluon did not run: ${ag?.note || 'not chosen for this experiment.'}`;
														return (
															<p
																className={styles.small}
																style={{ margin: '8px 0 0' }}
																role="note"
																aria-label="AutoML in this experiment"
															>
																{text}
															</p>
														);
													})()}
												{!studio && versionTable}
												{ms.length > 0 && (
													<RiskChecks
														models={ms}
														engineName={(en) => ENGINE[en] ?? en}
														after={
															studio
																? undefined
																: (m) => (
																		<DriverLineage
																			modelId={m.id}
																		/>
																	)
														}
													/>
												)}
												{!studio && (
													<>
														{e?.dataset_id ? (
															<div
																className={styles.actions}
																style={{ marginTop: 10 }}
															>
																<button
																	type="button"
																	className={styles.btn}
																	aria-expanded={
																		openData === e.dataset_id
																	}
																	onClick={() =>
																		setOpenData(
																			openData ===
																				e.dataset_id
																				? null
																				: e.dataset_id,
																		)
																	}
																>
																	{openData === e.dataset_id
																		? 'Hide training data'
																		: 'Training data'}
																</button>
															</div>
														) : null}
														{e?.dataset_id &&
														openData === e.dataset_id ? (
															<div style={{ marginTop: 10 }}>
																<TrainingData
																	datasetId={e.dataset_id}
																/>
															</div>
														) : null}
													</>
												)}
												{!studio && cands.length > 0 && (
													<section
														aria-label={`Driver analysis: ${s.name}`}
														style={{ marginTop: 14 }}
													>
														<div
															className={styles.actions}
															style={{
																justifyContent: 'space-between',
															}}
														>
															<h3
																className={shared.cardTitle}
																style={{ fontSize: '0.95rem' }}
															>
																Driver analysis
															</h3>
															{driverPicker}
														</div>
														<DriverImpact
															key={pick}
															modelVersionId={pick}
															onSwitch={(id) =>
																setDriverPick((d) => ({
																	...d,
																	[s.id]: id,
																}))
															}
														/>
													</section>
												)}
												{studio && cands.length > 0 && (
													<StudioTestTabs
														model={pick}
														picker={driverPicker}
														versions={versionTable}
														datasetId={e?.dataset_id ?? null}
														external={
															<ExternalDrivers
																specId={s.id}
																canPropose={can(
																	'model_developer',
																	'admin',
																)}
																isAdmin={can('admin')}
																askReason={askReason}
																say={say}
															/>
														}
														onSwitch={(id) =>
															setDriverPick((d) => ({
																...d,
																[s.id]: id,
															}))
														}
													/>
												)}
											</Card>
										);
									})}
							</div>
						)}

						{(tab === 'governance' || tab === 'approvals') &&
							(() => {
								const list = models.filter(
									(m) =>
										visibleSpec(m.spec_id) &&
										(tab !== 'approvals' || forSelected(m.spec_id)) &&
										(tab === 'governance'
											? m.status === 'deployed'
											: m.status !== 'deployed' &&
												m.status !== 'superseded' &&
												(m.status !== 'candidate' ||
													(m.acceptance?.all_pass ?? false))),
								);
								// the queue follows the selected prediction's version furthest along the flow, else the live one
								const rank = { approved: 3, validated: 2, submitted: 1 } as Record<
									string,
									number
								>;
								const queued =
									studio && tab === 'approvals'
										? ([...models]
												.filter(
													(m) =>
														m.spec_id === selected &&
														!m.is_baseline &&
														rank[m.status],
												)
												.sort(
													(a, b) =>
														rank[b.status] - rank[a.status] ||
														b.id - a.id,
												)[0] ??
											models.find(
												(m) =>
													m.spec_id === selected &&
													m.status === 'deployed',
											))
										: undefined;
								return (
									<>
										{queued && (
											<ApprovalQueue
												key={queued.id}
												modelId={queued.id}
												label={`${ENGINE[queued.engine] ?? queued.engine} ${queued.version_label}`}
												owner={
													selSpec?.config.business_owner?.name
														? nameOf(
																String(
																	selSpec.config.business_owner
																		.name,
																),
															)
														: null
												}
												onOpen={() => openPassport(queued.id)}
											/>
										)}
										{studio && tab === 'approvals' && !queued && (
											<p className={shared.empty}>
												Nothing of this prediction is in the approval flow:
												submit a version under Test & drivers.
											</p>
										)}
										{studio && tab === 'approvals' && list.length > 0 && (
											<h3
												className={shared.cardTitle}
												style={{ margin: '10px 0 0' }}
											>
												{/* what the list holds: candidates that met the criteria are not submitted yet */}
												{list.every((m) => m.status === 'candidate')
													? 'Candidates ready to submit'
													: list.some((m) => m.status === 'candidate')
														? 'Candidates and versions awaiting a decision'
														: 'Versions awaiting a decision'}
											</h3>
										)}
										<ul
											className={cand.grid}
											aria-label={
												tab === 'governance'
													? 'Models in production'
													: 'Models awaiting approval'
											}
										>
											{list.map((m) => (
												<GovernanceCard
													key={m.id}
													m={m}
													unit={specMeta[m.spec_id]?.unit}
													onOpen={() => openPassport(m.id)}
													who={who}
													mlflow={mlflow}
												/>
											))}
										</ul>
										{!list.length && (
											<p className={shared.empty}>
												{tab === 'governance'
													? 'No model in production for this selection. Models still in approval are under New predictions → Approvals.'
													: 'Nothing awaiting approval for this selection.'}
											</p>
										)}
									</>
								);
							})()}

						{tab === 'monitoring' && studio && (
							<ProductionMonitor
								checks={checks.filter((c) => visibleSpec(c.spec_id))}
								owner={(id) => {
									const o = specs.find((x) => x.id === id)?.config
										.business_owner as { name?: string } | undefined;
									return o?.name ? nameOf(String(o.name)) : null;
								}}
								label={sentence}
								runChecks={runChecksBtn}
								onRuns={() => go('runs')}
							/>
						)}
						{tab === 'monitoring' && !studio && (
							<>
								<MonitorSummary
									checks={checks.filter((c) => visibleSpec(c.spec_id))}
									models={models}
									onRuns={() => go('runs')}
								/>
								<Card
									title="Production monitoring"
									note="Latest result per check. Outcomes for a horizon arrive only after it has passed; drift alone does not prove a forecast got worse."
									right={runChecksBtn}
								>
									<div className={shared.tableWrap}>
										<table className={shared.table}>
											<thead>
												<tr>
													<th>Prediction</th>
													<th>Check</th>
													<th>Status</th>
													<th>Detail</th>
													<th>When</th>
												</tr>
											</thead>
											<tbody>
												{checks
													.filter((c) => visibleSpec(c.spec_id))
													.map((c) => (
														<tr key={`${c.spec_id}-${c.check_name}`}>
															<td>{c.spec}</td>
															<td>{sentence(c.check_name)}</td>
															<td>
																<Chip s={c.status} />
															</td>
															<td
																style={{
																	whiteSpace: 'normal',
																	minWidth: 260,
																}}
															>
																{c.detail}
															</td>
															<td>{fmtDate(c.at)}</td>
														</tr>
													))}
											</tbody>
										</table>
									</div>
									{!checks.length && (
										<p className={shared.empty}>Nothing in production yet.</p>
									)}
								</Card>
							</>
						)}

						{tab === 'runs' &&
							(modelTeam ? (
								<>
									<RegistryView
										status={mlflow}
										reload={reloadMlflow}
										canSync={can('model_developer', 'admin')}
										who={who}
									/>
									<RunsView
										key={params.get('run') ?? ''}
										initialRun={params.get('run')}
									/>
								</>
							) : ov ? (
								<p className={shared.empty}>
									Runs and the model registry are for the model team: developers,
									validators and approvers.
								</p>
							) : null)}

						{tab === 'widgets' &&
							(can('admin') ? (
								<WidgetStudio
									key={selected ?? 0}
									specId={selected}
									who={who}
									askReason={askReason}
									onDone={(t) => say(t)}
									onError={(t) => say(t, true)}
								/>
							) : (
								<p className={shared.empty}>
									Only administrators publish forecast widgets.
								</p>
							))}

						{tab === 'people' && (
							<>
								<ApprovalModeCard
									canEdit={can('admin')}
									askReason={askReason}
									onChanged={(t) => (say(t), reload())}
								/>
								<Card
									title="Governance roles"
									note="Used when models are approved by separate roles: a version's developer cannot validate or approve it; its validator cannot approve it."
								>
									<div className={shared.tableWrap}>
										<table className={shared.table}>
											<thead>
												<tr>
													<th>Person</th>
													{[
														'model_developer',
														'validator',
														'approver',
													].map((r) => (
														<th key={r}>{r.replace(/_/g, ' ')}</th>
													))}
												</tr>
											</thead>
											<tbody>
												{ov?.people.map((p) => (
													<tr key={p.user_id}>
														<td>{p.email}</td>
														{[
															'model_developer',
															'validator',
															'approver',
														].map((r) => (
															<td key={r}>
																<input
																	type="checkbox"
																	aria-label={`${p.email} ${r}`}
																	checked={p.roles.includes(r)}
																	disabled={!can('admin')}
																	onChange={(e) =>
																		act(
																			'role',
																			() =>
																				api(
																					'/api/predict/roles',
																					{
																						method: 'PUT',
																						body: {
																							user_id:
																								p.user_id,
																							role: r,
																							on: e
																								.target
																								.checked,
																						},
																					},
																				),
																			'Role updated.',
																		)
																	}
																/>
															</td>
														))}
													</tr>
												))}
											</tbody>
										</table>
									</div>
								</Card>
								<Card
									title="Audit trail"
									note="Append-only: every proposal, decision and run, with who and why."
								>
									<ol className={styles.steps}>
										{audit.map((a) => (
											<li key={a.id}>
												<span className={styles.small}>
													{new Date(a.at).toLocaleString('en-GB', {
														dateStyle: 'medium',
														timeStyle: 'short',
													})}
												</span>
												<span>
													<b>{a.action.replace(/_/g, ' ')}</b> ·{' '}
													{a.object_type} {a.object_id} · {who(a.actor)}
													{typeof a.detail?.reason === 'string'
														? ` · “${a.detail.reason}”`
														: ''}
												</span>
											</li>
										))}
									</ol>
								</Card>
							</>
						)}
					</div>
					{studio && <QuickHelp tab={tab as StudioTab} />}
				</div>
			</div>
			{passport && (
				<PassportDrawer
					p={passport}
					roles={roles}
					who={who}
					people={ov?.people ?? []}
					onClose={() => setPassport(null)}
					onChanged={async (t) => {
						say(t);
						reload();
						setPassport(await api<Passport>(`/api/predict/models/${passport.id}`));
					}}
					onError={(t) => say(t, true)}
				/>
			)}
			{reasonDialog}
			{toast && (
				<div
					className={`${styles.toast} ${toast.bad ? styles.toastBad : ''}`}
					role="status"
				>
					{toast.text}
				</div>
			)}
		</div>
	);
}

const STATUS_TONE: Record<string, string> = {
	deployed: 'ok',
	approved: 'ok',
	validated: 'ok',
	candidate: 'warn',
	submitted: 'warn',
	rejected: 'bad',
	superseded: 'warn',
};

/** A model as a compact card (like a prediction opportunity): name, what it is, three figures and where to go next. */
function GovernanceCard({
	m,
	unit,
	onOpen,
	who,
	mlflow,
}: {
	m: ModelRow;
	unit?: string;
	onOpen: () => void;
	who: (id?: string) => string;
	mlflow: MlflowStatus | null;
}) {
	const crit = withOverrides(m);
	const met = crit.filter((c) => c.pass || c.overridden).length;
	const run = mlflow?.runs_by_model_version?.[String(m.id)];
	const reg = mlflow?.registered_models
		?.flatMap((r) => r.versions.map((v) => ({ ...v, model: r.name })))
		.find((v) => v.model_version_id === String(m.id));
	return (
		<li className={cand.card} aria-label={`${m.spec} ${m.version_label}`}>
			<button
				type="button"
				className={cand.hit}
				onClick={onOpen}
				aria-label={`Approval center: ${m.spec} ${m.version_label}`}
			/>
			<div className={cand.head}>
				<span className={cand.kind}>{unit ?? 'Forecast'}</span>
				<span className={`${cand.pill} ${cand[`pill_${STATUS_TONE[m.status] ?? 'warn'}`]}`}>
					{m.status.replace(/_/g, ' ')}
				</span>
			</div>
			<h3 className={cand.title}>
				{m.spec} {m.version_label}
			</h3>
			<p className={cand.summary}>
				{ENGINE[m.engine] ?? m.engine} · developed by {who(m.created_by)}
				{reg?.alias === 'production'
					? ` · registry v${reg.version} (production)`
					: reg
						? ` · registry v${reg.version}`
						: ''}
			</p>
			<div className={cand.facts}>
				<span>
					<small>Rolling WAPE</small>
					{pct(m.metrics.rolling.wape)}
				</span>
				<span>
					<small>Holdout WAPE</small>
					{pct(m.metrics.holdout.wape)}
				</span>
				<span title={acceptanceSummary(crit)}>
					<small>Acceptance</small>
					{crit.length ? `${met} of ${crit.length} met` : '—'}
				</span>
			</div>
			<div className={cand.actions}>
				<button type="button" className={cand.primary} onClick={onOpen}>
					Approval center
				</button>
				{run && (
					<a className={cand.ghost} href={`?tab=runs&run=${run.run_id}`}>
						Training run
					</a>
				)}
			</div>
		</li>
	);
}

function PassportDrawer({
	p,
	roles,
	who,
	people,
	onClose,
	onChanged,
	onError,
}: {
	p: Passport;
	roles: Set<string>;
	who: (id?: string) => string;
	people: Person[];
	onClose: () => void;
	onChanged: (t: string) => void;
	onError: (t: string) => void;
}) {
	const g = p.sections.governance;
	const [checklist, setChecklist] = useState<Record<string, 'pass' | 'fail'>>(
		Object.fromEntries(SECTIONS.map((s) => [s, 'pass'])),
	);
	const [reason, setReason] = useState('');
	const [showData, setShowData] = useState(false);
	const run = async (path: string, body: unknown, ok: string) => {
		try {
			await api(`/api/predict/models/${p.id}/${path}`, { method: 'POST', body });
			setReason('');
			onChanged(ok);
		} catch (e) {
			onError((e as Error).message);
		}
	};
	const s = p.sections;
	const blocked = g.blocked_by.length > 0;
	return (
		<>
			<div className={styles.scrim} onClick={onClose} />
			<aside className={styles.drawer} role="dialog" aria-label={`Model passport ${p.label}`}>
				<div className={shared.top}>
					<div>
						<h2 className={shared.cardTitle} style={{ fontSize: '1.3rem' }}>
							{p.label}
						</h2>
						<p className={styles.small}>
							Model passport · {ENGINE[p.engine] ?? p.engine} · tier {g.tier}
						</p>
					</div>
					<div className={styles.actions}>
						<Chip s={p.status} />
						<button type="button" className={styles.btn} onClick={onClose}>
							Close
						</button>
					</div>
				</div>
				<section className={shared.card} aria-label="Model approval center">
					<h3 className={shared.cardTitle}>Model approval center</h3>
					<ul className={styles.checklist}>
						{g.items.map((i) => (
							<li key={i.item} className={styles.checkRow}>
								<span>{i.item}</span>
								<Chip
									s={
										i.ok
											? 'pass'
											: i.detail === 'pending' || !i.detail
												? 'warn'
												: 'fail'
									}
								>
									{i.ok ? 'passed' : (i.detail ?? 'pending')}
								</Chip>
							</li>
						))}
						<li className={styles.checkRow}>
							<span>
								<b>Production authorisation</b>
							</span>
							<Chip
								s={
									p.status === 'deployed'
										? 'deployed'
										: blocked
											? 'blocked'
											: 'pass'
								}
							>
								{p.status === 'deployed'
									? 'in production'
									: blocked
										? 'blocked'
										: 'ready'}
							</Chip>
						</li>
					</ul>
					{(g.acceptance?.length ?? 0) > 0 && (
						<div style={{ marginTop: 8 }}>
							<b className={styles.small}>
								Acceptance criteria (open one to see why)
							</b>
							<AcceptanceList
								criteria={g.acceptance ?? []}
								canOverride={roles.has('admin')}
								locked={p.status === 'deployed'}
								who={who}
								onOverride={async (criterion, why) => {
									await api(`/api/predict/models/${p.id}/override`, {
										method: 'POST',
										body: { criterion, reason: why },
									});
									onChanged(
										'Criterion overridden; the approval steps still apply.',
									);
								}}
							/>
						</div>
					)}
					{g.approval?.expires_at && (
						<p className={styles.small}>
							Approval valid until {fmtDate(g.approval.expires_at)}
							{g.approval.expired ? ' (expired: a new approval is needed)' : ''}.
						</p>
					)}
					{blocked && p.status !== 'deployed' && (
						<p className={styles.small}>Blocked by: {g.blocked_by.join('; ')}.</p>
					)}
					{g.validation && (
						<p className={styles.small}>
							Validated ({g.validation.conclusion}) by {who(g.validation.validator)},{' '}
							{fmtDate(g.validation.at)}: “{g.validation.reason}”
						</p>
					)}
					{g.approvals.map((a) => (
						<p key={a.at} className={styles.small}>
							{a.role.replace(/_/g, ' ')} {a.decision} by {who(a.by_user)},{' '}
							{fmtDate(a.at)}: “{a.reason}”
						</p>
					))}
					<NextStep p={p} people={people} roles={roles} who={who} />
					{canAct(p, roles) && (
						<div className={styles.form} style={{ marginTop: 10 }}>
							<label className={`${styles.field} ${styles.fieldWide}`}>
								Reason (required for every decision)
								<textarea
									className={styles.input}
									value={reason}
									onChange={(e) => setReason(e.target.value)}
								/>
							</label>
						</div>
					)}
					{roles.has('validator') &&
						['submitted', 'validated', 'rejected'].includes(p.status) && (
							<fieldset
								className={styles.field}
								style={{ border: 0, padding: 0, margin: '8px 0' }}
							>
								<legend>Independent validation checklist</legend>
								{SECTIONS.map((sec) => (
									<label
										key={sec}
										style={{
											display: 'flex',
											gap: 8,
											alignItems: 'center',
											color: 'var(--ff-fg)',
										}}
									>
										<select
											className={styles.input}
											style={{ padding: '3px 8px' }}
											value={checklist[sec]}
											onChange={(e) =>
												setChecklist((x) => ({
													...x,
													[sec]: e.target.value as 'pass' | 'fail',
												}))
											}
											aria-label={sec}
										>
											<option value="pass">pass</option>
											<option value="fail">fail</option>
										</select>
										{sec}
									</label>
								))}
							</fieldset>
						)}
					<div className={styles.actions}>
						{p.status === 'candidate' && (
							<button
								type="button"
								className={styles.btnPrimary}
								disabled={!roles.has('model_developer') && !roles.has('admin')}
								onClick={() =>
									run(
										'submit',
										undefined,
										'Submitted for independent validation.',
									)
								}
							>
								Submit for validation
							</button>
						)}
						{['submitted', 'validated', 'rejected'].includes(p.status) &&
							roles.has('validator') && (
								<>
									<button
										type="button"
										className={styles.btnPrimary}
										onClick={() =>
											run(
												'validate',
												{
													checklist: SECTIONS.map((x) => ({
														item: x,
														result: checklist[x],
													})),
													conclusion: Object.values(checklist).every(
														(v) => v === 'pass',
													)
														? 'pass'
														: 'fail',
													reason,
												},
												'Validation recorded.',
											)
										}
									>
										Record validation
									</button>
								</>
							)}
						{['validated', 'approved'].includes(p.status) && (
							<>
								<button
									type="button"
									className={styles.btn}
									onClick={() =>
										run(
											'signoff',
											{ decision: 'approve', reason },
											'Business sign-off recorded.',
										)
									}
								>
									Business owner sign-off
								</button>
								{roles.has('approver') && (
									<>
										<button
											type="button"
											className={styles.btnPrimary}
											onClick={() =>
												run(
													'approve',
													{ decision: 'approve', reason },
													'Approval recorded.',
												)
											}
										>
											Approve
										</button>
										<button
											type="button"
											className={styles.btnDanger}
											onClick={() =>
												run(
													'approve',
													{ decision: 'reject', reason },
													'Rejection recorded.',
												)
											}
										>
											Reject
										</button>
									</>
								)}
							</>
						)}
						{g.mode === 'admin' &&
							roles.has('admin') &&
							!['approved', 'deployed'].includes(p.status) && (
								<>
									<button
										type="button"
										className={styles.btnPrimary}
										onClick={() =>
											run(
												'admin-approve',
												{ decision: 'approve', reason },
												'Approved by the administrator.',
											)
										}
									>
										Approve as administrator
									</button>
									<button
										type="button"
										className={styles.btnDanger}
										onClick={() =>
											run(
												'admin-approve',
												{ decision: 'reject', reason },
												'Rejected by the administrator.',
											)
										}
									>
										Reject
									</button>
								</>
							)}
						{(roles.has('approver') || (g.mode === 'admin' && roles.has('admin'))) &&
							p.status === 'approved' && (
								<button
									type="button"
									className={styles.btnPrimary}
									disabled={blocked}
									onClick={() =>
										run('deploy', { reason }, 'Authorised for production.')
									}
								>
									Authorise production
								</button>
							)}
					</div>
				</section>
				<section className={shared.card}>
					<h3 className={shared.cardTitle}>Business purpose</h3>
					<dl className={styles.kv}>
						<dt>Purpose</dt>
						<dd>{String(s.business_purpose.purpose ?? '—')}</dd>
						<dt>Definition</dt>
						<dd>{String(s.business_purpose.definition ?? '—')}</dd>
						<dt>Owner</dt>
						<dd>{s.business_purpose.owner?.name ?? '—'}</dd>
						<dt>Use</dt>
						<dd>{String(s.business_purpose.use ?? '—')}</dd>
					</dl>
				</section>
				<section className={shared.card}>
					<div className={styles.actions} style={{ justifyContent: 'space-between' }}>
						<h3 className={shared.cardTitle}>Data and quality gate</h3>
						{s.lineage.dataset ? (
							<button
								type="button"
								className={styles.btn}
								onClick={() => setShowData((v) => !v)}
							>
								{showData ? 'Hide training data' : 'Open training data'}
							</button>
						) : null}
					</div>
					{showData && s.lineage.dataset ? (
						<TrainingData datasetId={Number(s.lineage.dataset)} />
					) : null}
					<dl className={styles.kv}>
						<dt>Source</dt>
						<dd>
							{prettySource(s.data.table, s.data.measure)} by{' '}
							{prettyName(String(s.data.date)).toLowerCase()} (
							{String(s.data.aggregation)}, {String(s.data.semantics)})
						</dd>
						<dt>Covers</dt>
						<dd>
							{String(s.data.covers)}
							{s.data.unit_is_label
								? ' (the business unit is a label here, it does not filter the data)'
								: ''}
						</dd>
						<dt>Point in time</dt>
						<dd>known at: {String(s.data.availability)}</dd>
						<dt>Dataset</dt>
						<dd>
							{String(s.data.periods)} months, {monthYear(String(s.data.first))} –{' '}
							{monthYear(String(s.data.last))}
						</dd>
					</dl>
					<ul className={styles.checklist} style={{ marginTop: 8 }}>
						{s.data.checks?.map((c) => (
							<li key={c.check} className={styles.checkRow}>
								<span>
									{sentence(c.check)}
									<br />
									<span className={styles.small}>{c.detail}</span>
								</span>
								<Chip s={c.status} />
							</li>
						))}
					</ul>
				</section>
				{/* the full lineage of this version, source to screen, with the exact values (owner, 20 Nov 2026) */}
				<section className={shared.card} aria-label="Lineage">
					<h3 className={shared.cardTitle}>Lineage · from source to screen</h3>
					<ModelChain modelId={p.id} who={who} engineName={(e) => ENGINE[e] ?? e} />
				</section>
				<section className={shared.card}>
					<h3 className={shared.cardTitle}>Backtesting and benchmark</h3>
					<p className={styles.small}>
						Rolling origins: {s.backtesting.per_origin?.length ?? 0} · WAPE{' '}
						{pct(s.backtesting.rolling.wape)} · bias {pct(s.backtesting.rolling.bias)} ·
						80% coverage {pct(s.backtesting.rolling.coverage80)} · holdout WAPE{' '}
						{pct(s.backtesting.holdout.wape)}
					</p>
					{s.backtesting.interval_support ? (
						<p className={styles.small} aria-label="Interval support">
							{Object.entries(s.backtesting.interval_support).map(([lv, x], i) => {
								// the outcome first (business review FF-PF-06): 5 points under nominal is too narrow
								const narrow =
									x.coverage !== null && x.coverage < Number(lv) / 100 - 0.05;
								return (
									<span key={lv}>
										{i ? ' · ' : ''}
										{x.status === 'unavailable' ? (
											<>
												<b>{lv}% range not available</b> (too few test
												errors to calibrate it)
											</>
										) : (
											<>
												<b>
													{lv}% range{' '}
													{narrow ? 'is too narrow: held' : 'held'}{' '}
													{pct(x.coverage)} of outcomes
												</b>
												. Tested on {x.origins_per_month} test runs per
												forecast month; {x.min_origins} required.
												{narrow || x.status === 'thin'
													? ' Do not rely on it for headroom decisions.'
													: ''}
											</>
										)}
									</span>
								);
							})}
						</p>
					) : null}
					<div className={shared.tableWrap}>
						<table className={shared.table}>
							<thead>
								<tr>
									<th>Model</th>
									<th className={shared.num}>WAPE</th>
									<th className={shared.num}>Bias</th>
									<th className={shared.num}>80% cov.</th>
									<th className={shared.num}>Holdout</th>
								</tr>
							</thead>
							<tbody>
								{s.benchmarking.models.map((m) => (
									<tr
										key={m.id}
										style={m.id === p.id ? { fontWeight: 700 } : undefined}
									>
										<td>
											{ENGINE[m.engine] ?? m.engine}{' '}
											{m.baseline ? '(baseline)' : ''}
										</td>
										<td className={shared.num}>{pct(m.wape)}</td>
										<td className={shared.num}>{pct(m.bias)}</td>
										<td className={shared.num}>{pct(m.coverage80)}</td>
										<td className={shared.num}>{pct(m.holdout_wape)}</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
				</section>
				<section className={shared.card}>
					<h3 className={shared.cardTitle}>Explainability and robustness</h3>
					<p className={styles.small}>
						{s.explainability?.method}
						{s.explainability?.form ? ` · ${s.explainability.form}` : ''}.{' '}
						{s.explainability?.note}
					</p>
					<DriverImpact modelVersionId={p.id} />
					<p className={styles.small}>
						Forecast change when the last value moves +5%:{' '}
						{pct(s.robustness?.last_plus_5pct)}; −5%:{' '}
						{pct(s.robustness?.last_minus_5pct)}; after a −10% shock on the last three
						months: {pct(s.robustness?.shock_minus_10pct_last3)}.
					</p>
				</section>
				<section className={shared.card}>
					<h3 className={shared.cardTitle}>Limitations and monitoring</h3>
					<ul style={{ margin: 0, paddingLeft: 18, fontSize: '0.82rem' }}>
						{s.limitations.map((l) => (
							<li key={l}>{l}</li>
						))}
					</ul>
					<p className={styles.small}>Monitored: {s.monitoring.checks.join(', ')}.</p>
					<p className={styles.small}>
						<span
							title={`experiment ${String(s.lineage.experiment)} · run ${String(s.lineage.mlflow_run ?? '—')} · dataset ${String(s.lineage.dataset)}`}
						>
							Lineage: the experiment, its tracked run and its training data are kept
							with this version (see Run tracking).
						</span>
					</p>
				</section>
			</aside>
		</>
	);
}

function MonitorSummary({
	checks,
	models,
	onRuns,
}: {
	checks: Check[];
	models: ModelRow[];
	onRuns: () => void;
}) {
	const bySpec = new Map<number, Check[]>();
	for (const c of checks) bySpec.set(c.spec_id, [...(bySpec.get(c.spec_id) ?? []), c]);
	if (!bySpec.size) return null;
	return (
		<div className={styles.oppGrid} role="region" aria-label="Model health">
			{[...bySpec.entries()].map(([sid, cs]) => {
				const n = (st: string) => cs.filter((c) => c.status === st).length;
				// a check that measured nothing is never "healthy" (PF-P1-06)
				const worst =
					n('fail') || n('alert')
						? 'fail'
						: n('warn') || n('not_measured')
							? 'warn'
							: 'pass';
				const live = models.find((m) => m.spec_id === sid && m.status === 'deployed');
				return (
					<Card
						key={sid}
						title={cs[0].spec}
						note={
							live
								? `${ENGINE[live.engine] ?? live.engine} ${live.version_label} in production`
								: 'Not in production'
						}
						right={
							<Chip s={worst}>
								{worst === 'pass'
									? 'healthy'
									: worst === 'warn'
										? 'watch'
										: 'needs review'}
							</Chip>
						}
					>
						<div className={styles.actions}>
							<Chip s={n('pass') + n('ok') ? 'pass' : 'neutral'}>
								{n('pass') + n('ok')} ok
							</Chip>
							<Chip s={n('warn') ? 'warn' : 'neutral'}>{n('warn')} watch</Chip>
							<Chip s={n('fail') + n('alert') ? 'fail' : 'neutral'}>
								{n('fail') + n('alert')} review
							</Chip>
							<Chip s={n('not_measured') ? 'warn' : 'neutral'}>
								{n('not_measured')} not measured
							</Chip>
						</div>
						<ul className={styles.checklist} style={{ marginTop: 8 }}>
							{cs.map((c) => (
								<li key={c.check_name} className={styles.checkRow}>
									<span>{sentence(c.check_name)}</span>
									<Chip s={c.status} />
								</li>
							))}
						</ul>
						<div className={styles.actions} style={{ marginTop: 8 }}>
							<button type="button" className={styles.btn} onClick={onRuns}>
								Compare training runs
							</button>
							<span className={styles.small}>Last checked {fmtDate(cs[0].at)}</span>
						</div>
					</Card>
				);
			})}
		</div>
	);
}

/** Whether this person has a governance action on this version right now (otherwise no reason field is shown). */
function canAct(p: Passport, roles: Set<string>): boolean {
	const st = p.status;
	if (p.sections.governance.mode === 'admin') return roles.has('admin') && st !== 'deployed';
	return (
		(st === 'candidate' && (roles.has('model_developer') || roles.has('admin'))) ||
		(['submitted', 'validated', 'rejected'].includes(st) && roles.has('validator')) ||
		['validated', 'approved'].includes(st) ||
		(st === 'approved' && roles.has('approver'))
	);
}

/** What has to happen next for this version, and who can do it: separation of duties made visible. */
function NextStep({
	p,
	people,
	roles,
	who,
}: {
	p: Passport;
	people: Person[];
	roles: Set<string>;
	who: (id?: string) => string;
}) {
	const g = p.sections.governance;
	const developer = String(p.sections.lineage?.developer ?? '');
	const owner = p.sections.business_purpose.owner;
	const holders = (role: string) =>
		people
			.filter((x) => x.roles.includes(role))
			.map((x) => x.email)
			.join(', ') ||
		`nobody yet: an administrator grants the ${role.replace(/_/g, ' ')} role under People & audit`;
	const item = (k: string) => g.items.find((i) => i.item.startsWith(k));
	let step: { who: string; what: string } | null = null;
	if (g.mode === 'admin' && p.status !== 'deployed') {
		step =
			item('Rolling backtests') && !item('Rolling backtests')!.ok
				? {
						who: 'An administrator',
						what: 'overrides each failing acceptance criterion with a reason, or a better experiment is run; then approves.',
					}
				: p.status === 'approved'
					? { who: 'An administrator', what: 'authorises production.' }
					: {
							who: 'An administrator',
							what: 'approves this version with a reason (this organisation approves models by an administrator).',
						};
	} else if (p.status === 'deployed') step = null;
	else if (p.status === 'candidate')
		step = {
			who: 'The model developer (or an administrator)',
			what: 'submits this version for independent validation.',
		};
	else if (item('Rolling backtests') && !item('Rolling backtests')!.ok)
		step = {
			who: 'An administrator',
			what: 'overrides each failing acceptance criterion with a reason (open the criterion below), or the developer runs a better experiment. Until then production stays blocked.',
		};
	else if (item('Independent validation') && !item('Independent validation')!.ok)
		step = {
			who: `A validator (${holders('validator')})`,
			what: 'records the independent validation. The developer of this version cannot.',
		};
	else if (item('Business owner sign-off') && !item('Business owner sign-off')!.ok)
		step = {
			who: `The business owner (${owner?.name ?? '—'})`,
			what: 'signs off that the forecast is fit for its purpose.',
		};
	else if (item('Approval') && !item('Approval')!.ok)
		step = {
			who: `An approver (${holders('approver')})`,
			what: 'approves the version. Its validator cannot.',
		};
	else if (p.status === 'approved')
		step = { who: `An approver (${holders('approver')})`, what: 'authorises production.' };
	if (!step) return null;
	const mine = canAct(p, roles);
	return (
		<div
			className={styles.warnBox}
			role="note"
			aria-label="Next step"
			style={{ marginTop: 10 }}
		>
			<b>Next step:</b> {step.who} {step.what}
			{!mine && (
				<>
					<br />
					<span className={styles.small}>
						You have no action on this version right now
						{developer ? ` (developed by ${who(developer)})` : ''}: separation of duties
						keeps the developer, validator and approver apart.
					</span>
				</>
			)}
		</div>
	);
}

/** Who approves models in this organisation: an administrator alone, or separate roles (validator, owner, approver). */
function ApprovalModeCard({
	canEdit,
	askReason,
	onChanged,
}: {
	canEdit: boolean;
	askReason: (t: string, o?: { hint?: string; confirm?: string }) => Promise<string>;
	onChanged: (t: string) => void;
}) {
	const [mode, setMode] = useState<'admin' | 'separated' | null>(null);
	useEffect(() => {
		api<{ mode: 'admin' | 'separated' }>('/api/predict/settings/approval-mode')
			.then((x) => setMode(x.mode))
			.catch(() => setMode(null));
	}, []);
	const change = async (m: 'admin' | 'separated') => {
		try {
			const reason = await askReason(
				m === 'admin'
					? 'Let an administrator approve models alone'
					: 'Approve models with separate roles',
				{ confirm: 'Change' },
			);
			await api('/api/predict/settings/approval-mode', {
				method: 'PUT',
				body: { mode: m, reason },
			});
			setMode(m);
			onChanged('Approval mode changed.');
		} catch (e) {
			if ((e as Error).message !== 'Cancelled.') onChanged((e as Error).message);
		}
	};
	return (
		<Card
			title="Who approves models"
			note="An administrator alone (one person, with a reason, recorded as single-approver; never the person who built the model, unless they are the organisation's only administrator, then flagged as a self-approval) or separate roles (a validator, the business owner and an approver, never the developer)."
		>
			<div className={styles.actions} role="radiogroup" aria-label="Who approves models">
				{(
					[
						['admin', 'Administrator'],
						['separated', 'Separate roles'],
					] as const
				).map(([k, l]) => (
					<button
						key={k}
						type="button"
						role="radio"
						aria-checked={mode === k}
						className={mode === k ? styles.btnPrimary : styles.btn}
						disabled={!canEdit || mode === k}
						onClick={() => change(k)}
					>
						{l}
					</button>
				))}
			</div>
		</Card>
	);
}
