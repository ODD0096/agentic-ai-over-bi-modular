/* The Admin sidebar: ten top-level groups and, under Governance, exactly six destinations (Governance master spec,
   section 2). Sub-sections are page-level tabs, never a third sidebar level. Every old URL still works: a moved screen
   either stays where it was (and lights up its new group through `also`) or redirects; the route map is in
   docs/architecture/admin-navigation.md. Pure data, so the unit test can read it without a browser. */

export type AdminNavItem = {
	href: string;
	label: string;
	icon: string;
	exact?: boolean;
	/** other paths that open this item (a moved screen, a page-level tab's old URL) */
	also?: string[];
};
/** A top-level group: one item is a plain link; more open and close (two levels, never three). */
export type AdminNavGroup = { key: string; title: string; icon: string; items: AdminNavItem[] };

export function adminNavGroups(
	connectionsEnvManaged: boolean,
	legacyFpa: boolean,
	platformAdmin = false,
): AdminNavGroup[] {
	return [
		{
			key: 'overview',
			title: 'Overview',
			icon: 'pulse',
			items: [{ href: '/admin', label: 'Overview', icon: 'pulse', exact: true }],
		},
		{
			key: 'modules',
			title: 'Modules',
			icon: 'box',
			items: [
				{ href: '/admin/modules', label: 'Modules', icon: 'box' },
				// the deprecated Budgeting & FP&A settings screen, only while the legacy experience is on
				...(legacyFpa
					? [{ href: '/admin/fpa', label: 'FP&A settings', icon: 'chart' }]
					: []),
				{ href: '/admin/dashboards', label: 'Dashboards and access', icon: 'grid' },
				{ href: '/admin/widgets', label: 'Widgets', icon: 'chart' },
				// the Morning brief is a setting of the AI Cockpit (a page-level tab there)
				{
					href: '/admin/cockpit',
					label: 'AI Cockpit',
					icon: 'pulse',
					also: ['/admin/morning-brief'],
				},
			],
		},
		{
			key: 'people',
			title: 'People & Identity',
			icon: 'people',
			items: [
				{ href: '/admin/people', label: 'People', icon: 'people' },
				// every organisation's accounts: the platform operator only; an organisation's administrator invites and
				// removes their own people on People (screen audit 20 Nov 2026)
				...(platformAdmin
					? [{ href: '/settings/users', label: 'All accounts (platform)', icon: 'key' }]
					: []),
				{ href: '/settings/sso', label: 'Single sign-on', icon: 'shield' },
			],
		},
		{
			key: 'studio',
			title: 'AI Studio',
			icon: 'spark',
			items: [
				{ href: '/admin/agents', label: 'Agent Store', icon: 'spark' },
				{ href: '/admin/tools', label: 'Tools', icon: 'tool' },
				{ href: '/admin/skills', label: 'Skills', icon: 'book' },
				{ href: '/admin/prompts', label: 'Prompts', icon: 'doc' },
				{ href: '/settings/agent-settings', label: 'Assistant', icon: 'spark' },
			],
		},
		{
			key: 'work',
			title: 'Work',
			icon: 'grid',
			items: [
				{ href: '/admin/processes', label: 'Processes', icon: 'grid' },
				{ href: '/admin/work-roles', label: 'Work roles', icon: 'people' },
				{ href: '/admin/work-policies', label: 'Work policies', icon: 'shield' },
				{ href: '/admin/work-monitor', label: 'Work monitor', icon: 'pulse' },
			],
		},
		{
			key: 'predictions',
			title: 'Predictions',
			icon: 'chart',
			// one destination: the prediction studio, where "New prediction" is an action on the page, not a row
			items: [
				{ href: '/settings/predictive', label: 'Predictions', icon: 'chart', exact: true },
			],
		},
		{
			key: 'data',
			title: 'Data',
			icon: 'db',
			items: [
				{ href: '/admin/data-operations', label: 'Sources and pipelines', icon: 'db' },
				{ href: '/admin/data-flow', label: 'Data & AI Flow Explorer', icon: 'pulse' },
				{ href: '/admin/data-feed', label: 'Daily data feed', icon: 'pulse' },
				{ href: '/admin/metrics', label: 'Metrics', icon: 'chart' },
				...(connectionsEnvManaged
					? []
					: [{ href: '/settings/connections', label: 'Connections', icon: 'db' }]),
				{ href: '/settings/zones', label: 'Zones', icon: 'box' },
				{ href: '/settings/tags', label: 'Tags', icon: 'box' },
				{ href: '/settings/rules', label: 'Rules', icon: 'box' },
				{ href: '/settings/pii', label: 'Sensitive data', icon: 'shield' },
				{ href: '/settings/semantic-input', label: 'Semantic input', icon: 'db' },
				{
					href: '/settings/semantic-compilation',
					label: 'Semantic compilation',
					icon: 'db',
				},
			],
		},
		{
			key: 'governance',
			title: 'Governance',
			icon: 'shield',
			items: [
				{
					href: '/admin/governance',
					label: 'Governance Overview',
					icon: 'shield',
					exact: true,
				},
				{
					href: '/admin/governance/ai-agents',
					label: 'AI & Agent Governance',
					icon: 'spark',
					also: ['/admin/ai-refresh', '/admin/ai-governance'],
				},
				{
					href: '/admin/governance/models',
					label: 'Model Governance',
					icon: 'chart',
					also: ['/settings/predictive/governance'],
				},
				{ href: '/admin/governance/quality', label: 'Quality & Evaluations', icon: 'book' },
				{
					href: '/admin/governance/monitoring',
					label: 'Monitoring & Observability',
					icon: 'pulse',
				},
				{ href: '/admin/governance/audit', label: 'Audit & Controls', icon: 'key' },
			],
		},
		{
			key: 'adoption',
			title: 'Adoption & Feedback',
			icon: 'chat',
			items: [{ href: '/admin/feedback', label: 'Adoption & Feedback', icon: 'chat' }],
		},
		{
			key: 'platform',
			title: 'Platform Settings',
			icon: 'tool',
			items: [
				{ href: '/admin/brand', label: 'Brand', icon: 'spark' },
				{ href: '/admin/design-system', label: 'Design system', icon: 'grid' },
				{ href: '/settings/import-export', label: 'Import and export', icon: 'box' },
			],
		},
	];
}

const under = (pathname: string, href: string) =>
	pathname === href || pathname.startsWith(`${href}/`);

/** Is this item the page on screen? */
export const adminNavItemOn = (pathname: string, i: AdminNavItem) =>
	(i.exact ? pathname === i.href : under(pathname, i.href)) ||
	(i.also ?? []).some((a) => under(pathname, a));

/** The group of the page on screen (the one that is open by default). */
export const adminNavActiveGroup = (groups: AdminNavGroup[], pathname: string) =>
	groups.find((g) => g.items.some((i) => adminNavItemOn(pathname, i)))?.key;
