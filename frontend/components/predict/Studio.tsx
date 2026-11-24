'use client';

/* Predictive Admin V3: the studio frame around the existing Predictive Intelligence screens — a lifecycle rail on the
   left (Overview, the five steps, Live & Monitor, the Model Lab) and Quick Help on the right with the eight engine
   stages. It only navigates; every screen inside is the existing one, reading the API. */

import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { Icon, IconName } from '@/common/icons';
import { api } from '@/lib/predict/api';
import styles from './studio.module.css';

export type StudioTab =
	| 'overview'
	| 'discover'
	| 'configure'
	| 'experiments'
	| 'approvals'
	| 'widgets'
	| 'monitoring'
	| 'governance'
	| 'runs'
	| 'people';

type Step = { tab: StudioTab; label: string; n?: string; short?: string; icon: IconName };
// the rail names the screens; the ribbon names the steps of one prediction in the reference's short words
export const STUDIO_STEPS: Step[] = [
	{ tab: 'overview', label: 'Overview', icon: IconName.View },
	{
		tab: 'discover',
		label: 'Ontology scan',
		n: '01',
		short: 'Discover',
		icon: IconName.Discovery,
	},
	{ tab: 'configure', label: 'Configure', n: '02', short: 'Configure', icon: IconName.Settings },
	{
		tab: 'experiments',
		label: 'Test & drivers',
		n: '03',
		short: 'Test & Drivers',
		icon: IconName.ChartLine,
	},
	{
		tab: 'approvals',
		label: 'Approvals',
		n: '04',
		short: 'Approve',
		icon: IconName.Certification,
	},
	{ tab: 'widgets', label: 'Publish & place', n: '05', short: 'Publish', icon: IconName.Upload },
	{ tab: 'monitoring', label: 'Live & monitor', icon: IconName.Lightning },
];
export const LAB_STEPS: Step[] = [
	{ tab: 'governance', label: 'Model passports', icon: IconName.Certification },
	{ tab: 'runs', label: 'Runs & MLflow', icon: IconName.ChartBar },
	{ tab: 'people', label: 'People & audit', icon: IconName.Users },
];

/** The headline of each screen: what the person decides there, in one line (the reference's screen titles, our words). */
export const STEP_HEAD: Record<StudioTab, [string, string]> = {
	overview: [
		'Set the rules. Then build forecasts.',
		'The quality policy applies to every prediction configured from now on; continue where you stopped below.',
	],
	discover: [
		'Find what your data can forecast.',
		'AI proposes targets from your ontology; checks on your data measure their history and pre-test them.',
	],
	configure: [
		'Decide what the forecast is for.',
		'Name the accountable owner, the horizon and the drivers; the criteria start from the policy.',
	],
	experiments: [
		'See the model. Understand its drivers.',
		'Compare every candidate with the best simple baseline, check what could mislead, and see where each input comes from.',
	],
	approvals: [
		'People decide what goes live.',
		'Each decision goes to the person whose role it is, with a reason, and is recorded.',
	],
	widgets: [
		'Put an approved forecast where people work.',
		'Publish it as a widget and choose the place and the audience.',
	],
	monitoring: [
		'Keep live forecasts honest.',
		'Freshness, drift, accuracy and approval expiry, with the owner of each forecast.',
	],
	governance: [
		'Every version’s evidence.',
		'Model passports: data, method, backtests, limits and approvals.',
	],
	runs: ['Every run, tracked.', 'Training and forecast runs in MLflow, compared side by side.'],
	people: [
		'Who decides, and what happened.',
		'Governance roles, the approval mode and the audit trail.',
	],
};

type Progress = {
	spec_id: number;
	name: string;
	steps: { tab: StudioTab; state: 'done' | 'current' | 'todo'; detail: string }[];
};

/** The prediction the studio's steps follow (owner, 19 Nov 2026: "these steps should be for the selected predictor
 *  only"), in the page header. */
export function PredictionPicker({
	predictions,
	selected,
	onSelect,
}: {
	predictions: { id: number; name: string }[];
	selected: number | null;
	onSelect: (id: number) => void;
}) {
	return (
		<label className={styles.pick}>
			<span>Prediction</span>
			<select
				value={selected ?? ''}
				onChange={(e) => onSelect(Number(e.target.value))}
				aria-label="Prediction the steps follow"
			>
				{!selected && <option value="">Pick a prediction</option>}
				{predictions.map((x) => (
					<option key={x.id} value={x.id}>
						{x.name}
					</option>
				))}
			</select>
		</label>
	);
}

