// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { describe, expect, it, vi } from 'vitest';
import { consumeSseStream } from './chat.stream';

/** A response whose body arrives in the given pieces, however awkwardly they cut the text. */
const streamed = (...pieces: string[]) => {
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

const callbacks = () => ({
	onStep: vi.fn(),
	onSql: vi.fn(),
	onResult: vi.fn(),
	onCharts: vi.fn(),
	onError: vi.fn(),
	onDone: vi.fn(),
	onToolStep: vi.fn(),
	onTeam: vi.fn(),
});

const event = (value: object) => `data: ${JSON.stringify(value)}\n\n`;

describe('consumeSseStream', () => {
	it('dispatches each kind of event to its callback and ends on [DONE]', async () => {
		const cb = callbacks();
		await consumeSseStream(
			streamed(
				event({ type: 'step', step: 'plan' }),
				event({ type: 'sql', sql: 'select 1' }),
				event({ type: 'result', answer: 'ok' }),
				event({ type: 'charts' }),
				'data: [DONE]\n\n',
			),
			cb,
		);
		expect(cb.onStep).toHaveBeenCalledTimes(1);
		expect(cb.onSql).toHaveBeenCalledWith({ type: 'sql', sql: 'select 1' });
		expect(cb.onResult).toHaveBeenCalledTimes(1);
		expect(cb.onCharts).toHaveBeenCalledTimes(1);
		expect(cb.onDone).toHaveBeenCalledTimes(1);
		expect(cb.onError).not.toHaveBeenCalled();
	});

	it('reads an event that the network split across chunks, and one with no blank line after it', async () => {
		const cb = callbacks();
		await consumeSseStream(
			streamed(
				'data: {"type":"ste',
				'p","step":"a"}\ndata: {"type":"step","step":"b"}\n',
				'data: [DONE]\n',
			),
			cb,
		);
		expect(cb.onStep.mock.calls.map(([e]) => e.step)).toEqual(['a', 'b']);
		expect(cb.onDone).toHaveBeenCalled();
	});

	it('routes a tool step to the team when an agent made it, else to the tool-step callback', async () => {
		const cb = callbacks();
		await consumeSseStream(
			streamed(
				event({ type: 'tool_step', agent: 'analyst' }),
				event({ type: 'tool_step' }),
				event({ type: 'agent_plan' }),
				'data: [DONE]\n',
			),
			cb,
		);
		expect(cb.onTeam).toHaveBeenCalledTimes(2);
		expect(cb.onToolStep).toHaveBeenCalledTimes(1);
	});

	it('skips lines that are not events and malformed ones', async () => {
		const cb = callbacks();
		await consumeSseStream(
			streamed(
				': keep-alive\n',
				'event: x\n',
				'data: {not json\n',
				event({ type: 'step', step: 'ok' }),
				'data: [DONE]\n',
			),
			cb,
		);
		expect(cb.onStep).toHaveBeenCalledTimes(1);
		expect(cb.onError).not.toHaveBeenCalled();
	});

	it('reports an error event and ends the read there, as the previous reader did (onDone still fires)', async () => {
		const cb = callbacks();
		await consumeSseStream(
			streamed(
				event({ type: 'error', message: 'boom' }),
				event({ type: 'step', step: 'late' }),
			),
			cb,
		);
		expect(cb.onError).toHaveBeenCalledWith({ type: 'error', message: 'boom' });
		expect(cb.onStep).not.toHaveBeenCalled();
		expect(cb.onDone).toHaveBeenCalledTimes(1);
	});

	it('reports a connection that closed before the run finished, rather than leaving the UI loading', async () => {
		const cb = callbacks();
		await consumeSseStream(streamed(event({ type: 'step', step: 'a' })), cb);
		expect(cb.onError).toHaveBeenCalledWith({
			type: 'error',
			message: 'Connection closed before the agent finished.',
		});
		expect(cb.onDone).not.toHaveBeenCalled();
	});
});
