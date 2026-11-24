import { describe, expect, it } from 'vitest';
import { adminNavActiveGroup, adminNavGroups, adminNavItemOn } from './adminNav';
import { GOV_SECTIONS } from './governance/sections';

const groups = adminNavGroups(false, false);
const hrefs = groups.flatMap((g) => g.items.map((i) => i.href));

describe('the Admin navigation (Governance master spec, section 2)', () => {
	it('has the ten top-level groups in order', () => {
		expect(groups.map((g) => g.title)).toEqual([
			'Overview',
			'Modules',
			'People & Identity',
			'AI Studio',
			'Work',
			'Predictions',
			'Data',
			'Governance',
			'Adoption & Feedback',
			'Platform Settings',
		]);
	});

	it('expands Governance to exactly six destinations', () => {
		const gov = groups.find((g) => g.key === 'governance');
		expect(gov?.items.map((i) => i.label)).toEqual([
			'Governance Overview',
			'AI & Agent Governance',
			'Model Governance',
			'Quality & Evaluations',
			'Monitoring & Observability',
			'Audit & Controls',
		]);
		// every destination after the overview is a section page with tabs
		expect(gov?.items.slice(1).map((i) => i.href.split('/').pop())).toEqual(
			GOV_SECTIONS.map((s) => s.slug),
		);
	});

	it('has no sidebar row for AI refresh, Morning brief or a new prediction', () => {
		expect(hrefs).not.toContain('/admin/ai-refresh');
		expect(hrefs).not.toContain('/admin/morning-brief');
		expect(groups.flatMap((g) => g.items.map((i) => i.label))).not.toContain('New predictions');
	});

	it('keeps Agents, Tools, Skills and Prompts in AI Studio only', () => {
		const studio = groups.find((g) => g.key === 'studio')!.items.map((i) => i.href);
		for (const h of ['/admin/agents', '/admin/tools', '/admin/skills', '/admin/prompts']) {
			expect(studio).toContain(h);
			expect(hrefs.filter((x) => x === h)).toHaveLength(1);
		}
	});

	it('still reaches every screen the old sidebar reached (accounts: platform operator)', () => {
		const old = [
			'/admin',
			'/admin/modules',
			'/admin/people',
			'/admin/dashboards',
			'/admin/widgets',
			'/admin/cockpit',
			'/admin/feedback',
			'/admin/brand',
			'/admin/design-system',
			'/admin/data-feed',
			'/admin/agents',
			'/admin/tools',
			'/admin/skills',
			'/admin/prompts',
			'/admin/processes',
			'/admin/work-roles',
			'/admin/work-policies',
			'/admin/work-monitor',
			'/settings/predictive',
			'/admin/data-operations',
			'/admin/data-flow',
			'/admin/metrics',
			'/settings/connections',
			'/settings/zones',
			'/settings/tags',
			'/settings/rules',
			'/settings/pii',
			'/settings/semantic-input',
			'/settings/semantic-compilation',
			'/settings/users',
			'/settings/sso',
			'/settings/agent-settings',
			'/settings/import-export',
		];
		// all accounts (/settings/users) are the platform operator's; an organisation administrator manages People
		const every = adminNavGroups(false, false, true).flatMap((g) => g.items.map((i) => i.href));
		for (const h of old) expect(every).toContain(h);
	});

	it('opens the group of a moved screen on its old URL', () => {
		expect(adminNavActiveGroup(groups, '/admin/ai-refresh')).toBe('governance');
		expect(adminNavActiveGroup(groups, '/settings/predictive/governance')).toBe('governance');
		expect(adminNavActiveGroup(groups, '/admin/morning-brief')).toBe('modules');
		expect(adminNavActiveGroup(groups, '/settings/predictive')).toBe('predictions');
		expect(adminNavActiveGroup(groups, '/admin/governance/models')).toBe('governance');
		expect(adminNavActiveGroup(groups, '/admin/processes/12')).toBe('work');
	});

	it('marks one item as the page on screen', () => {
		const on = (p: string) =>
			groups
				.flatMap((g) => g.items)
				.filter((i) => adminNavItemOn(p, i))
				.map((i) => i.label);
		expect(on('/admin')).toEqual(['Overview']);
		expect(on('/admin/governance')).toEqual(['Governance Overview']);
		expect(on('/admin/governance/ai-agents')).toEqual(['AI & Agent Governance']);
		expect(on('/settings/predictive/governance')).toEqual(['Model Governance']);
	});

	it('hides Connections when they are managed by the environment', () => {
		const env = adminNavGroups(true, false).flatMap((g) => g.items.map((i) => i.href));
		expect(env).not.toContain('/settings/connections');
	});
});
