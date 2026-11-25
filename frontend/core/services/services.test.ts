// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { describe, expect, it, vi } from 'vitest';
import { createHttpClient } from '@core/http/client';
import { createAdminFeedbackService } from '@core/services/adminFeedback/adminFeedback.service';
import { createConnectionService } from '@core/services/connections/connections.service';
import { createOwnerService } from '@core/services/owners/owners.service';
import { createTagService } from '@core/services/tags/tags.service';
import { createZoneService } from '@core/services/zones/zones.service';

const json = (body: unknown, status = 200) =>
	new Response(JSON.stringify(body), {
		status,
		headers: { 'Content-Type': 'application/json' },
	});

const setup = (respond: () => Response = () => json({ data: [], count: 0 })) => {
	const fetch = vi.fn<(url: string, init: RequestInit) => Promise<Response>>(async () =>
		respond(),
	);
	const http = createHttpClient({ baseUrl: '/api', fetch });
	const call = (index = 0) => ({
		url: fetch.mock.calls[index][0],
		init: fetch.mock.calls[index][1],
	});
	return { http, call, fetch };
};

describe('tag service', () => {
	it('lists with the search, the authors flag and the page window, and leaves out what says nothing', async () => {
		const { http, call } = setup();
		const tags = createTagService(http);
		await tags.list();
		await tags.list({ query: 'pii', authors: true, skip: 20, limit: 10 });
		expect(call(0).url).toBe('/api/tags');
		const url = new URL(call(1).url, 'http://x');
		expect(url.pathname).toBe('/api/tags');
		expect(url.searchParams.get('query')).toBe('pii');
		expect(url.searchParams.get('skip')).toBe('20');
		expect(url.searchParams.get('limit')).toBe('10');
		expect([...url.searchParams.keys()]).toHaveLength(4);
	});

	it('reads, creates, renames and deletes on the tag routes', async () => {
		const { http, call } = setup();
		const tags = createTagService(http);
		await tags.get('t1');
		await tags.create({ name: 'a' });
		await tags.update('t1', { name: 'b' });
		await tags.delete('t1');
		expect(call(0).url).toMatch(/^\/api\/tags\/t1\?/);
		expect([1, 2, 3].map((i) => [call(i).init.method, call(i).url])).toEqual([
			['POST', '/api/tags'],
			['PATCH', '/api/tags/t1'],
			['DELETE', '/api/tags/t1'],
		]);
		expect(call(2).init.body).toBe('{"name":"b"}');
	});

	it('attaches and detaches an object on the target routes', async () => {
		const { http, call } = setup();
		const tags = createTagService(http);
		await tags.attach('t1', { type: 'term' as never, id: 'x' });
		await tags.detach('t1', 'term' as never, 'x');
		expect([call(0).init.method, call(0).url]).toEqual(['POST', '/api/tags/t1/targets']);
		expect([call(1).init.method, call(1).url]).toEqual([
			'DELETE',
			'/api/tags/t1/targets/term/x',
		]);
	});

	it('throws the backend message instead of returning it, so a caller cannot ignore a failure', async () => {
		const { http } = setup(() => json({ detail: 'A tag with this name already exists' }, 409));
		await expect(createTagService(http).create({ name: 'dup' })).rejects.toMatchObject({
			status: 409,
			message: 'A tag with this name already exists',
		});
	});
});

describe('zone service', () => {
	it('sends the account with the read, and the admin as a query on the status change', async () => {
		const { http, call } = setup();
		const zones = createZoneService(http);
		await zones.list('u 1');
		await zones.setEnabled('z1', false, 'admin&1');
		expect(call(0).url).toBe('/api/zones?uid=u+1');
		expect(call(1).url).toBe('/api/zones/z1/status?admin_uid=admin%261');
		expect(call(1).init.method).toBe('PATCH');
		expect(call(1).init.body).toBe('{"enabled":false}');
	});
});

describe('owner service', () => {
	it('lists users and groups', async () => {
		const { http, call } = setup();
		await createOwnerService(http).list();
		expect(call().url).toBe('/api/owners');
	});
});

describe('connection service', () => {
	it('wraps the connection in the body the route expects and encodes the name in the path', async () => {
		const { http, call } = setup(() => json({ data: {} }));
		const connections = createConnectionService(http);
		const input = { database: 'my db/1', type: 'postgres' } as never;
		await connections.create(input);
		await connections.update('my db/1', input);
		await connections.delete('my db/1');
		expect(call(0).init.body).toBe(JSON.stringify({ connection: input }));
		expect(call(1).url).toBe('/api/connections/my%20db%2F1');
		expect(call(1).init.method).toBe('PUT');
		expect(call(2).init.method).toBe('DELETE');
	});

	it('returns the schemas of a successful test, and says what it was replacing', async () => {
		const { http, call } = setup(() => json({ success: true, schemas: ['public'] }));
		const result = await createConnectionService(http).test({ database: 'd' } as never, 'old');
		expect(result).toEqual({ success: true, schemas: ['public'] });
		expect(JSON.parse(String(call().init.body))).toMatchObject({ replacing: 'old' });
	});

	it('treats a 200 that is not a success as a failed test, as the old wrapper did', async () => {
		const { http } = setup(() => json({ success: false }));
		await expect(
			createConnectionService(http).test({ database: 'd' } as never),
		).rejects.toMatchObject({
			message: 'Connection test failed.',
		});
	});
});

describe('admin feedback service', () => {
	it('preserves filters and sends triage to the encoded message route', async () => {
		const { http, call } = setup(() => json({ items: [] }));
		const service = createAdminFeedbackService(http);
		await expect(service.list('')).resolves.toEqual([]);
		await service.list('down');
		await service.triage('message/1', 'wrong', 'Incorrect figure');
		expect(call(0).url).toBe('/api/packs/admin/feedback');
		expect(call(0).init.cache).toBe('no-store');
		expect(call(1).url).toBe('/api/packs/admin/feedback?thumb=down');
		expect(call(2).url).toBe('/api/packs/admin/ai-hub/feedback/message%2F1');
		expect(call(2).init.method).toBe('PUT');
		expect(JSON.parse(String(call(2).init.body))).toEqual({
			status: 'wrong',
			note: 'Incorrect figure',
		});
	});
});
