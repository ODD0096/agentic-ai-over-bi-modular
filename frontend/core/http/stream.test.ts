// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { describe, expect, it } from 'vitest';
import { readLines, readSse } from './stream';

/** A response whose body arrives in the given pieces, however awkwardly they cut the text. */
const chunked = (...pieces: string[]) => {
	const encoder = new TextEncoder();
	return new Response(
		new ReadableStream({
			start(controller) {
				for (const piece of pieces) controller.enqueue(encoder.encode(piece));
				controller.close();
			},
		}),
	);
};

const collect = async <T>(source: AsyncGenerator<T>) => {
	const out: T[] = [];
	for await (const item of source) out.push(item);
	return out;
};

describe('readLines', () => {
	it('joins a line that the network split and yields the last partial line', async () => {
		const lines = await collect(readLines(chunked('{"a":', '1}\n{"b"', ':2}\r\nrest')));
		expect(lines).toEqual(['{"a":1}', '{"b":2}', 'rest']);
	});
});

describe('readSse', () => {
	it('reads events with their name, joined data lines and id, skipping comments', async () => {
		const events = await collect(
			readSse(
				chunked(
					': keep-alive\nevent: token\ndata: hel',
					'lo\ndata: world\nid: 7\n\ndata: bye\n\n',
				),
			),
		);
		expect(events).toEqual([
			{ event: 'token', data: 'hello\nworld', id: '7' },
			{ event: 'message', data: 'bye', id: undefined },
		]);
	});

	it('yields an event the stream ended in the middle of', async () => {
		expect(await collect(readSse(chunked('data: last')))).toEqual([
			{ event: 'message', data: 'last', id: undefined },
		]);
	});
});
