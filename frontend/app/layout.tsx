// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { CallNotch } from '@components/voice/CallNotch';
import { PageTransition } from '@components/common/PageTransition';
import { PopupMotion } from '@components/common/PopupMotion';
import type { Metadata } from 'next';
import { cookies, headers } from 'next/headers';
import { Geist, Geist_Mono, IBM_Plex_Sans_Arabic, Inter_Tight } from 'next/font/google';
import { TooltipProvider } from '@nvidia/foundations-react-core';
import {
	HydrationBoundary,
	QueryClient,
	defaultShouldDehydrateQuery,
	dehydrate,
	type DehydratedState,
} from '@tanstack/react-query';
import { AdminShell } from '@components/admin/AdminShell';
import { readConnectionsEnvSource } from '@lib/server/connections';
import { NavRail } from '@/common/NavRail';
import { AppTopBar } from '@/common/AppTopBar';
import { BreadcrumbProvider } from '@/contexts/BreadcrumbContext';
import { QueryProvider } from '@core/query/QueryProvider';
import { PreferencesProvider } from '@core/store';
import { NextIntlClientProvider } from 'next-intl';
import { ArabicLayer } from '@components/i18n/ArabicLayer';
import { CurrencyLayer } from '@components/i18n/CurrencyLayer';
import { getCurrentSession } from '@/auth/auth-guards';
import { getTenant } from '@lib/tenant/server';
import { TenantProvider } from '@lib/tenant/context';
import { Role } from '@core/migration/access';
import { isPlatformAdmin } from '@/auth/platform-admin';
import './globals.css';

