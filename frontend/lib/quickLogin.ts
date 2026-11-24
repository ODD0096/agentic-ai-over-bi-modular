/**
 * Whether the password-less demo sign-in (app/api/dev-login) is on (review of 11 Nov 2026, S10; roadmap spec 0.5).
 *
 * Off by default. On with QUICK_LOGIN=1; on a production build (NODE_ENV=production) it also needs
 * QUICK_LOGIN_PRODUCTION_BUILD=1, which the local Docker demo sets because it runs a production build. Nothing the
 * client sends (such as the Host header) is consulted.
 */
export function quickLoginEnabled(env: Record<string, string | undefined> = process.env): boolean {
	if (env.QUICK_LOGIN !== '1') return false;
	return env.NODE_ENV !== 'production' || env.QUICK_LOGIN_PRODUCTION_BUILD === '1';
}