/** The five steps of the selected prediction, as in the reference: "01 Discover › … › 05 Publish", the current screen
 *  dark; a step this prediction has done carries a tick (from the API), its detail in the tooltip. */
export function StepRibbon({
	tab,
	go,
	selected,
	refresh = 0,
}: {
	tab: StudioTab;
	go: (t: StudioTab) => void;
	selected: number | null;
	refresh?: number;
}) {
	const [prog, setProg] = useState<Progress | null>(null);
	useEffect(() => {
		if (!selected) return;
		let live = true;
		api<Progress>(`/api/predict/specs/${selected}/progress`)
			.then((d) => live && setProg(d))
			.catch(() => live && setProg(null));
		return () => {
			live = false;
		};
	}, [selected, refresh]);
	const steps = STUDIO_STEPS.filter((x) => x.n);
	if (!steps.some((x) => x.tab === tab)) return null;
	const p = prog && prog.spec_id === selected ? prog : null;
	const state = (t: StudioTab) => p?.steps.find((x) => x.tab === t);
	return (
		<nav className={styles.ribbon} aria-label="Steps to a published forecast">
			{steps.map((x, i) => {
				const st = state(x.tab);
				return (
					<button
						key={x.tab}
						type="button"
						className={`${x.tab === tab ? styles.ribbonOn : styles.ribbonItem} ${st ? styles[`r_${st.state}`] : ''}`}
						aria-current={x.tab === tab ? 'step' : undefined}
						title={st?.detail}
						onClick={() => go(x.tab)}
					>
						<span className={styles.ribbonNum}>{x.n}</span>
						<span>{x.short}</span>
						{st?.state === 'done' && (
							<span className={styles.ribbonDone} aria-hidden="true">
								✓
							</span>
						)}
						{st && (
							<span
								className={styles.srOnly}
							>{` (${st.state === 'todo' ? 'to do' : st.state})`}</span>
						)}
						{i < steps.length - 1 && (
							<span className={styles.chev} aria-hidden="true">
								›
							</span>
						)}
					</button>
				);
			})}
		</nav>
	);
}

/** The thresholds Quick Help defines on the Overview (each gets a "What is this?" in the policy card). */
export const termKeys = (): Set<string> => new Set((HELP.overview.terms ?? []).map((t) => t[0]));

/** Ask Quick Help to show a definition (from a threshold's "What is this?"). */
export const showTerm = (key: string) =>
	window.dispatchEvent(new CustomEvent('quickhelp:term', { detail: key }));

const HELP: Record<
	StudioTab,
	{
		title: string;
		intro: string;
		steps: [string, string][];
		tip: string;
		who: string;
		next: string;
		terms?: [string, string, string][];
	}
