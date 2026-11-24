// Where Microsoft and Google send the person back after signing in: the code is exchanged on the
// server (the state must belong to this signed-in person), then the person lands on Plugins again.
import { NextResponse } from 'next/server';
import { withPermission } from '@/auth/with-auth';
import { appOrigin, callBackend } from '@/app/api/plugins/backend';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ chat: ['use'] })(async (req, { user }) => {
	const q = new URL(req.url).searchParams;
	const back = new URL('/plugins', appOrigin(req));
	const state = q.get('state');
	if (!state) {
		back.searchParams.set('error', 'The provider sent no state');
		return NextResponse.redirect(back, 303);
	}
	const upstream = await callBackend(req, user, '/callback', {
		method: 'POST',
		body: JSON.stringify({
			state,
			code: q.get('code'),
			error: q.get('error'),
			error_description: q.get('error_description'),
		}),
	});
	let body: { plugin?: string; detail?: string } = {};
	try {
		body = (await upstream.json()) as typeof body;
	} catch {
		/* keep */
	}
	if (upstream.ok && body.plugin) back.searchParams.set('connected', body.plugin);
	else back.searchParams.set('error', body.detail ?? `The sign-in could not be completed (${upstream.status})`);
	return NextResponse.redirect(back, 303);
});
