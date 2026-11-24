// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { Suspense, useEffect, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { safeNext } from '@lib/safeNext';
import { Button } from '@/common/Button';
import { Size, ButtonTheme } from '@/enums/button';
import { SkeletonBlock } from '@/common/Skeleton';
import { authService, type SsoProvider } from '@core/services/auth';
import { useSession } from '@/auth/auth-client';
import { resumeAuthorizeFromApp } from '@/auth/oauth-loopback';
import { SkeletonVariant } from '@/enums/skeleton';
import { FrontierLogo } from '@components/brand/FrontierLogo';
import { Role } from '@core/migration/access';

const inputClass = 'ff-login-input';

const LoginLoading = () => (
	<div
		className="w-full max-w-sm space-y-4 py-6"
		role="status"
		aria-label="Loading sign-in options"
	>
		<SkeletonBlock variant={SkeletonVariant.RECTANGLE} className="h-10 w-full" />
		<SkeletonBlock variant={SkeletonVariant.RECTANGLE} className="h-10 w-full" />
		<SkeletonBlock className="mx-auto h-3 w-1/3" />
	</div>
);

// An MCP client sends a user here to sign in, by way of an authorize request
// that arrived without a session (see the `mcp` plugin's `loginPage` in
// auth/auth.ts). Its OAuth parameters come along on the query string, and
// signing in has to hand the user back to the authorize endpoint with them —
// otherwise the browser lands on /chat and the client that started the flow
// waits for a code that will never come.
const AUTHORIZE_PATH = '/api/auth/oauth2/authorize';

const resumeAuthorize = (params: URLSearchParams): string | null =>
	params.has('client_id') && params.get('response_type') === 'code'
		? `${AUTHORIZE_PATH}?${params.toString()}`
		: null;

