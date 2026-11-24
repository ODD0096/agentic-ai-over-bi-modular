// Roadmap spec 0.5 (review finding S8): a token with a foreign audience, or an unverified email, is refused.
import { describe, expect, it } from 'vitest';
import { generateKeyPair, SignJWT } from 'jose';
import { verifyBearerToken } from './bearer-claims';

const ISSUER = 'https://idp.example/';

async function setup() {
	const { publicKey, privateKey } = await generateKeyPair('RS256');
	const sign = (claims: Record<string, unknown>, aud: string | string[] = 'frontier-finance') =>
		new SignJWT(claims)
			.setProtectedHeader({ alg: 'RS256' })
			.setIssuer(ISSUER)
			.setAudience(aud)
			.setSubject('user-1')
			.setExpirationTime('5m')
			.sign(privateKey);
	return { publicKey, sign };
}

describe('verifyBearerToken', () => {
	it('accepts a token for an allowed audience with a verified email', async () => {
		const { publicKey, sign } = await setup();
		const token = await sign({ email: 'a@bank.example', email_verified: true });
		const out = await verifyBearerToken(token, publicKey, ISSUER, ['frontier-finance']);
		expect(out).toEqual({ principal: { subject: 'user-1', email: 'a@bank.example', name: undefined } });
	});

	it('refuses a token minted for another application', async () => {
		const { publicKey, sign } = await setup();
		const token = await sign({ email: 'a@bank.example', email_verified: true }, 'another-app');
		const out = await verifyBearerToken(token, publicKey, ISSUER, ['frontier-finance']);
		expect(out).toMatchObject({ refused: 'invalid' });
	});

	it('refuses every token when no audience is configured', async () => {
		const { publicKey, sign } = await setup();
		const token = await sign({ email: 'a@bank.example', email_verified: true });
		expect(await verifyBearerToken(token, publicKey, ISSUER, [])).toEqual({ refused: 'no-audience-configured' });
	});

	it('refuses an email the provider has not verified', async () => {
		const { publicKey, sign } = await setup();
		for (const claims of [{ email: 'a@bank.example' }, { email: 'a@bank.example', email_verified: false }]) {
			const out = await verifyBearerToken(await sign(claims), publicKey, ISSUER, ['frontier-finance']);
			expect(out).toEqual({ refused: 'unverified-email' });
		}
	});

	it('accepts a token without an email (matched by its subject)', async () => {
		const { publicKey, sign } = await setup();
		const out = await verifyBearerToken(await sign({}), publicKey, ISSUER, ['frontier-finance']);
		expect(out).toEqual({ principal: { subject: 'user-1', email: undefined, name: undefined } });
	});
});
