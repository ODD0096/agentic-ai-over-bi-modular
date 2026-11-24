// The checks a forwarded SSO token must pass (review of 11 Nov 2026, S8; roadmap spec 0.5). Kept free of the
// database so it can be tested on its own (auth/bearer-claims.test.ts); auth/bearer.ts supplies the provider's keys.
import { jwtVerify, type JWTPayload, type JWTVerifyGetKey } from 'jose';

export type BearerPrincipal = {
	/** OIDC subject claim (stable per-user id from the IdP). */
	subject: string;
	/** Present only when the identity provider says it is verified. */
	email?: string;
	name?: string;
};

export type BearerRefusal = 'no-audience-configured' | 'invalid' | 'no-subject' | 'unverified-email';

/**
 * The audiences this app accepts tokens for: SSO_BEARER_AUDIENCES, comma-separated (the client ids or API
 * identifiers the identity provider puts in `aud`). Unset or empty: no bearer token is accepted at all, because a
 * token minted for another application at the same provider would otherwise sign in here as its user.
 */
export const bearerAudiences = (): string[] =>
	(process.env.SSO_BEARER_AUDIENCES ?? '')
		.split(',')
		.map((s) => s.trim())
		.filter(Boolean);

/**
 * Verify signature, issuer, expiry and audience; then require a subject, and a verified email whenever the token
 * carries one (`email_verified: true`): an address the provider has not verified must not match an account here.
 */
export async function verifyBearerToken(
	token: string,
	keys: JWTVerifyGetKey | CryptoKey | Uint8Array,
	issuer: string,
	audiences: string[],
): Promise<{ principal: BearerPrincipal } | { refused: BearerRefusal; detail?: string }> {
	if (audiences.length === 0) return { refused: 'no-audience-configured' };
	let payload: JWTPayload;
	try {
		({ payload } = await jwtVerify(token, keys as JWTVerifyGetKey, { issuer, audience: audiences }));
	} catch (err) {
		return { refused: 'invalid', detail: err instanceof Error ? err.message : String(err) };
	}
	if (!payload.sub) return { refused: 'no-subject' };
	const email = typeof payload.email === 'string' ? payload.email : undefined;
	const verified = payload.email_verified === true || payload.email_verified === 'true';
	if (email && !verified) return { refused: 'unverified-email' };
	return {
		principal: {
			subject: payload.sub,
			email,
			name: typeof payload.name === 'string' ? payload.name : undefined,
		},
	};
}