> = {
	overview: {
		title: 'How this workspace works',
		intro: 'Set the quality policy first. Then scan the ontology, and take one opportunity through to a governed forecast.',
		steps: [
			['Set the thresholds', 'They apply to every prediction configured from now on.'],
			['Scan your ontology', 'Opportunities come from your own tables and columns.'],
			['Ship what is approved', 'Only an authorised version reaches dashboards.'],
		],
		tip: 'Only an approved version with a completed official run appears in business dashboards.',
		who: 'An administrator sets the policy; every change is a new version with a reason.',
		next: 'Scan the ontology for targets worth forecasting.',
		terms: [
			[
				'min_history_periods',
				'Recommended history',
				'Months of history a target needs before it is tested.',
			],
			[
				'min_improvement_vs_baseline',
				'Baseline improvement',
				'How much lower a model’s rolling error must be than the best simple method (last value or same month last year).',
			],
			[
				'max_abs_bias',
				'Maximum absolute bias',
				'Systematic over- or under-forecasting on data the model never saw, as a share of the actuals.',
			],
			[
				'max_train_to_rolling_wape_gap_pp',
				'Overfitting gap',
				'How much worse the one-month-ahead error is on unseen data than on the training data, in percentage points.',
			],
			[
				'max_top1_attribution_share_pct',
				'Max top-1 dependence',
				'The share of the model’s attribution held by its largest input.',
			],
			[
				'max_top2_attribution_share_pct',
				'Max top-2 dependence',
				'The share of the model’s attribution held by its two largest inputs: what it leans on, not what causes the outcome.',
			],
		],
	},
	discover: {
		title: 'Ontology scan',
		intro: 'AI proposes targets; checks on your data measure their history and pre-test simple models against a baseline.',
		steps: [
			['Scan', 'Every proposal is checked against a real column of your catalog.'],
			['Read readiness', 'Feasible, below criteria or insufficient, with the reason.'],
			['Pick one', 'Configure it as a prediction.'],
		],
		tip: 'A proposal is not a model or a forecast. Classification targets are not trainable in this release.',
		who: 'A model developer or administrator picks an opportunity; dismissing one asks for a reason.',
		next: 'Configure the chosen target as a prediction.',
		terms: [
			[
				'pretest',
				'Pre-test',
				'A quick backtest of simple models on the target’s history, against the best baseline.',
			],
		],
	},
	configure: {
		title: 'Business setup',
		intro: 'Name an accountable business owner, the purpose, the horizon and the drivers. The criteria start from the policy.',
		steps: [
			['Choose the owner', 'Someone in your organisation other than you.'],
			['Keep the policy', 'A looser criterion needs an administrator and a reason.'],
			['Pick the horizon and drivers', 'Only what the history can be tested on.'],
		],
		tip: 'The business owner is accountable for the forecast’s use; they never tune algorithms.',
		who: 'A model developer configures; an administrator approves the specification.',
		next: 'Once the specification is approved, run the experiment.',
		terms: [
			[
				'horizon',
				'Horizon',
				'How many months ahead the forecast reaches; it must be testable on the history.',
			],
		],
	},
	experiments: {
		title: 'Test & drivers',
		intro: 'Compare every candidate with the baselines on rolling backtests and an untouched holdout, and see what drives it.',
		steps: [
			['Check quality', 'WAPE, bias and interval coverage against the policy.'],
			['Read the drivers', 'Their contribution per month and their source columns.'],
			[
				'Submit or stop',
				'Only a version that meets the criteria, or one with a recorded override.',
			],
		],
		tip: 'Driver contributions explain the model’s prediction, not cause and effect in the business.',
		who: 'The model developer submits a version; a failed criterion needs an administrator’s override with a reason.',
		next: 'Submit the version for validation and the business owner’s sign-off.',
		terms: [
			[
				'wape',
				'WAPE',
				'Weighted absolute percentage error: total absolute error divided by total actuals.',
			],
			[
				'holdout',
				'Holdout',
				'The last months of history, kept aside and used once, after the model was chosen.',
			],
			[
				'origin',
				'Backtest origin',
				'A past date the model is trained up to and then asked to forecast from.',
			],
		],
	},
	approvals: {
		title: 'Approvals',
		intro: 'Each decision goes to the person whose role it is, with a reason, and is recorded.',
		steps: [
			['Specification', 'An administrator approves the target, owner and criteria.'],
			['Validation and sign-off', 'A validator and the business owner, never the developer.'],
			['Authorisation', 'Tier 3 needs two different approvers.'],
		],
		tip: 'The API enforces who may decide; a button that is shown does not grant the right.',
		who: 'A validator, the business owner and the approvers, never the version’s developer.',
		next: 'An authorised version is deployed and its official run starts.',
		terms: [
			[
				'tier',
				'Tier',
				'How material the forecast’s use is; Tier 3 needs two different approvers.',
			],
		],
	},
	widgets: {
		title: 'Publish & place',
		intro: 'Publish an approved forecast as a widget and choose where people see it.',
		steps: [
			['Check readiness', 'Approval, deployment and an official run are separate states.'],
			['Choose the place', 'Home, dashboards, the Forecasts page or Budgeting & FP&A.'],
			['Choose the audience', 'Everyone, or the roles that may see it.'],
		],
		tip: 'Publishing a forecast does not approve the FP&A business outlook; that keeps its own approval.',
		who: 'An administrator publishes and chooses the audience.',
		next: 'People see the forecast where it is placed; monitoring starts.',
	},
	monitoring: {
		title: 'Live & monitor',
		intro: 'Keep forecasts current, accurate and owned once they are live.',
		steps: [
			['Review signals', 'Freshness, drift, accuracy and approval expiry.'],
			['Act on alerts', 'Retraining is proposed, never promoted on its own.'],
			['Roll back if needed', 'To an earlier authorised version, with a reason.'],
		],
		tip: 'The thresholds for freshness and drift come from the quality policy.',
		who: 'The business owner acts on alerts; a model developer proposes a retrain.',
		next: 'A retrain goes through validation and approval again before it replaces the live version.',
		terms: [
			[
				'psi',
				'PSI',
				'Population stability index: how far recent data has moved from the training data.',
			],
		],
	},
	governance: {
		title: 'Model passports',
		intro: 'Every version’s evidence: data, method, backtests, robustness, limitations and its approvals.',
		steps: [
			['Open a passport', 'The full evidence of one version.'],
			['Check the gates', 'Data quality, acceptance and approvals.'],
			['Deploy', 'Only an authorised version.'],
		],
		tip: 'An override of a failed criterion is recorded with its reason and never skips validation.',
		who: 'Administrators deploy; validators and approvers record their decisions here.',
		next: 'Deploy an authorised version, or roll back with a reason.',
	},
	runs: {
		title: 'Runs & MLflow',
		intro: 'The technical record: every training and forecast run, tracked in MLflow.',
		steps: [
			['Compare runs', 'Metrics and parameters side by side.'],
			['Open a run', 'Its inputs, artefacts and model.'],
			['Sync', 'Bring MLflow up to date with the registry.'],
		],
		tip: 'This is the specialist view; the steps on the left are the finance view of the same pipeline.',
		who: 'Model developers and validators.',
		next: 'Open a run’s model passport to decide on it.',
	},
	people: {
		title: 'People & audit',
		intro: 'Who holds which governance role, how models are approved, and everything that happened.',
		steps: [
			['Assign roles', 'Nobody grants a role to themselves.'],
			['Choose the approval mode', 'One administrator, or separate roles.'],
			['Read the audit', 'Every decision with who, when and why.'],
		],
		tip: 'Switching to administrator approval is refused while a version is in an approval flow.',
		who: 'Only an administrator assigns roles and changes the approval mode.',
		next: 'People with a role see their decisions under Approvals.',
	},
};

