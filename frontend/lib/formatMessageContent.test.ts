import { describe, expect, it } from 'vitest';
import { MessageType, formatAndModifyContent } from './formatMessageContent';

describe('formatAndModifyContent', () => {
	it('reads Markdown **bold** as bold, with no stars left over', () => {
		const out = formatAndModifyContent('Total capex is **USD 540.6m** for 2026');
		expect(out).toEqual([
			{ type: MessageType.TEXT, text: 'Total capex is ' },
			{ type: MessageType.BOLD, text: 'USD 540.6m' },
			{ type: MessageType.TEXT, text: ' for 2026' },
		]);
	});

	it('keeps Slack *bold* as it was', () => {
		expect(formatAndModifyContent('a *b* c')[1]).toEqual({ type: MessageType.BOLD, text: 'b' });
	});
});
