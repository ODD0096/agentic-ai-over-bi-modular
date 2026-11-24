/** One plain sentence for a request that failed (error round, 20 Nov 2026): never "Request failed (500)". A refusal
 *  the API explains (its `detail`) is shown as written; a server error or a lost connection says what to do. */
export function failText(status: number, detail?: unknown): string {
	if (typeof detail === 'string' && detail.trim()) return detail;
	if (status === 401 || status === 403)
		return 'You do not have access to this. Ask an administrator.';
	if (status === 404) return 'This could not be found. It may have been removed.';
	if (status >= 500 || status === 0)
		return 'The service is not answering right now. Try again in a moment.';
	return 'This did not work. Try again.';
}

/** The sentence to show for a caught error: an error the API explained keeps its words; a lost connection or a
 *  browser-level failure ("Failed to fetch", "Load failed", a TypeError) reads as the service not answering, never as
 *  the raw exception (group 4 of the screen review, 22 Nov 2026). */
export function plainError(e: unknown): string {
	const msg = e instanceof Error ? e.message : typeof e === 'string' ? e : '';
	if (
		!msg ||
		e instanceof TypeError ||
		/failed to fetch|load failed|networkerror|network request failed|aborted|unexpected token|is not valid json/i.test(
			msg,
		)
	)
		return failText(0);
	return msg;
}
