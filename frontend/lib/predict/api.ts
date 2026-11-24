// Small fetch helpers for the Predictive Intelligence screens: errors come back as the API's own message.
export async function api<T>(url: string, init?: { method?: string; body?: unknown }): Promise<T> {
	const res = await fetch(url, {
		method: init?.method ?? 'GET',
		cache: 'no-store',
		headers: init?.body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
		body: init?.body !== undefined ? JSON.stringify(init.body) : undefined,
	});
	if (!res.ok) {
		let msg = `Request failed (${res.status})`;
		try {
			const b = await res.json();
			msg = typeof b.detail === 'string' ? b.detail : (b.error ?? msg);
		} catch {
			/* keep */
		}
		throw new Error(msg);
	}
	return res.json() as Promise<T>;
}
