/** Read the OpenUI NDJSON stream: chunks while the model writes, then done (checked + stored) or error. */
/** A remembered preference the page followed (Memory): shown under the answer. */
export type AppliedMemory = { scope: 'personal' | 'business'; id: number; note: string };

export type StreamEvent =
	| { t: 'chunk'; d: string }
	| { t: 'retry'; attempt: number; errors: string[] }
	| { t: 'done'; source: string; record?: unknown; attempts: number; seconds: number; applied?: AppliedMemory[]; pending?: unknown; version?: unknown }
	| { t: 'error'; message: string };

export async function streamOpenUI(body: unknown, on: (e: StreamEvent) => void, signal?: AbortSignal): Promise<void> {
	const res = await fetch('/api/openui/stream', {
		method: 'POST',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify(body),
		signal,
	});
	if (!res.ok || !res.body) {
		on({ t: 'error', message: `The page could not be composed (${res.status})` });
		return;
	}
	const reader = res.body.getReader();
	const dec = new TextDecoder();
	let buf = '';
	for (;;) {
		const { value, done } = await reader.read();
		if (done) break;
		buf += dec.decode(value, { stream: true });
		let i: number;
		while ((i = buf.indexOf('\n')) >= 0) {
			const line = buf.slice(0, i).trim();
			buf = buf.slice(i + 1);
			if (line) {
				try {
					on(JSON.parse(line) as StreamEvent);
				} catch {
					/* ignore a malformed line */
				}
			}
		}
	}
}
