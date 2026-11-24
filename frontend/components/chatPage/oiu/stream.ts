import type { OIUWidget } from './frame';

/** Events of the Open Intelligent UI stream: parts while the model writes, then the checked widget. */
export type OIUEvent =
	| { t: 'start'; visualization: string }
	| { t: 'part'; name: keyof OIUWidget; d: string }
	| { t: 'partEnd'; name: keyof OIUWidget }
	| { t: 'retry'; attempt: number; errors: string[] }
	| { t: 'done'; widget: OIUWidget; attempts: number; seconds: number }
	| { t: 'error'; message: string };

export async function streamOIU(
	body: { question: string; message_id: string; rows: Record<string, unknown>[]; lang: 'en' | 'ar' },
	on: (e: OIUEvent) => void,
	signal?: AbortSignal,
): Promise<void> {
	const res = await fetch('/api/oiu/stream', {
		method: 'POST',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify(body),
		signal,
	});
	if (!res.ok || !res.body) {
		on({ t: 'error', message: `The widget could not be written (${res.status})` });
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
			if (!line) continue;
			try {
				on(JSON.parse(line) as OIUEvent);
			} catch {
				/* a malformed line is skipped */
			}
		}
	}
}
