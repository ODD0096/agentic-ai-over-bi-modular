/**
 * Where to send a person after signing in: a path inside this app, or `fallback`.
 *
 * Accepted only when it starts with a single `/`. Refused: `//host` and `/\host` (browsers read both as another
 * site), any scheme (`javascript:`, `https:`), and control characters or backslashes anywhere, which browsers
 * strip or fold into `//` (review of 11 Nov 2026, S2; roadmap spec 0.2).
 */
export function safeNext(raw: string | null | undefined, fallback = '/'): string {
	if (!raw) return fallback;
	if (!raw.startsWith('/') || raw.startsWith('//') || raw.startsWith('/\\')) return fallback;
	if (/[\u0000-\u001f\u007f\\]/.test(raw)) return fallback;
	return raw;
}
