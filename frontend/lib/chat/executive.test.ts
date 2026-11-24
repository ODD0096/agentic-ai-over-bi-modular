import { describe, expect, it } from 'vitest';
import { splitExecutive, summaryParts } from './executive';

const chart = '```chart\n{"type": "line", "title": "Upstream production", "x": {"key": "m"}, "series": [], "data": []}\n```';

describe('the executive answer', () => {
	it('puts the final chart under the summary and leads with the first sentence', () => {
		const answer = `Executive summary: Production rose 9.94 kboe/d to 430.37 in Oct 2026. The forecast runs to 438.75.\n\n${chart}\n\n## Full explanation\nDetail.`;
		const split = splitExecutive(answer)!;
		const parts = summaryParts(split.summary);
		expect(parts.headline).toBe('Production rose 9.94 kboe/d to 430.37 in Oct 2026.');
		expect(parts.rest).toBe('The forecast runs to 438.75.');
		expect(parts.charts).toEqual([chart]);
		expect(split.full).toBe('Detail.');
	});

	it('keeps a one-sentence summary whole', () => {
		expect(summaryParts('Group EBITDA fell 27.0 USD m.')).toEqual({ headline: 'Group EBITDA fell 27.0 USD m.', rest: '', charts: [] });
	});
});