/** The organisation's palette for <html>: data-palette, and for its own palette the colour variables. */
const brandOf = (b: { palette?: string; tokens?: Record<string, string> } | undefined) => {
	const palette = b?.palette ?? 'linear';
	if (palette !== 'custom' || !b?.tokens) return { palette, style: undefined };
	const t = b.tokens;
	const hex = (v?: string) => (v && /^#[0-9a-fA-F]{6}$/.test(v) ? v : undefined);
	return {
		palette,
		style: {
			'--ff-accent': hex(t.accent),
			'--ff-accent-deep': hex(t.accent_deep),
			'--ff-accent-hi': hex(t.accent_hi),
			'--ff-accent-pale': hex(t.accent_pale),
			'--ff-lime': hex(t.lime),
			'--brand-text-dark': hex(t.accent_text_dark),
			'--brand-text-light': hex(t.accent_text_light),
			'--color-brand': hex(t.accent),
		} as React.CSSProperties,
	};
};

const isLoginOrOauthPath = (pathname: string): boolean =>
	pathname === '/login' ||
	pathname.startsWith('/login/') ||
	pathname === '/invite' ||
	pathname.startsWith('/invite/') ||
	pathname === '/oauth' ||
	pathname.startsWith('/oauth/');

const geistSans = Geist({
	variable: '--font-geist-sans',
	subsets: ['latin'],
});

const interTight = Inter_Tight({
	variable: '--font-ff',
	subsets: ['latin'],
});

const plexArabic = IBM_Plex_Sans_Arabic({
	variable: '--font-ar',
	subsets: ['arabic'],
	weight: ['400', '500', '600', '700'],
});

const geistMono = Geist_Mono({
	variable: '--font-geist-mono',
	subsets: ['latin'],
});

// The browser tab carries the signed-in organisation's app name (before sign-in: the reference product's name).
export async function generateMetadata(): Promise<Metadata> {
	const session = await getCurrentSession();
	const tenant = session ? await getTenant(session.user.id) : null;
	const name = tenant?.app_name ?? 'AI Finance Cockpit';
	return {
		title: { default: name, template: `${name} - %s` },
		description: name,
		icons: { icon: '/favicon.svg' },
	};
}

/**
 * The reads the whole app shares, started here so they arrive with the page
 * rather than after it: this layout survives every client navigation, so one
 * pass covers the session, not each route inside it.
 *
 * The zone list is asked for on the user's behalf, which is why the id goes
 * in: `zones` answers with what that account may see, and the cache keys it
 * the same way. Connections carry no such scope — the list route strips
 * credentials and answers every role alike — so one entry serves the session.
 *
 * All three are read here rather than in the section that happens to show
 * them: they describe the deployment rather than a page, and a picker that
 * has to wait for its own read is the thing this exists to remove. The cost
 * is three internal reads per *full* page load — client navigations reuse
 * them — and none of the three is awaited.
 *
 * That is also why the dehydrated state has to carry the pending queries
 * themselves, dehydrated alongside what `defaultShouldDehydrateQuery` already
 * keeps: the markup is not held back for lists the first screen may not even
 * show, and the browser subscribes to reads already in flight instead of
 * starting its own.
 */
// The tag vocabulary, zones and connections are no longer prefetched here (roadmap spec 0.4): on the server the shared
// API client calls the backend directly and cannot name the signed-in person, and the backend now refuses a call
// that names nobody (before, these answered with every organisation's rows). The browser loads them through the
// signed /api routes when a picker first needs them.
const prefetchSharedData = (): DehydratedState => {
	const queryClient = new QueryClient();
	return dehydrate(queryClient, {
		shouldDehydrateQuery: (query) =>
			defaultShouldDehydrateQuery(query) || query.state.status === 'pending',
	});
};

export default async function RootLayout({
	children,
}: Readonly<{
	children: React.ReactNode;
}>) {
	const session = await getCurrentSession();
	const isAdmin = session?.user.role === Role.Admin;
	// Injected at runtime by the Helm chart from the chart version (.Chart.Version).
	const appVersion = process.env.APP_VERSION;
	const pathname = (await headers()).get('x-auto-ontology-pathname') ?? '';
	const showAppChrome = Boolean(session) && !isLoginOrOauthPath(pathname);
	// the administrator's console has its own frame (Linear-like, no dashboards): /admin and the settings pages
	const adminConsole =
		showAppChrome &&
		isAdmin &&
		(pathname.startsWith('/admin') || pathname.startsWith('/settings'));
	// Only read where `showAppChrome` holds, which is where there is a session.
	const userId = session?.user.id ?? '';
	// The person's organisation: app name, wording, dashboards. Read on the server, never another one's.
	const tenant = showAppChrome ? await getTenant(userId) : null;

	// The language toggle (common/LanguageToggle.tsx) sets this cookie; Arabic is right-to-left.
	const jar = await cookies();
	const arabic = jar.get('ecl_lang')?.value === 'ar';
	// the organisation's colours (Admin → Brand): a fixed palette, or its own tokens as CSS variables
	const brand = brandOf(tenant?.brand);
	// the theme from the profile menu; without a choice, Frontier classic (the original look) is light, the others dark
	// the person's scale and text size (profile menu → Appearance; owner, 18 Nov 2026)
	const zoomPick = jar.get('ff_zoom')?.value;
	const zoom = zoomPick === '80' || zoomPick === '100' ? zoomPick : '90';
	const textPick = jar.get('ff_text')?.value;
	const textSize = textPick === 's' || textPick === 'l' ? textPick : 'm';
	const chosen = jar.get('ff_theme')?.value;
	const theme =
		chosen === 'light' || chosen === 'dark'
			? chosen
			: brand.palette === 'classic'
				? 'light'
				: 'dark';
	// A display currency other than USD (Personalization): amounts are rewritten on the page, so the
	// page waits a moment rather than flash dollars (the layers remove the class).
	const converting = !!showAppChrome && (jar.get('ecl_ccy')?.value ?? 'USD') !== 'USD';

	return (
		<html
			lang={arabic ? 'ar' : 'en'}
			dir={arabic ? 'rtl' : 'ltr'}
			data-lang={arabic ? 'ar' : 'en'}
			data-theme={theme}
			data-zoom={zoom}
			data-text={textSize}
			data-palette={brand.palette}
			style={brand.style}
			className={`${geistSans.variable} ${geistMono.variable} ${interTight.variable} ${plexArabic.variable} h-full antialiased ${arabic || converting ? 'i18n-pending' : ''}`}
		>
			<body className="flex h-full flex-col bg-white text-heading dark:bg-zinc-950 dark:text-zinc-100">
				<NextIntlClientProvider>
					<PreferencesProvider
						initial={{ theme, zoom, text: textSize, language: arabic ? 'ar' : 'en' }}
					>
						<QueryProvider>
							<TooltipProvider openDelayDuration={400} skipDelayDuration={0}>
								{showAppChrome ? (
									// Only the signed-in app reads the shared lists; the login
									// and consent screens have no picker to fill and no session
									// to read them with.
									<HydrationBoundary state={prefetchSharedData()}>
										<TenantProvider tenant={tenant}>
											<BreadcrumbProvider>
												{adminConsole ? (
													<AdminShell
														organisation={tenant?.display_name ?? ''}
														label={tenant?.display_name ?? null}
														email={session?.user.email ?? ''}
														connectionsEnvManaged={await readConnectionsEnvSource()}
														platformAdmin={isPlatformAdmin(
															session?.user,
														)}
													>
														{children}
													</AdminShell>
												) : (
													<>
														<AppTopBar
															version={appVersion}
															lang={arabic ? 'ar' : 'en'}
														/>
														<div className="flex min-h-0 flex-1">
															<NavRail isAdmin={isAdmin} />
															{/* phones: room for the bottom tab bar (NavRail, audit M1) */}
															<div className="min-w-0 flex-1 max-md:pb-[calc(76px+env(safe-area-inset-bottom))]">
																<PageTransition>
																	{children}
																</PageTransition>
															</div>
														</div>
													</>
												)}
											</BreadcrumbProvider>
										</TenantProvider>
									</HydrationBoundary>
								) : (
									children
								)}
							</TooltipProvider>
						</QueryProvider>
					</PreferencesProvider>
				</NextIntlClientProvider>
				{arabic && <ArabicLayer />}
				{showAppChrome && !arabic && <CurrencyLayer />}
				{showAppChrome && <CallNotch />}
				{showAppChrome && <PopupMotion />}
			</body>
		</html>
	);
}
