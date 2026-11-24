// Plugin actions: connect (sign in with the provider), disconnect, and the admin's app registration.
import { NextResponse } from 'next/server';
import { withPermission } from '@/auth/with-auth';
import { appOrigin, callBackend, isAdmin, relay } from '@/app/api/plugins/backend';

export const dynamic = 'force-dynamic';

type Ctx = { params: Promise<{ path: string[] }> };

const segments = async (ctx: Ctx) => (await ctx.params).path.map((p) => encodeURIComponent(p));

// GET /api/plugins/{plugin}/connect → off to the provider's sign-in page
export const GET = withPermission<Ctx>({ chat: ['use'] })(async (req, ctx) => {
	const parts = await segments(ctx);
	if (parts.length !== 2 || parts[1] !== 'connect') return NextResponse.json({ error: 'Not found' }, { status: 404 });
	const upstream = await callBackend(req, ctx.user, `/${parts[0]}/connect`);
	const back = new URL('/plugins', appOrigin(req));
	if (!upstream.ok) {
		let detail = `Could not start the sign-in (${upstream.status})`;
		try {
			const body = (await upstream.json()) as { detail?: string };
			detail = body.detail ?? detail;
		} catch {
			/* keep */
		}
		back.searchParams.set('error', detail);
		return NextResponse.redirect(back, 303);
	}
	const { url } = (await upstream.json()) as { url: string };
	return NextResponse.redirect(url, 302);
});

// PUT /api/plugins/apps/{provider} — the organisation's app registration (administrators only)
export const PUT = withPermission<Ctx>({ chat: ['use'] })(async (req, ctx) => {
	const parts = await segments(ctx);
	if (parts.length !== 2 || parts[0] !== 'apps') return NextResponse.json({ error: 'Not found' }, { status: 404 });
	if (!isAdmin(ctx.user)) return NextResponse.json({ detail: 'Only an administrator can set up an app registration' }, { status: 403 });
	return relay(await callBackend(req, ctx.user, `/apps/${parts[1]}`, { method: 'PUT', body: await req.text() }));
});

// DELETE /api/plugins/apps/{provider} (administrators) or /api/plugins/{plugin}/connection (the person's own)
export const DELETE = withPermission<Ctx>({ chat: ['use'] })(async (req, ctx) => {
	const parts = await segments(ctx);
	if (parts.length !== 2) return NextResponse.json({ error: 'Not found' }, { status: 404 });
	if (parts[0] === 'apps') {
		if (!isAdmin(ctx.user)) return NextResponse.json({ detail: 'Only an administrator can remove an app registration' }, { status: 403 });
		return relay(await callBackend(req, ctx.user, `/apps/${parts[1]}`, { method: 'DELETE' }));
	}
	if (parts[1] !== 'connection') return NextResponse.json({ error: 'Not found' }, { status: 404 });
	return relay(await callBackend(req, ctx.user, `/${parts[0]}/connection`, { method: 'DELETE' }));
});
