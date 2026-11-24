/* Admin → Governance: the six destinations and their page-level tabs (Governance master spec, sections 2 and 4).
   This is the page frame only (PROMPT 01): each tab names the screens and APIs that already exist and links to them,
   and says plainly what is not built yet. No figure, status or health value is shown here: those need the read-only
   aggregators of PROMPT 02-07, and until then every such value is NOT_VERIFIED. Configuration stays in AI Studio,
   Predictions, Work, Data and People & Identity; Governance only deep-links to it. */

export type GovLink = { href: string; label: string; what: string };
export type GovTab = {
	key: string;
	label: string;
	/** existing screens that already cover (part of) this tab */
	links: GovLink[];
	/** what the spec asks for here that is not built yet */
	notBuilt?: string;
	/** the tab renders an existing screen in place (AI refresh) */
	embed?: 'ai-refresh';
};
export type GovSection = {
	slug: string;
	title: string;
	sub: string;
	tabs: GovTab[];
};

export const GOV_SECTIONS: GovSection[] = [
	{
		slug: 'ai-agents',
		title: 'AI & Agent Governance',
		sub: 'What the AI is allowed to do and which version it runs. Agents, tools, skills and prompts are edited in AI Studio; here they are overseen.',
		tabs: [
			{
				key: 'controls',
				label: 'Agent & Tool Controls',
				links: [
					{
						href: '/admin/ai-governance',
						label: 'AI governance hub',
						what: 'Inventory with owner, risk and human step; per-agent and global kill switches; the run log',
					},
					{
						href: '/admin/agents',
						label: 'Agent Store',
						what: 'Registered agents, their team, runtime and 30-day runs (AI Studio)',
					},
					{
						href: '/admin/tools',
						label: 'Tools',
						what: 'Which tools exist and whether they are switched on (AI Studio)',
					},
					{
						href: '/admin/skills',
						label: 'Skills',
						what: 'Skills and their review decisions (AI Studio)',
					},
				],
				notBuilt:
					'The effective-policy view per agent (declared, deployed, allowed and denied tools with deny reasons) and the policy simulation are not built yet.',
			},
			{
				key: 'reviews',
				label: 'Prompt & Release Reviews',
				links: [
					{
						href: '/admin/prompts',
						label: 'Prompts',
						what: 'Prompt revisions: test, review, activate and roll back (AI Studio)',
					},
				],
				notBuilt:
					'The prompt release gate (baseline against candidate per category) and a governance list of revisions awaiting review are not built yet.',
			},
			{ key: 'ai-refresh', label: 'AI Refresh', links: [], embed: 'ai-refresh' },
		],
	},
	{
		slug: 'models',
		title: 'Model Governance',
		sub: 'Approval, risk, drift and backtesting of prediction models. Predictions are built in Predictions; their governance screens already exist and are linked here.',
		tabs: [
			{
				key: 'register',
				label: 'Model Register',
				links: [
					{
						href: '/settings/predictive/governance?tab=runs',
						label: 'Runs & registry',
						what: 'Model versions, their runs and the registry',
					},
				],
			},
			{
				key: 'approvals',
				label: 'Approvals',
				links: [
					{
						href: '/settings/predictive/governance?tab=governance',
						label: 'Governance',
						what: 'Approval lifecycle, quality policy and risk checks',
					},
				],
			},
			{
				key: 'risk',
				label: 'Risk & Drift',
				links: [
					{
						href: '/settings/predictive/governance?tab=monitoring',
						label: 'Monitoring',
						what: 'Production monitoring and drift of approved models',
					},
				],
			},
			{
				key: 'backtesting',
				label: 'Backtesting',
				links: [
					{
						href: '/settings/predictive/governance?tab=runs',
						label: 'Runs & registry',
						what: 'Backtest runs recorded with each model version',
					},
				],
				notBuilt:
					'A dedicated validation and backtesting view across all models is not built yet.',
			},
		],
	},
	{
		slug: 'quality',
		title: 'Quality & Evaluations',
		sub: 'Which tests exist, what they cover and what the last run proved. The test engine stays where it is; this page points to it.',
		tabs: [
			{
				key: 'suites',
				label: 'Test Suites',
				links: [
					{
						href: '/tests',
						label: 'Tests',
						what: 'Ground-truth tests for chat, tiles and KPIs; skill tests; user criteria',
					},
				],
			},
			{
				key: 'cases',
				label: 'Cases',
				links: [
					{
						href: '/tests',
						label: 'Tests → Cases',
						what: 'The test cases and their expected answers',
					},
				],
			},
			{
				key: 'results',
				label: 'Results',
				links: [
					{ href: '/tests', label: 'Tests', what: 'The results of each run, per case' },
				],
			},
			{
				key: 'gates',
				label: 'Release Gates',
				links: [],
				notBuilt:
					'Release gates (which suites must pass before a prompt, skill or model is activated) are not built yet.',
			},
		],
	},
	{
		slug: 'monitoring',
		title: 'Monitoring & Observability',
		sub: 'What ran, how long it took, what it cost and what failed. Tracing across services is not integrated yet; what exists is linked.',
		tabs: [
			{
				key: 'executions',
				label: 'Executions',
				links: [
					{
						href: '/admin/agents',
						label: 'Agent Store',
						what: 'Agent runs over 30 days, per agent (AI Studio)',
					},
					{
						href: '/admin/work-monitor',
						label: 'Work monitor',
						what: 'Work processes and their running steps',
					},
					{
						href: '/admin/governance/ai-agents?tab=ai-refresh',
						label: 'AI Refresh',
						what: 'Every refresh run, its duration, what it wrote and its errors',
					},
				],
			},
			{
				key: 'traces',
				label: 'Traces',
				links: [],
				notBuilt:
					'Traces are not built yet: OpenTelemetry is not integrated, so no trace is shown and none is implied.',
			},
			{
				key: 'cost',
				label: 'Cost & Budgets',
				links: [],
				notBuilt:
					'A cost and budget view is not built yet. The per-organisation AI budget exists in the API but has no governance screen.',
			},
			{
				key: 'reliability',
				label: 'Reliability',
				links: [
					{
						href: '/admin/data-operations',
						label: 'Sources and pipelines',
						what: 'Data sources and their pipelines (Data)',
					},
					{
						href: '/settings/predictive/governance?tab=monitoring',
						label: 'Prediction monitoring',
						what: 'Production health of approved models',
					},
				],
				notBuilt:
					'A combined reliability view (error rates, retries, stale leases) is not built yet.',
			},
		],
	},
	{
		slug: 'audit',
		title: 'Audit & Controls',
		sub: 'Who changed what, under which policy, with which proof. The audit records stay where they are written; this page brings you to them.',
		tabs: [
			{
				key: 'trail',
				label: 'Audit Trail',
				links: [
					{
						href: '/admin/people',
						label: 'People → audit',
						what: 'The organisation’s admin audit: who changed access, functions and settings',
					},
					{
						href: '/settings/predictive/governance?tab=people',
						label: 'Prediction people & audit',
						what: 'Who approved, published or rolled back a model',
					},
				],
				notBuilt: 'A single federated audit trail across these sources is not built yet.',
			},
			{
				key: 'policies',
				label: 'Policies & SoD',
				links: [
					{
						href: '/admin/work-policies',
						label: 'Work policies',
						what: 'Approval policies of the work processes (Work)',
					},
					{
						href: '/admin/work-roles',
						label: 'Work roles',
						what: 'Who holds which role in a process (Work)',
					},
				],
			},
			{
				key: 'evidence',
				label: 'Evidence',
				links: [],
				notBuilt:
					'Evidence and verification receipts are not built yet: without an executed test or deploy receipt every item is NOT_VERIFIED.',
			},
			{
				key: 'exceptions',
				label: 'Exceptions',
				links: [],
				notBuilt: 'An exceptions and incidents register is not built yet.',
			},
		],
	},
];

export const govSection = (slug: string) => GOV_SECTIONS.find((s) => s.slug === slug);