export function StudioRail({
	tab,
	go,
	roles = [],
	selected = null,
	refresh = 0,
}: {
	tab: string;
	go: (t: StudioTab) => void;
	/** the person's governance roles, shown at the foot of the rail */
	roles?: string[];
	/** the prediction the steps follow: each numbered step shows its state for it (API: specs/{id}/progress) */
	selected?: number | null;
	refresh?: number;
}) {
	const ref = useRef<HTMLElement>(null);
	// the steps appear once, in this rail (owner, 19 Nov 2026: no second row of the same stages above the content)
	const [prog, setProg] = useState<Progress | null>(null);
	useEffect(() => {
		if (!selected) return;
		let live = true;
		api<Progress>(`/api/predict/specs/${selected}/progress`)
			.then((d) => live && setProg(d))
			.catch(() => live && setProg(null));
		return () => {
			live = false;
		};
	}, [selected, refresh]);
	const p = selected && prog && prog.spec_id === selected ? prog : null;
	// on a phone the rail is a horizontal strip: keep the current step in view (the strip scrolls, never the page)
	useEffect(() => {
		const nav = ref.current;
		const on = nav?.querySelector<HTMLElement>('[aria-current="page"]');
		if (nav && on && nav.scrollWidth > nav.clientWidth)
			nav.scrollLeft +=
				on.getBoundingClientRect().left -
				nav.getBoundingClientRect().left -
				(nav.clientWidth - on.offsetWidth) / 2;
	}, [tab]);
	const inLab = LAB_STEPS.some((x) => x.tab === tab);
	const item = (s: Step) => {
		const st = s.n ? p?.steps.find((x) => x.tab === s.tab) : undefined;
		return (
			<button
				key={s.tab}
				type="button"
				className={`${tab === s.tab ? styles.railOn : styles.railItem} ${st ? styles[`rail_${st.state}`] : ''}`}
				aria-current={tab === s.tab ? 'page' : undefined}
				title={st?.detail ?? s.label}
				onClick={() => go(s.tab)}
			>
				<Icon name={s.icon} className={styles.railIcon} aria-hidden="true" />
				<span className={styles.railLabel}>{s.label}</span>
				{st?.state === 'done' ? (
					<span className={styles.railDone} aria-hidden="true">
						✓
					</span>
				) : (
					s.n && <span className={styles.railNum}>{s.n}</span>
				)}
				{st && (
					<span
						className={styles.srOnly}
					>{` (${st.state === 'todo' ? 'to do' : st.state})`}</span>
				)}
			</button>
		);
	};
	return (
		<nav ref={ref} className={styles.rail} aria-label="Forecast lifecycle">
			<p className={styles.railHead}>Workspace</p>
			<p className={styles.railTitle}>Forecast lifecycle</p>
			{STUDIO_STEPS.map(item)}
			<div className={styles.railLab}>
				{inLab ? (
					<>
						<p className={styles.railHead}>Advanced model lab</p>
						{LAB_STEPS.map(item)}
					</>
				) : (
					<button
						type="button"
						className={styles.railItem}
						title="Advanced model lab"
						onClick={() => go('governance')}
					>
						<Icon
							name={IconName.Exploration}
							className={styles.railIcon}
							aria-hidden="true"
						/>
						<span className={styles.railLabel}>Advanced model lab</span>
						<span className={styles.railNum} aria-hidden="true">
							›
						</span>
					</button>
				)}
				{roles.length > 0 && (
					<p className={styles.railFoot}>
						Signed in as {roles.map((r) => r.replace(/_/g, ' ')).join(' · ')}
					</p>
				)}
			</div>
		</nav>
	);
}

