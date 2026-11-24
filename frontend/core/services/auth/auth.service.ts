// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { authClient } from '@/auth/auth-client';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';
import { extractServerMessage, isApiError } from '@core/http/errors';

export type SsoProvider = { provider_id: string; issuer: string; domain: string };

/**
 * `GET /api/sso-discovery`, which relays the OpenID Connect Discovery document under its standard field names. Better Auth's
 * `oidcConfig` spells the same fields in camelCase; `register` below maps between the two.
 */
export type SsoDiscovery = {
	issuer: string;
	authorization_endpoint: string;
	token_endpoint: string;
	userinfo_endpoint: string | null;
	jwks_uri: string | null;
	discovery_endpoint: string;
};

export type DiscoverResult =
	| { discovery: SsoDiscovery; error: null }
	| { discovery: null; error: string };

export type RegisterInput = {
	providerId: string;
	issuer: string;
	clientId: string;
	clientSecret: string;
	discovery: SsoDiscovery;
};

const DISCOVERY_FAILED = 'Could not fetch the provider configuration from the issuer.';

/**
 * Sign-in and single sign-on. The calls that go through Better Auth keep the SDK's own `{ data, error }` result (it is the
 * SDK's contract, and a failed sign-in is an expected outcome, not an exception); the two reads of our own API throw nothing
 * either, by design: the login page must always render.
 */
export const createAuthService = (http: HttpClient) => ({
	/** Public list of configured providers (no secrets). An unreachable server reads as none. */
	listProviders: async (): Promise<SsoProvider[]> => {
		try {
			const body = await http.get<{ providers?: SsoProvider[] } | undefined>(
				endpoints.sso.providers(),
			);
			return body?.providers ?? [];
		} catch {
			return [];
		}
	},

	/**
	 * Resolve an issuer's OIDC endpoints via the server-side discovery helper, so the provider can be registered with
	 * `skipDiscovery` (no trustedOrigins needed for public IdPs). Returns `{ discovery }` or `{ error }`.
	 */
	discover: async (issuer: string): Promise<DiscoverResult> => {
		try {
			const body = await http.get<SsoDiscovery | undefined>(endpoints.sso.discovery(), {
				query: { issuer },
			});
			if (!body) return { discovery: null, error: DISCOVERY_FAILED };
			return { discovery: body, error: null };
		} catch (failure) {
			const written = isApiError(failure) ? extractServerMessage(failure.details) : undefined;
			return { discovery: null, error: written ?? DISCOVERY_FAILED };
		}
	},

	/** Register the OIDC provider (Better Auth). Domain routing is unused, so ''. */
	register: ({ providerId, issuer, clientId, clientSecret, discovery }: RegisterInput) =>
		authClient.sso.register({
			providerId,
			issuer,
			domain: '',
			oidcConfig: {
				clientId,
				clientSecret,
				skipDiscovery: true,
				authorizationEndpoint: discovery.authorization_endpoint,
				tokenEndpoint: discovery.token_endpoint,
				userInfoEndpoint: discovery.userinfo_endpoint ?? undefined,
				jwksEndpoint: discovery.jwks_uri ?? undefined,
				discoveryEndpoint: discovery.discovery_endpoint,
				scopes: ['openid', 'profile', 'email'],
				pkce: true,
			},
		}),

	deleteProvider: (providerId: string) => authClient.sso.deleteProvider({ providerId }),

	/** Email/password sign-in (the local bootstrap-admin fallback). */
	signInWithPassword: (email: string, password: string) =>
		authClient.signIn.email({ email, password }),

	/** Start the OIDC sign-in redirect for a registered provider. */
	signInWithProvider: (providerId: string, callbackURL: string) =>
		authClient.signIn.sso({ providerId, callbackURL }),
});

export type AuthService = ReturnType<typeof createAuthService>;

export const authService = createAuthService(appHttp);
