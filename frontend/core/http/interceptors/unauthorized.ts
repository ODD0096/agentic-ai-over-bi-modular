// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { safeNext } from '@lib/safeNext';
import type { Interceptor } from '@core/http/types';

/** Pages a signed-out person is meant to see: an answer of 401 there is expected, not a reason to redirect. */
const PUBLIC_PREFIXES = ['/login', '/invite', '/oauth'];

const isPublicPath = (pathname: string) =>
	PUBLIC_PREFIXES.some((prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`));

export const redirectToLogin = () => {
	const { pathname, search } = window.location;
	if (isPublicPath(pathname)) return;
	const next = safeNext(`${pathname}${search}`, '/');
	// A full navigation on purpose, from outside React: it also drops every cached answer of the lost session, which
	// `router.push` would keep. The rule below targets in-component links.
	// eslint-disable-next-line @next/next/no-location-assign-relative-destination
	window.location.href = `/login?next=${encodeURIComponent(next)}`;
};

let handler: () => void = redirectToLogin;
let handled = false;

/** Replace what happens on a 401 (the session store clears the user here, Phase 3). Returns the previous handler. */
export const setUnauthorizedHandler = (next: () => void) => {
	const previous = handler;
	handler = next;
	return previous;
};

/** Lets the next 401 act again; for tests and for after a successful sign-in. */
export const resetUnauthorizedGuard = () => {
	handled = false;
};

/**
 * A 401 means the session is gone: send the person to sign in, once. Background refetches that fail together would
 * otherwise each trigger it. A 403 is a missing permission, not a lost session; it only reaches the caller as an
 * `ApiError` with code `forbidden`.
 */
export const unauthorizedInterceptor: Interceptor = {
	error: (error) => {
		if (error.status !== 401 || handled || typeof window === 'undefined') return;
		handled = true;
		handler();
	},
};
