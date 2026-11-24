// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

/* Admin → Single sign-on (screen audit 20 Nov 2026, H: a bare OIDC form with no status, no test and no role
   mapping). The page states what is configured, lets the administrator test the provider (its discovery document is
   fetched again and its endpoints checked) and says plainly what is not configured: role mapping from the provider's
   claims is not supported by this build, so the page says how roles and organisations are decided instead. */

import { useState } from 'react';
import { authService, type SsoProvider } from '@core/services/auth';
import { PageHeader } from '@components/work/ui';
import styles from '@components/admin/admin.module.css';

// Only one provider is supported; its id is a fixed constant. It's the DB key
// and the providerId segment of the native callback (/api/auth/sso/callback/sso).
const SSO_PROVIDER_ID = 'sso';

export type SsoStatus = { accounts: number; lastLinked: string | null; callbackUrl: string };

type Test =
	| { state: 'idle' }
	| { state: 'running' }
	| { state: 'ok'; checks: [string, boolean][] }
	| { state: 'failed'; message: string };

const when = (iso: string) =>
	new Date(iso).toLocaleString('en-GB', {
		day: 'numeric',
		month: 'short',
		year: 'numeric',
		hour: '2-digit',
		minute: '2-digit',
	});

export const SsoConfigForm = ({
	initialProviders,
	status,
}: {
	initialProviders: SsoProvider[];
	status: SsoStatus;
}) => {
	const [providers, setProviders] = useState<SsoProvider[]>(initialProviders);
	const [issuer, setIssuer] = useState('');
	const [clientId, setClientId] = useState('');
	const [clientSecret, setClientSecret] = useState('');
	const [error, setError] = useState<string | null>(null);
	const [message, setMessage] = useState<string | null>(null);
	const [submitting, setSubmitting] = useState(false);
	const [confirmDelete, setConfirmDelete] = useState('');
	const [deleting, setDeleting] = useState(false);
	const [test, setTest] = useState<Test>({ state: 'idle' });

	const provider = providers[0];

	const handleSubmit = async (event: React.FormEvent) => {
		event.preventDefault();
		setSubmitting(true);
		setError(null);
		setMessage(null);
		const discovered = await authService.discover(issuer);
		if (discovered.error !== null) {
			setError(discovered.error);
			setSubmitting(false);
			return;
		}
		const result = await authService.register({
			providerId: SSO_PROVIDER_ID,
			issuer,
			clientId,
			clientSecret,
			discovery: discovered.discovery,
		});
		setSubmitting(false);
		if (result.error) {
			setError(result.error.message ?? 'Failed to save the SSO provider.');
			return;
		}
		setMessage('SSO provider saved. Test it below before telling people to use it.');
		setClientSecret('');
		setProviders(await authService.listProviders());
	};

	const runTest = async () => {
		if (!provider) return;
		setTest({ state: 'running' });
		const found = await authService.discover(provider.issuer);
		if (found.error !== null) {
			setTest({ state: 'failed', message: found.error });
			return;
		}
		const d = found.discovery;
		setTest({
			state: 'ok',
			checks: [
				['The issuer answers its discovery document', true],
				['The issuer in the document matches the one saved', d.issuer === provider.issuer],
				['Authorisation endpoint published', !!d.authorization_endpoint],
				['Token endpoint published', !!d.token_endpoint],
				['Signing keys (JWKS) published', !!d.jwks_uri],
			],
		});
	};

	const handleDelete = async () => {
		if (!provider) return;
		setDeleting(true);
		setError(null);
		const result = await authService.deleteProvider(provider.provider_id);
		setDeleting(false);
		if (result.error) {
			setError(result.error.message ?? 'Failed to delete the SSO provider.');
			return;
		}
		setConfirmDelete('');
		setTest({ state: 'idle' });
		setMessage('SSO provider deleted. People sign in with their password again.');
		setProviders(await authService.listProviders());
	};

	return (
		<div className={styles.page}>
			<PageHeader
				title="Single sign-on"
				sub="One OpenID Connect provider for the organisation. Endpoints are discovered from the issuer; the client secret is stored and never shown again."
			/>
			{error && (
				<p className={styles.error} role="alert">
					{error}
				</p>
			)}
			{message && (
				<p className={styles.muted} role="status">
					{message}
				</p>
			)}

			<section className={styles.panel} aria-labelledby="sso-status">
				<h2 id="sso-status">Status</h2>
				<ul className={styles.list}>
					<li>
						<b>Provider</b>{' '}
						{provider ? `Configured: ${provider.issuer}` : 'Not configured'}
					</li>
					<li>
						<b>Accounts signed in through it</b>{' '}
						{provider
							? `${status.accounts}${status.lastLinked ? ` · last linked ${when(status.lastLinked)}` : ''}`
							: 'Not applicable'}
					</li>
					<li>
						<b>Redirect URI to register at the provider</b>{' '}
						<code>{status.callbackUrl}</code>
					</li>
				</ul>
				{provider && (
					<div className={styles.row}>
						<button
							type="button"
							className={styles.primaryBtn}
							onClick={() => void runTest()}
							disabled={test.state === 'running'}
						>
							{test.state === 'running' ? 'Testing…' : 'Test the provider'}
						</button>
					</div>
				)}
				{test.state === 'failed' && (
					<p className={styles.error} role="alert">
						The test failed: {test.message}
					</p>
				)}
				{test.state === 'ok' && (
					<ul className={styles.list} aria-label="Test results">
						{test.checks.map(([label, ok]) => (
							<li key={label}>
								<b className={ok ? styles.up : styles.down}>
									{ok ? 'Pass' : 'Fail'}
								</b>{' '}
								{label}
							</li>
						))}
						<li className={styles.muted}>
							This checks the provider&apos;s published configuration. A full sign-in
							with the client id and secret is tested by signing in with SSO in a
							private window.
						</li>
					</ul>
				)}
			</section>

			<section className={styles.panel} aria-labelledby="sso-roles">
				<h2 id="sso-roles">Roles and organisation</h2>
				<p className={styles.muted}>
					<b>Role mapping from the provider&apos;s groups or claims: not configured.</b>{' '}
					This build does not read roles from the provider. Every person who signs in with
					SSO for the first time gets the Member role and no organisation, so they see no
					data until an administrator invites their address under People (they join on
					their first sign-in) or a platform administrator assigns them. Administrators
					are made under People.
				</p>
			</section>

			<section className={styles.panel} aria-labelledby="sso-config">
				<h2 id="sso-config">Provider</h2>
				{provider ? (
					<>
						<p className={styles.muted}>
							Issuer <code>{provider.issuer}</code>
							{provider.domain ? ` · domain ${provider.domain}` : ''}. To change it,
							delete it and save a new one.
						</p>
						<label className={styles.muted} htmlFor="sso-confirm">
							Type <b>delete</b> to remove the provider. People can then only sign in
							with a password.
						</label>
						<div className={styles.row}>
							<input
								id="sso-confirm"
								className={styles.select}
								value={confirmDelete}
								onChange={(e) => setConfirmDelete(e.target.value)}
								autoComplete="off"
							/>
							<button
								type="button"
								className={styles.pill}
								disabled={
									deleting || confirmDelete.trim().toLowerCase() !== 'delete'
								}
								onClick={() => void handleDelete()}
							>
								{deleting ? 'Deleting…' : 'Delete provider'}
							</button>
						</div>
					</>
				) : (
					<form onSubmit={handleSubmit} className="flex flex-col gap-3">
						<label className={styles.muted} htmlFor="issuer">
							Issuer URL
						</label>
						<input
							id="issuer"
							type="url"
							required
							placeholder="https://example.okta.com"
							value={issuer}
							onChange={(event) => setIssuer(event.target.value)}
							className={styles.select}
						/>
						<label className={styles.muted} htmlFor="clientId">
							Client ID
						</label>
						<input
							id="clientId"
							type="text"
							required
							value={clientId}
							onChange={(event) => setClientId(event.target.value)}
							className={styles.select}
						/>
						<label className={styles.muted} htmlFor="clientSecret">
							Client secret
						</label>
						<input
							id="clientSecret"
							type="password"
							required
							autoComplete="off"
							value={clientSecret}
							onChange={(event) => setClientSecret(event.target.value)}
							className={styles.select}
						/>
						<div>
							<button
								type="submit"
								className={styles.primaryBtn}
								disabled={submitting}
							>
								{submitting ? 'Saving…' : 'Save provider'}
							</button>
						</div>
					</form>
				)}
			</section>
		</div>
	);
};
