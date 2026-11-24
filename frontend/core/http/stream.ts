// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

/** Yields the decoded text of a streamed answer chunk by chunk, however the network split it. */
export async function* readTextChunks(response: Response): AsyncGenerator<string> {
	if (!response.body) return;
	const reader = response.body.getReader();
	const decoder = new TextDecoder();
	try {
		for (;;) {
			const { done, value } = await reader.read();
			if (done) break;
			yield decoder.decode(value, { stream: true });
		}
		const rest = decoder.decode();
		if (rest) yield rest;
	} finally {
		reader.releaseLock();
	}
}

/** Yields each complete line of a streamed answer (newline-delimited JSON, for one). A trailing partial line is yielded at the end. */
export async function* readLines(response: Response): AsyncGenerator<string> {
	let buffer = '';
	for await (const chunk of readTextChunks(response)) {
		buffer += chunk;
		const lines = buffer.split(/\r?\n/);
		buffer = lines.pop() ?? '';
		for (const line of lines) yield line;
	}
	if (buffer) yield buffer;
}

export type SseEvent = { event: string; data: string; id?: string };

/** Yields the server-sent events of a streamed answer: `event:` (default `message`), `data:` lines joined, `id:`. */
export async function* readSse(response: Response): AsyncGenerator<SseEvent> {
	let event = 'message';
	let id: string | undefined;
	let data: string[] = [];
	for await (const line of readLines(response)) {
		if (line === '') {
			if (data.length) yield { event, data: data.join('\n'), id };
			event = 'message';
			id = undefined;
			data = [];
		} else if (line.startsWith(':')) {
			continue;
		} else {
			const colon = line.indexOf(':');
			const field = colon === -1 ? line : line.slice(0, colon);
			const value = colon === -1 ? '' : line.slice(colon + 1).replace(/^ /, '');
			if (field === 'event') event = value;
			else if (field === 'data') data.push(value);
			else if (field === 'id') id = value;
		}
	}
	if (data.length) yield { event, data: data.join('\n'), id };
}