const LoginForm = () => {
	const params = useSearchParams();
	// no destination asked for: home, which sends an administrator to the admin console and everyone else to their
	// dashboards. Only a path inside this app is followed (safeNext); every use below reads this one value.
	const next = safeNext(params.get('next') || resumeAuthorize(params));

	// The authorize endpoint is a route handler, not a page. Resume it with a
	// same-origin fetch so a loopback redirect_uri stays on Frontier Finance's thank-you
	// page instead of Chrome following localhost:8787.
	const goTo = async (destination: string) => {
		// an administrator always starts in the admin console (an OAuth authorize resume excepted)
		if (
			!destination.startsWith('/api/') &&
			!destination.startsWith('/admin') &&
			!destination.startsWith('/settings')
		) {
			const session = await fetch('/api/auth/get-session', { cache: 'no-store' })
				.then((r) => (r.ok ? r.json() : null))
				.catch(() => null);
			if (session?.user?.role === Role.Admin) destination = '/admin';
		}
		if (destination.startsWith('/api/')) {
			void resumeAuthorizeFromApp(destination);
			return;
		}
		// A full navigation, not router.push: the root layout draws the app's frame (admin console or nav rail) only
		// when it runs with a session, and a client navigation keeps the login page's frame.
		window.location.assign(destination);
	};

	const [email, setEmail] = useState('');
	const [password, setPassword] = useState('');
	const [error, setError] = useState<string | null>(null);
	const [submitting, setSubmitting] = useState(false);
	const [providers, setProviders] = useState<SsoProvider[]>([]);
	const [providersLoaded, setProvidersLoaded] = useState(false);
	// When SSO is configured, SSO is the only option shown by default. This
	// toggles the email/password fallback ("backdoor") so the local bootstrap
	// admin can still sign in if the SSO provider is unreachable.
	const [showPasswordLogin, setShowPasswordLogin] = useState(false);

	// Authoritative session check (validates the cookie server-side and clears
	// it if invalid). Used to send an already-authenticated user to their
	// destination — the middleware no longer bounces cookie-bearing requests off
	// /login, since a stale cookie there would loop against requireUser().
	const { data: session, isPending: sessionPending } = useSession();

	useEffect(() => {
		authService
			.listProviders()
			.then(setProviders)
			.finally(() => setProvidersLoaded(true));
	}, []);

	useEffect(() => {
		if (!session) return;
		if (next.startsWith('/api/')) {
			void resumeAuthorizeFromApp(next);
			return;
		}
		// a full navigation, for the same reason as goTo
		window.location.replace(next);
	}, [session, next]);

	const ssoEnabled = providers.length > 0;

	// quick sign-in for local demos (the server lists the demo accounts and signs in; no password reaches the page)
	const [quick, setQuick] = useState<
		{ key: string; label: string; email: string; company: string; role: string }[]
	>([]);
	const [quickKey, setQuickKey] = useState('');
	// collapsed under a quiet link below the form: the email and password come first (audit L1). The server answers
	// 404 outside a local demo (QUICK_LOGIN, and on a production build QUICK_LOGIN_PRODUCTION_BUILD), so on a real
	// deployment the list is empty and the link is not drawn at all.
	const [quickOpen, setQuickOpen] = useState(false);
	// first the company, then the role in it
	const [company, setCompany] = useState('');
	const companies = [...new Set(quick.map((a) => a.company))];
	useEffect(() => {
		fetch('/api/dev-login', { cache: 'no-store' })
			.then((r) =>
				r.ok
					? (r.json() as Promise<{
							accounts: {
								key: string;
								label: string;
								email: string;
								company: string;
								role: string;
							}[];
						}>)
					: { accounts: [] },
			)
			.then((d) => setQuick(d.accounts))
			.catch(() => setQuick([]));
	}, []);
	const quickSignIn = async (key: string) => {
		if (!key) return;
		setSubmitting(true);
		setError(null);
		const res = await fetch('/api/dev-login', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ key }),
		});
		if (!res.ok) {
			setError('Quick sign-in did not work; sign in with email and password.');
			setSubmitting(false);
			return;
		}
		void goTo(next);
	};
	const quickPanel =
		quick.length > 0 ? (
			<div className="flex flex-col items-center gap-2">
				<button
					type="button"
					className="ff-login-hint min-h-[44px] cursor-pointer bg-transparent px-2 underline-offset-4 hover:underline focus-visible:underline"
					aria-expanded={quickOpen}
					aria-controls="quick-signin"
					onClick={() => setQuickOpen((o) => !o)}
				>
					Demo sign-in
				</button>
				{quickOpen ? (
					<div id="quick-signin" className="ff-quick-login w-full">
						<p className="ff-login-hint">Pick a company, then a person.</p>
						<div>
							<select
								id="quick-company"
								aria-label="Company"
								value={company}
								disabled={submitting}
								onChange={(e) => {
									setCompany(e.target.value);
									setQuickKey('');
								}}
							>
								<option value="">Choose a company…</option>
								{companies.map((c) => (
									<option key={c} value={c}>
										{c}
									</option>
								))}
							</select>
						</div>
						<div>
							<select
								id="quick-login"
								aria-label="Role"
								value={quickKey}
								disabled={submitting || !company}
								onChange={(e) => {
									setQuickKey(e.target.value);
									void quickSignIn(e.target.value);
								}}
							>
								<option value="">
									{company ? 'Choose a person…' : 'Choose a company first'}
								</option>
								{quick
									.filter((a) => a.company === company)
									.map((a) => (
										<option key={a.key} value={a.key}>
											{a.role}
										</option>
									))}
							</select>
						</div>
					</div>
				) : null}
			</div>
		) : null;

	const handleSubmit = async (event: React.FormEvent) => {
		event.preventDefault();
		setSubmitting(true);
		setError(null);
		const result = await authService.signInWithPassword(email, password);
		if (result.error) {
			setError(result.error.message ?? 'Invalid email or password.');
			setSubmitting(false);
			return;
		}
		void goTo(next);
	};

	const handleSso = (providerId: string) => {
		authService.signInWithProvider(providerId, next);
	};

	// The password "backdoor" — reachable via /login?password (or the link
	// below) so the local admin can still sign in if SSO is down.
	const passwordMode = showPasswordLogin || params.has('password');

	// Avoid flashing the form before we know whether SSO is configured, and while
	// an already-authenticated user is being redirected to their destination.
	if (!providersLoaded || sessionPending || session) {
		return <LoginLoading />;
	}

	// SSO configured: show a "Sign in with SSO" button (no auto-login) so the
	// user explicitly starts the flow, plus the password backdoor for the local
	// bootstrap admin.
	if (ssoEnabled && !passwordMode) {
		return (
			<div className="flex w-full max-w-sm flex-col gap-4">
				{providers.map((provider) => (
					<Button
						theme={ButtonTheme.Primary}
						size={Size.REGULAR}
						key={provider.provider_id}
						type="button"
						onClick={() => handleSso(provider.provider_id)}
					>
						Sign in with SSO
					</Button>
				))}
				<Button
					theme={ButtonTheme.Minimal}
					size={Size.SMALL}
					type="button"
					onClick={() => {
						setError(null);
						setShowPasswordLogin(true);
					}}
				>
					Sign in with password
				</Button>
				{quickPanel}
			</div>
		);
	}

	// No SSO configured, or the admin chose the password fallback.
	return (
		<form onSubmit={handleSubmit} className="flex w-full max-w-sm flex-col gap-4">
			<div className="flex flex-col gap-1.5">
				<label htmlFor="email" className="ff-login-label">
					Email
				</label>
				<input
					id="email"
					type="email"
					autoComplete="email"
					required
					value={email}
					onChange={(event) => setEmail(event.target.value)}
					className={inputClass}
				/>
			</div>
			<div className="flex flex-col gap-1.5">
				<label htmlFor="password" className="ff-login-label">
					Password
				</label>
				<input
					id="password"
					type="password"
					autoComplete="current-password"
					required
					value={password}
					onChange={(event) => setPassword(event.target.value)}
					className={inputClass}
				/>
			</div>

			{error ? <p className="ff-login-error">{error}</p> : null}

			<button type="submit" className="ff-login-submit" disabled={submitting}>
				{submitting ? 'Signing in…' : 'Sign in'}
			</button>

			{ssoEnabled ? (
				<Button
					theme={ButtonTheme.Minimal}
					size={Size.SMALL}
					type="button"
					onClick={() => {
						setError(null);
						setShowPasswordLogin(false);
					}}
				>
					Back to SSO
				</Button>
			) : null}
			{quickPanel}
		</form>
	);
};

const LoginPage = () => (
	<div className="ff-login">
		<div className="ff-login-card">
			<FrontierLogo size={50} />
			<div className="ff-login-head">
				<h1>Welcome back</h1>
				<p>Sign in to your organisation&apos;s workspace.</p>
			</div>
			<Suspense fallback={<LoginLoading />}>
				<LoginForm />
			</Suspense>
		</div>
		<p className="ff-login-foot">Every figure traced to its source.</p>
	</div>
);

export default LoginPage;
