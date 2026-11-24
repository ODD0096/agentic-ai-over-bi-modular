// Roadmap spec 0.5 (review finding S10): demo sign-in is off by default and refused on a production build.
import { describe, expect, it } from 'vitest';
import { quickLoginEnabled } from './quickLogin';

describe('quickLoginEnabled', () => {
	it('is off by default', () => {
		expect(quickLoginEnabled({})).toBe(false);
		expect(quickLoginEnabled({ NODE_ENV: 'development' })).toBe(false);
	});
	it('is on when asked for, outside a production build', () => {
		expect(quickLoginEnabled({ QUICK_LOGIN: '1', NODE_ENV: 'development' })).toBe(true);
	});
	it('is refused on a production build unless that is said explicitly as well', () => {
		expect(quickLoginEnabled({ QUICK_LOGIN: '1', NODE_ENV: 'production' })).toBe(false);
		expect(quickLoginEnabled({ QUICK_LOGIN: '1', NODE_ENV: 'production', QUICK_LOGIN_PRODUCTION_BUILD: '1' })).toBe(true);
		expect(quickLoginEnabled({ NODE_ENV: 'production', QUICK_LOGIN_PRODUCTION_BUILD: '1' })).toBe(false);
	});
});
