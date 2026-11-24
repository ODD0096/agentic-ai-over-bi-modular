import { test, expect, type APIResponse } from '@playwright/test';
import { mkdirSync, readFileSync, writeFileSync, existsSync } from 'node:fs';

/* BFF contract guard for the frontend refactor (docs/frontend-refactor/README.md, "What must not change"): the GET
   endpoints under app/api the UI relies on keep their status and JSON *shape* (keys and value types, never values).

   First run, or CONTRACT_UPDATE=1:  writes results/api-contract.json
   Later runs:                       compares against it (the recorded copy is docs/frontend-refactor/api-contract.json; copy it to results/ before a comparison run) */

const ENDPOINTS = [
	'/api/health', '/api/tags', '/api/zones', '/api/owners', '/api/connections', '/api/groups', '/api/rules',
	'/api/acronyms', '/api/conversations', '/api/datasources/dbs', '/api/datasources/documents', '/api/organisation/invitations',
	'/api/analytics', '/api/metrics', '/api/processes', '/api/projects',
];

type Shape = string | Shape[] | { [key: string]: Shape };

export const shapeOf = (value: unknown, depth = 0): Shape => {
	if (value === null) return 'null';
	if (Array.isArray(value)) return value.length === 0 || depth > 4 ? [] : [shapeOf(value[0], depth + 1)];
	if (typeof value === 'object') {
		if (depth > 4) return 'object';
		return Object.fromEntries(
			Object.entries(value as Record<string, unknown>)
				.sort(([a], [b]) => a.localeCompare(b))
				.map(([k, v]) => [k, shapeOf(v, depth + 1)]),
		);
	}
	return typeof value;
};

const FILE = 'results/api-contract.json';
const snapshot = async (res: APIResponse) => {
	const type = res.headers()['content-type'] ?? '';
	return { status: res.status(), shape: type.includes('json') ? shapeOf(await res.json().catch(() => null)) : type.split(';')[0] };
};

test('GET endpoints keep their status and JSON shape', async ({ request }) => {
	const current: Record<string, unknown> = {};
	for (const path of ENDPOINTS) current[path] = await snapshot(await request.get(path));

	mkdirSync('results', { recursive: true });
	if (!existsSync(FILE) || process.env.CONTRACT_UPDATE === '1') {
		writeFileSync(FILE, JSON.stringify(current, null, 2));
		test.info().annotations.push({ type: 'contract', description: `recorded ${FILE}` });
		return;
	}
	const recorded = JSON.parse(readFileSync(FILE, 'utf8')) as Record<string, unknown>;
	for (const path of ENDPOINTS) expect(current[path], path).toEqual(recorded[path]);
});