const HELP_PREF = 'ff.quickhelp';
const readHelpPref = () => {
	try {
		return localStorage.getItem(HELP_PREF) === 'closed';
	} catch {
		return false; // no storage: Quick Help stays open
	}
};
const onHelpPref = (cb: () => void) => {
	window.addEventListener('quickhelp:pref', cb);
	window.addEventListener('storage', cb);
	return () => {
		window.removeEventListener('quickhelp:pref', cb);
		window.removeEventListener('storage', cb);
	};
};
const keepHelpPref = (closed: boolean) => {
	try {
		if (closed) localStorage.setItem(HELP_PREF, 'closed');
		else localStorage.removeItem(HELP_PREF);
	} catch {
		/* no storage: nothing to remember */
	}
	window.dispatchEvent(new Event('quickhelp:pref'));
};

// the steps live in the rail only: Quick Help explains the current screen (owner, 19 Nov 2026)
export function QuickHelp({ tab }: { tab: StudioTab }) {
	const [open, setOpen] = useState(false);
	// closed on a desktop with × and reopened with ?; remembered in this browser only
	const shut = useSyncExternalStore(onHelpPref, readHelpPref, () => false);
	const [term, setTerm] = useState<string | null>(null);
	const h = HELP[tab];

	useEffect(() => {
		const on = (e: Event) => {
			const key = (e as CustomEvent<string>).detail;
			setTerm(key);
			setOpen(true);
			keepHelpPref(false);
			requestAnimationFrame(() => {
				// scroll the panel itself, never the page behind it
				const el = document.getElementById(`term-${key}`);
				const box = el?.closest('aside');
				if (!el || !box) return;
				const d = el.getBoundingClientRect().top - box.getBoundingClientRect().top;
				box.scrollTo({ top: box.scrollTop + d - 60, behavior: 'smooth' });
			});
		};
		window.addEventListener('quickhelp:term', on);
		return () => window.removeEventListener('quickhelp:term', on);
	}, []);
	return (
		<>
			<button
				type="button"
				className={styles.helpToggle}
				aria-expanded={open}
				aria-controls="quick-help"
				onClick={() => setOpen((o) => !o)}
			>
				{open ? 'Close help' : '? Quick help'}
			</button>
			{shut && (
				<button
					type="button"
					className={styles.helpReopen}
					aria-label="Open quick help"
					title="Quick help"
					onClick={() => keepHelpPref(false)}
				>
					?
				</button>
			)}
			<aside
				id="quick-help"
				className={open ? styles.helpOpen : shut ? styles.helpShut : styles.help}
				aria-label="Quick help"
			>
				<header className={styles.helpHead}>
					<h2 className={styles.helpTitle}>Quick help</h2>
					<button
						type="button"
						className={styles.helpClose}
						aria-label="Close quick help"
						onClick={() => keepHelpPref(true)}
					>
						×
					</button>
				</header>
				<p className={styles.helpFoot}>
					AI discovers and tests. People authorise production.
				</p>
				<section className={styles.guide} aria-label="On this screen">
					<p className={styles.eyebrow}>On this screen</p>
					<h3 className={styles.guideTitle}>{h.title}</h3>
					<p className={styles.guideIntro}>{h.intro}</p>
					<ol className={styles.guideSteps}>
						{h.steps.map(([t, d]) => (
							<li key={t}>
								<strong>{t}</strong>
								<span>{d}</span>
							</li>
						))}
					</ol>
					<dl className={styles.duty}>
						<div>
							<dt>Who decides</dt>
							<dd>{h.who}</dd>
						</div>
						<div>
							<dt>What happens next</dt>
							<dd>{h.next}</dd>
						</div>
					</dl>
					{h.terms && h.terms.length > 0 && (
						<dl className={styles.terms} aria-label="Definitions">
							{h.terms.map(([key, name, def]) => (
								<div
									key={key}
									id={`term-${key}`}
									className={term === key ? styles.termOn : styles.term}
								>
									<dt>{name}</dt>
									<dd>{def}</dd>
								</div>
							))}
						</dl>
					)}
					<p className={styles.tip}>
						<strong>Good to know</strong> {h.tip}
					</p>
				</section>
			</aside>
		</>
	);
}
