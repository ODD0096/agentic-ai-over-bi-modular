import { describe, expect, it } from 'vitest';
import type { Catalog } from '@/components/packs/tiles';
import { resolveNavigation } from './navigation';

const catalog: Catalog = {
	asof: '2026-10-31',
	default_period: 'ytd',
	periods: [
		{ label: 'Month', value: 'mom' },
		{ label: 'YTD', value: 'ytd' },
	],
	filters: [
		{
			id: 'entity',
			label: 'Entity',
			all_label: 'All entities',
			options: [
				{ label: 'Upstream', value: 'UP' },
				{ label: 'Midstream', value: 'MID' },
			],
		},
	],
	dashboards: [
		{ id: 'fpa-performance', title: 'Performance & Variance', layout: 'cockpit' },
		{ id: 'fpa-forecast', title: 'Forecast & Predictive' },
		{ id: 'fpa-scenarios', title: 'Scenario Planning', filter_ids: [], fixed_period: true },
	],
};

function resolve(text: string, path = '/home') {
	return resolveNavigation(
		text,
		catalog,
		[{ id: 42, title: 'My Portfolio' }],
		new URL(path, 'https://platform.test'),
		[{ id: 'ws1', name: 'October Review' }],
	);
}

describe('Jarvis navigation', () => {
	it('uses catalog values for the requested dashboard, period and entity', () => {
		expect(resolve('Show October 2026 performance for Upstream')).toMatchObject({
			kind: 'open',
			href: '/dashboards/fpa-performance?entity=UP&period=mom',
		});
	});
	it('retains the current entity when changing periods', () => {
		expect(
			resolve('Show YTD', '/dashboards/fpa-performance?entity=UP&period=mom'),
		).toMatchObject({
			kind: 'open',
			href: '/dashboards/fpa-performance?entity=UP&period=ytd',
		});
	});
	it('carries compatible scope on request and flags unsupported controls', () => {
		const from = '/dashboards/fpa-performance?entity=UP&period=ytd';
		expect(resolve('Open forecast dashboard with the same scope', from)).toMatchObject({
			kind: 'open',
			href: '/dashboards/fpa-forecast?entity=UP&period=ytd',
		});
		expect(resolve('Open scenario planning with the same scope', from)).toMatchObject({
			kind: 'clarify',
		});
	});
	it.each([
		['Show September performance for Upstream'],
		['Show October 2025 performance'],
		['Show scenario planning for Upstream'],
		['Open performance and submit for approval'],
		['Show Treasury dashboard'],
		['https://example.test/reports'],
	])('leaves the current view intact for %s', (text) => {
		expect(resolve(text).kind).toBe('clarify');
	});
	it('resolves accessible custom dashboards and named workspaces', () => {
		expect(resolve('Open my portfolio dashboard')).toMatchObject({
			kind: 'open',
			href: '/dashboards/mine/42',
		});
		expect(resolve('Open the October Review workspace')).toMatchObject({
			kind: 'open',
			href: '/projects/ws1',
		});
	});
	it('asks for clarification when two views have the same name', () => {
		expect(
			resolveNavigation(
				'Open Performance & Variance',
				catalog,
				[{ id: 4, title: 'Performance & Variance' }],
				new URL('https://platform.test/home'),
			).kind,
		).toBe('clarify');
	});
});
