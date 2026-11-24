
/* Server only (route handlers). The collab token: a short-lived HS256 token for exactly one page, verified by the collab server
   (collab/server.mjs) with the same key, derived from AUTH_SECRET (never the secret itself). */

import { createHash } from 'node:crypto';
import { SignJWT } from 'jose';

const ISSUER = 'ecl-narrator';
const AUDIENCE = 'ecl-collab';

function key(): Uint8Array {
	const secret = process.env.AUTH_SECRET;
	if (!secret) throw new Error('AUTH_SECRET is not set');
	return new Uint8Array(createHash('sha256').update(`ecl-narrator-collab|${secret}`).digest());
}

export function collabToken(p: { userId: string; name: string; pageId: number; canEdit: boolean }): Promise<string> {
	return new SignJWT({ page_id: p.pageId, name: p.name, can_edit: p.canEdit })
		.setProtectedHeader({ alg: 'HS256' })
		.setSubject(p.userId)
		.setIssuer(ISSUER)
		.setAudience(AUDIENCE)
		.setIssuedAt()
		.setExpirationTime('10m')
		.sign(key());
}

/** Where browsers reach the collab server: COLLAB_PUBLIC_URL, else this host on port 1234. */
export function collabUrl(req: Request): string {
	if (process.env.COLLAB_PUBLIC_URL) return process.env.COLLAB_PUBLIC_URL;
	const url = new URL(req.url);
	const host = (req.headers.get('host') ?? url.host).replace(/:\d+$/, '');
	return `${url.protocol === 'https:' ? 'wss' : 'ws'}://${host}:1234`;
}
