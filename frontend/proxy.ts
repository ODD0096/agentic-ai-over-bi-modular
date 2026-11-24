// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { NextResponse } from 'next/server';
import type { NextRequest } from 'next/server';
import { getSessionCookie } from 'better-auth/cookies';

// Pages reachable without a session. Everything else requires authentication.
// `/.well-known` carries the OAuth discovery document an MCP client reads
// before it can sign anyone in, so gating it would deadlock login. `/oauth`
// is the consent and callback-handoff UI for MCP sign-in, same class as /login.
// `/oiu-frame` is the empty host page of an answer widget's sandboxed frame: it holds no data and carries its own
// policy (app/oiu-frame/route.ts).
const FRAME_PATH = '/oiu-frame';
const PUBLIC_PATHS = ['/login', '/invite', '/.well-known', '/oauth', FRAME_PATH];

const isPublicPath = (pathname: string): boolean =>
	PUBLIC_PATHS.some((path) => pathname === path || pathname.startsWith(`${path}/`));

/**
 * Optimistic, cookie-only auth gate (no DB call). Redirects unauthenticated
 * users to /login and authenticated users away from the auth pages. Role-based
 * gating of admin areas (e.g. /settings/*) happens in those layouts/pages via
 * requireAdmin(), since the role is not present in the session cookie.
 */
const LOCAL_HOSTS = new Set(['localhost', '127.0.0.1', '[::1]', '::1']);
const isLocalHost = (host: string): boolean => LOCAL_HOSTS.has(host) || host.endsWith('.localhost');

/** The host the browser asked for, without its port. In the container the server's own name is not it (the app
    listens on 0.0.0.0); the Host header only decides headers sent back to that same browser. */
const requestHost = (request: NextRequest): string =>
	(request.headers.get('host') ?? request.nextUrl.host).replace(/:\d+$/, '');

/** Where browsers reach the collaboration server (as lib/canvas/token.ts tells them): its origin for connect-src. */
function collabSource(request: NextRequest): string {
	const configured = process.env.COLLAB_PUBLIC_URL;
	if (configured) {
		try {
			const u = new URL(configured);
			return `${u.protocol}//${u.host}`;
		} catch {
			/* fall through to this host */
		}
	}
	return `${request.nextUrl.protocol === 'https:' ? 'wss' : 'ws'}://${requestHost(request)}:1234`;
}

/**
 * The pages' content security policy (review of 11 Nov 2026, S9; roadmap spec 0.2): scripts only from this app
 * and with this request's nonce (Next puts it on its own scripts), no plugins, no framing by other sites.
 * Styles keep 'unsafe-inline' because server-rendered style attributes cannot carry a nonce. Answer widgets run
 * in /oiu-frame, which has its own policy.
 */
function contentSecurityPolicy(nonce: string, request: NextRequest): string {
	const dev = process.env.NODE_ENV === 'development';
	return [
		"default-src 'self'",
		`script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${dev ? " 'unsafe-eval'" : ''}`,
		"style-src 'self' 'unsafe-inline'",
		"img-src 'self' data: blob:",
		"font-src 'self' data:",
		`connect-src 'self' ${collabSource(request)}${dev ? ' ws: wss:' : ''}`,
		"media-src 'self' data: blob:",
		"worker-src 'self' blob:",
		// Admin → Data operations embeds Dagster's own UI, relayed by this app under /dagster
		"frame-src 'self'",
		"object-src 'none'",
		"base-uri 'self'",
		"frame-ancestors 'none'",
		'report-uri /api/csp-report',
	].join('; ');
}

/** HSTS on every response that is not served from this machine. */
function withTransportSecurity(response: NextResponse, request: NextRequest): NextResponse {
	if (!isLocalHost(requestHost(request))) {
		response.headers.set('Strict-Transport-Security', 'max-age=31536000; includeSubDomains');
	}
	return response;
}

const withPathname = (
	request: NextRequest,
	{ page = false }: { page?: boolean } = {},
): NextResponse => {
	const requestHeaders = new Headers(request.headers);
	requestHeaders.set('x-auto-ontology-pathname', request.nextUrl.pathname);
	let csp: string | null = null;
	if (page) {
		const nonce = Buffer.from(crypto.randomUUID()).toString('base64');
		csp = contentSecurityPolicy(nonce, request);
		// Next reads the nonce from the request's policy and puts it on the scripts it renders
		requestHeaders.set('x-nonce', nonce);
		requestHeaders.set('Content-Security-Policy', csp);
	}
	const response = NextResponse.next({ request: { headers: requestHeaders } });
	if (csp) {
		response.headers.set('Content-Security-Policy', csp);
		response.headers.set('X-Frame-Options', 'DENY');
	}
	return withTransportSecurity(response, request);
};

function guardPage(request: NextRequest): NextResponse {
	const { pathname, search } = request.nextUrl;
	const hasSession = getSessionCookie(request) != null;
	const isPublic = isPublicPath(pathname);

	if (!hasSession && !isPublic) {
		const loginUrl = new URL('/login', request.url);
		loginUrl.searchParams.set('next', `${pathname}${search}`);
		return withTransportSecurity(NextResponse.redirect(loginUrl), request);
	}

	// NOTE: we deliberately do NOT bounce a cookie-bearing request off /login
	// here. getSessionCookie() only checks presence, not validity — a stale or
	// rotated-secret cookie looks "logged in" to the middleware but is rejected
	// by the authoritative requireUser() on protected pages. Bouncing it to
	// /chat would ping-pong forever (/login → /chat → requireUser → /login).
	// Redirecting an already-authenticated user off /login is instead handled
	// authoritatively on the login page via useSession() (which validates and
	// clears an invalid cookie).

	// the widget frame's host page sends its own policy and may be framed by this app
	return withPathname(request, { page: pathname !== FRAME_PATH });
}

export function proxy(request: NextRequest) {
	const { pathname } = request.nextUrl;

	// API routes pass straight through: every route handler enforces its own
	// access via withPublic / withPermission (see auth/with-auth.ts), which is
	// the single source of truth. Pages are still gated below, because a route
	// handler cannot redirect the way the middleware can.
	if (pathname.startsWith('/api/')) {
		return withPathname(request);
	}

	// Dagster's own UI, relayed by app/dagster (platform administrators): signed in, but without the app's page
	// policy, which would block Dagster's scripts
	if (pathname === '/dagster' || pathname.startsWith('/dagster/')) {
		if (getSessionCookie(request) == null) {
			const loginUrl = new URL('/login', request.url);
			loginUrl.searchParams.set('next', pathname);
			return withTransportSecurity(NextResponse.redirect(loginUrl), request);
		}
		return withPathname(request);
	}

	return guardPage(request);
}

export const config = {
	// Run on all pages (for the auth gate), excluding Next internals and static
	// assets.
	matcher: ['/((?!_next/static|_next/image|favicon.svg|.*\\.svg$).*)'],
};
