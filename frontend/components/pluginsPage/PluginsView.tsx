'use client';

/* Plugins: the tools the assistant can work across.
   Databases are the app's own connections (read live). SharePoint, Outlook and Gmail are connected by
   each person with their own account (OAuth, read-only scopes), once an administrator has stored the
   organisation's app registration. Nothing here says "connected" unless a connection row exists. */

import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { useTenant } from '@/lib/tenant/context';
import { PageHeader } from '@/components/work/ui';
import styles from './plugins.module.css';
import { failText, plainError } from '@/lib/failText';

type Status = 'connected' | 'available' | 'needs_setup';
type Database = {
	name: string;
	engine: string;
	host: string;
	source: string;
	status: string;
	catalogued?: boolean;
	schemas?: number;
};
type Plugin = {
	id: 'databases' | 'sharepoint' | 'outlook' | 'gmail';
	name: string;
	group: string;
	description: string;
	provider: 'microsoft' | 'google' | null;
	scopes: string[];
	reads: string[];
	status: Status;
	account?: string | null;
	connected_at?: string;
	databases?: Database[];
};
type Provider = {
	name: string;
	fields: string[];
	console: string;
	configured: boolean;
	tenant_id: string | null;
	client_id: string | null;
	updated_at: string | null;
};
type Listing = {
	plugins: Plugin[];
	providers: Record<'microsoft' | 'google', Provider>;
	is_admin: boolean;
	redirect_uri: string | null;
};

/** The organisation's own words for a plugin (audit T1): the API's database copy was written for the bank ("the
    bank's databases: the ECL portfolio…"), so the page names the reader's own organisation instead. */
const describe = (p: Plugin, org: string | null | undefined): string =>
	p.id === 'databases'
		? `Query ${org ? `${org}'s` : "your organisation's"} connected databases, read only`
		: p.description;

const STATUS_LABEL: Record<Status, string> = {
	connected: 'Connected',
	available: 'Not connected',
	needs_setup: 'Needs setup',
};

async function api<T>(url: string, method = 'GET', body?: unknown): Promise<T> {
	const res = await fetch(url, {
		method,
		headers: body ? { 'Content-Type': 'application/json' } : undefined,
		body: body ? JSON.stringify(body) : undefined,
		cache: 'no-store',
	});
	if (!res.ok) {
		let msg = failText(res.status);
		try {
			const b = await res.json();
			msg = b.detail ?? b.error ?? msg;
		} catch {
			/* keep */
		}
		throw new Error(msg);
	}
	return res.json() as Promise<T>;
}

const when = (iso?: string | null) =>
	iso
		? new Date(iso).toLocaleDateString('en-GB', {
				day: 'numeric',
				month: 'short',
				year: 'numeric',
			})
		: '';

/* Brand-neutral glyph tiles in the house colours. */
function Glyph({ id }: { id: Plugin['id'] }) {
	const common = {
		width: 22,
		height: 22,
		viewBox: '0 0 24 24',
		fill: 'none',
		stroke: 'currentColor',
		strokeWidth: 1.8,
		strokeLinecap: 'round' as const,
		strokeLinejoin: 'round' as const,
		'aria-hidden': true,
	};
	if (id === 'databases')
		return (
			<svg {...common}>
				<ellipse cx="12" cy="5.5" rx="7" ry="2.8" />
				<path d="M5 5.5v6.5c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8V5.5" />
				<path d="M5 12v6.5c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8V12" />
			</svg>
		);
	if (id === 'sharepoint')
		return (
			<svg {...common}>
				<path d="M7 3h7l4 4v14H7z" />
				<path d="M14 3v4h4" />
				<path d="M10 12h5M10 15.5h5" />
				<path d="M4 7v14h11" />
			</svg>
		);
	return (
		<svg {...common}>
			<rect x="3" y="5" width="18" height="14" rx="2.5" />
			<path d={id === 'gmail' ? 'M3.5 6.5 12 13l8.5-6.5' : 'M3.5 7l8.5 6 8.5-6'} />
			{id === 'outlook' && <path d="M8 19v-4M16 19v-4" />}
		</svg>
	);
}

export const PluginsView = () => {
	const [data, setData] = useState<Listing | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [tab, setTab] = useState<'all' | 'connected'>('all');
	const org = useTenant()?.display_name;
	const [query, setQuery] = useState('');
	const [open, setOpen] = useState<Plugin['id'] | null>(null);
	const search = useSearchParams();
	const router = useRouter();
	const pathname = usePathname();
	// a message from the sign-in round trip (?connected= or ?error=), shown once
	const [notice, setNotice] = useState<{ kind: 'ok' | 'error'; text: string } | null>(() => {
		const err = search.get('error');
		const ok = search.get('connected');
		return err ? { kind: 'error', text: err } : ok ? { kind: 'ok', text: ok } : null;
	});

	const load = useCallback(async () => {
		try {
			setData(await api<Listing>('/api/plugins'));
			setError(null);
		} catch (e) {
			setError(plainError(e));
		}
	}, []);

	useEffect(() => {
		let live = true;
		api<Listing>('/api/plugins')
			.then((d) => live && setData(d))
			.catch((e) => live && setError(plainError(e)));
		return () => {
			live = false;
		};
	}, []);

	useEffect(() => {
		if (search.get('error') || search.get('connected'))
			router.replace(pathname, { scroll: false });
	}, [search, router, pathname]);

	const plugins = useMemo(() => {
		const q = query.trim().toLowerCase();
		return (data?.plugins ?? []).filter(
			(p) =>
				(tab === 'all' || p.status === 'connected') &&
				(!q || `${p.name} ${p.group} ${describe(p, org)}`.toLowerCase().includes(q)),
		);
	}, [data, tab, query, org]);
	const connectedCount = data?.plugins.filter((p) => p.status === 'connected').length ?? 0;
	const current = data?.plugins.find((p) => p.id === open) ?? null;
	const okName =
		notice?.kind === 'ok' ? data?.plugins.find((p) => p.id === notice.text) : undefined;

	return (
		<div className={styles.page}>
			<div className={styles.inner}>
				<PageHeader
					title="Plugins"
					sub="Connect your tools so the assistant can work across them."
					actions={
						<label className={styles.search}>
							<svg
								width="18"
								height="18"
								viewBox="0 0 20 20"
								fill="currentColor"
								aria-hidden
							>
								<path
									fillRule="evenodd"
									d="M9 3.5a5.5 5.5 0 1 0 0 11 5.5 5.5 0 0 0 0-11ZM2 9a7 7 0 1 1 12.452 4.391l3.328 3.329a.75.75 0 1 1-1.06 1.06l-3.329-3.328A7 7 0 0 1 2 9Z"
									clipRule="evenodd"
								/>
							</svg>
							<input
								type="search"
								value={query}
								onChange={(e) => setQuery(e.target.value)}
								placeholder="Search plugins"
								aria-label="Search plugins"
							/>
						</label>
					}
				/>

				<div className={styles.tabs} role="tablist" aria-label="Show">
					<button
						type="button"
						role="tab"
						aria-selected={tab === 'all'}
						className={tab === 'all' ? styles.tabOn : styles.tab}
						onClick={() => setTab('all')}
					>
						All
					</button>
					<button
						type="button"
						role="tab"
						aria-selected={tab === 'connected'}
						className={tab === 'connected' ? styles.tabOn : styles.tab}
						onClick={() => setTab('connected')}
					>
						Connected {data ? `(${connectedCount})` : ''}
					</button>
				</div>

				{notice && (
					<p
						className={notice.kind === 'ok' ? styles.noteOk : styles.noteErr}
						role="status"
					>
						<span>
							{notice.kind === 'ok'
								? `${okName?.name ?? 'The plugin'} is connected.`
								: notice.text}
						</span>
						<button
							type="button"
							className={styles.noteClose}
							onClick={() => setNotice(null)}
							aria-label="Dismiss"
						>
							×
						</button>
					</p>
				)}
				{error && <p className={styles.noteErr}>{error}</p>}

				{!data && !error && <p className={styles.muted}>Loading plugins…</p>}

				{data && (
					<section>
						<h2 className={styles.h2}>{tab === 'all' ? 'Available' : 'Connected'}</h2>
						{plugins.length === 0 ? (
							<p className={styles.muted}>
								{query
									? 'No plugin matches your search.'
									: 'Nothing connected yet.'}
							</p>
						) : (
							<ul className={styles.grid}>
								{plugins.map((p) => (
									<li key={p.id}>
										<div className={styles.row}>
											<button
												type="button"
												className={styles.rowMain}
												onClick={() => setOpen(p.id)}
											>
												<span
													className={`${styles.tile} ${styles[`t_${p.id}`]}`}
												>
													<Glyph id={p.id} />
												</span>
												<span className={styles.rowText}>
													<span className={styles.rowName}>
														<b>{p.name}</b>
														<span
															className={`${styles.chip} ${styles[`c_${p.status}`]}`}
														>
															{p.id === 'databases' &&
															p.status === 'connected'
																? `${p.databases?.length ?? 0} connected`
																: STATUS_LABEL[p.status]}
														</span>
													</span>
													<span className={styles.rowDesc}>
														{p.status === 'needs_setup'
															? 'Needs an app registration by an admin'
															: describe(p, org)}
													</span>
													{p.account && (
														<span
															className={styles.account}
															data-no-translate
														>
															{p.account}
														</span>
													)}
												</span>
											</button>
											{p.status === 'available' && p.provider ? (
												<a
													className={styles.action}
													href={`/api/plugins/${p.id}/connect`}
													aria-label={`Connect ${p.name}`}
													title={`Connect ${p.name}`}
												>
													<svg
														width="18"
														height="18"
														viewBox="0 0 20 20"
														aria-hidden
													>
														<path
															d="M10 4v12M4 10h12"
															stroke="currentColor"
															strokeWidth="1.8"
															strokeLinecap="round"
														/>
													</svg>
												</a>
											) : (
												<button
													type="button"
													className={styles.action}
													onClick={() => setOpen(p.id)}
													aria-label={`Manage ${p.name}`}
													title={`Manage ${p.name}`}
												>
													<svg
														width="18"
														height="18"
														viewBox="0 0 20 20"
														fill="currentColor"
														aria-hidden
													>
														<circle cx="4.5" cy="10" r="1.6" />
														<circle cx="10" cy="10" r="1.6" />
														<circle cx="15.5" cy="10" r="1.6" />
													</svg>
												</button>
											)}
										</div>
									</li>
								))}
							</ul>
						)}
					</section>
				)}
			</div>

			{current && data && (
				<PluginPanel
					plugin={current}
					listing={data}
					onClose={() => setOpen(null)}
					onChanged={async (msg) => {
						await load();
						if (msg) setNotice({ kind: 'ok', text: msg });
					}}
				/>
			)}
		</div>
	);
};

function PluginPanel({
	plugin,
	listing,
	onClose,
	onChanged,
}: {
	plugin: Plugin;
	listing: Listing;
	onClose: () => void;
	onChanged: (msg?: string) => Promise<void>;
}) {
	const provider = plugin.provider ? listing.providers[plugin.provider] : null;
	const org = useTenant()?.display_name;
	const [busy, setBusy] = useState(false);
	const [err, setErr] = useState<string | null>(null);

	useEffect(() => {
		const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
		window.addEventListener('keydown', onKey);
		return () => window.removeEventListener('keydown', onKey);
	}, [onClose]);

	const disconnect = async () => {
		if (
			!window.confirm(
				`Disconnect ${plugin.name}? The app forgets its access; you can connect again at any time.`,
			)
		)
			return;
		setBusy(true);
		setErr(null);
		try {
			await api(`/api/plugins/${plugin.id}/connection`, 'DELETE');
			await onChanged();
		} catch (e) {
			setErr(plainError(e));
		} finally {
			setBusy(false);
		}
	};

	return (
		<div
			className={styles.overlay}
			onMouseDown={(e) => e.target === e.currentTarget && onClose()}
		>
			<div
				className={styles.panel}
				role="dialog"
				aria-modal="true"
				aria-labelledby="plugin-panel-title"
			>
				<div className={styles.panelHead}>
					<span className={`${styles.tile} ${styles[`t_${plugin.id}`]}`}>
						<Glyph id={plugin.id} />
					</span>
					<div className={styles.panelTitles}>
						<p className={styles.eyebrow}>{plugin.group}</p>
						<h2 id="plugin-panel-title" className={styles.h2}>
							{plugin.name}
						</h2>
					</div>
					<button
						type="button"
						className={styles.close}
						onClick={onClose}
						aria-label="Close"
						autoFocus
					>
						<svg width="18" height="18" viewBox="0 0 20 20" aria-hidden>
							<path
								d="M5 5l10 10M15 5 5 15"
								stroke="currentColor"
								strokeWidth="1.8"
								strokeLinecap="round"
							/>
						</svg>
					</button>
				</div>
				<p className={styles.panelDesc}>{describe(plugin, org)}</p>

				{plugin.id === 'databases' ? (
					<DatabasesBlock plugin={plugin} isAdmin={listing.is_admin} />
				) : (
					<>
						<div className={styles.block}>
							<span className={styles.label}>Status</span>
							{plugin.status === 'connected' ? (
								<p>
									Connected as{' '}
									<b data-no-translate>{plugin.account ?? 'your account'}</b>
									{plugin.connected_at
										? ` since ${when(plugin.connected_at)}`
										: ''}
									.
								</p>
							) : plugin.status === 'available' ? (
								<p>
									Not connected. Connect with your own {provider?.name} account;
									you can disconnect at any time.
								</p>
							) : (
								<p>
									Needs an app registration by an admin before anyone can connect.
								</p>
							)}
							<div className={styles.actions}>
								{plugin.status === 'available' && (
									<a
										className={styles.primary}
										href={`/api/plugins/${plugin.id}/connect`}
									>
										Connect {plugin.name}
									</a>
								)}
								{plugin.status === 'connected' && (
									<>
										<a
											className={styles.ghost}
											href={`/api/plugins/${plugin.id}/connect`}
										>
											Reconnect
										</a>
										<button
											type="button"
											className={styles.danger}
											onClick={disconnect}
											disabled={busy}
										>
											Disconnect
										</button>
									</>
								)}
							</div>
							{err && <p className={styles.noteErr}>{err}</p>}
						</div>

						<div className={styles.block}>
							<span className={styles.label}>What it can read</span>
							<ul className={styles.bullets}>
								{plugin.reads.map((r) => (
									<li key={r}>{r}</li>
								))}
							</ul>
							<span className={styles.label}>
								Permissions it asks for (read only)
							</span>
							<p className={styles.scopes} data-no-translate>
								{plugin.scopes.map((s) => (
									<code key={s}>{s}</code>
								))}
							</p>
						</div>

						{provider && (
							<AppRegistrationBlock
								providerId={plugin.provider!}
								provider={provider}
								isAdmin={listing.is_admin}
								redirectUri={listing.redirect_uri}
								onSaved={onChanged}
							/>
						)}
					</>
				)}
			</div>
		</div>
	);
}

function DatabasesBlock({ plugin, isAdmin }: { plugin: Plugin; isAdmin: boolean }) {
	const dbs = plugin.databases ?? [];
	return (
		<div className={styles.block}>
			<span className={styles.label}>Connected databases</span>
			{dbs.length === 0 ? (
				<p className={styles.muted}>No database is connected yet.</p>
			) : (
				<ul className={styles.dbList}>
					{dbs.map((d) => (
						<li key={d.name}>
							<span
								className={`${styles.dot} ${styles[`d_${d.status}`] ?? ''}`}
								aria-hidden
							/>
							<span className={styles.dbText}>
								<b data-no-translate>{d.name}</b>
								<small>
									<span data-no-translate>{d.engine}</span>
									{d.host ? (
										<>
											{' · '}
											<span data-no-translate>{d.host}</span>
										</>
									) : null}
									{' · '}
									{d.status === 'connected'
										? 'Reachable'
										: d.status === 'unreachable'
											? 'Not reachable'
											: 'Configured'}
									{d.catalogued
										? ` · In the catalogue (${d.schemas} ${d.schemas === 1 ? 'schema' : 'schemas'})`
										: ''}
								</small>
							</span>
						</li>
					))}
				</ul>
			)}
			<p className={styles.muted}>
				Questions in the chat are answered from these databases, read only.
			</p>
			{isAdmin && (
				<div className={styles.actions}>
					<a className={styles.ghost} href="/settings/connections">
						Manage connections
					</a>
				</div>
			)}
		</div>
	);
}

function AppRegistrationBlock({
	providerId,
	provider,
	isAdmin,
	redirectUri,
	onSaved,
}: {
	providerId: 'microsoft' | 'google';
	provider: Provider;
	isAdmin: boolean;
	redirectUri: string | null;
	onSaved: (msg?: string) => Promise<void>;
}) {
	const [tenant, setTenant] = useState(provider.tenant_id ?? '');
	const [clientId, setClientId] = useState(provider.client_id ?? '');
	const [secret, setSecret] = useState('');
	const [busy, setBusy] = useState(false);
	const [err, setErr] = useState<string | null>(null);
	const [copied, setCopied] = useState(false);

	if (!isAdmin) {
		return (
			<div className={styles.block}>
				<span className={styles.label}>App registration</span>
				<p className={styles.muted}>
					{provider.configured
						? `Your organisation's ${provider.name} app registration is in place.`
						: `An administrator registers this app once in ${provider.console}. After that, everyone connects their own account here.`}
				</p>
			</div>
		);
	}

	const copy = async () => {
		if (!redirectUri) return;
		try {
			await navigator.clipboard.writeText(redirectUri);
			setCopied(true);
			setTimeout(() => setCopied(false), 1500);
		} catch {
			/* the address stays selectable */
		}
	};

	const save = async (e: FormEvent) => {
		e.preventDefault();
		setBusy(true);
		setErr(null);
		try {
			await api(`/api/plugins/apps/${providerId}`, 'PUT', {
				tenant_id: providerId === 'microsoft' ? tenant : null,
				client_id: clientId,
				client_secret: secret || null,
			});
			setSecret('');
			await onSaved(`The ${provider.name} app registration is saved.`);
		} catch (e2) {
			setErr(e2 instanceof Error ? e2.message : String(e2));
		} finally {
			setBusy(false);
		}
	};

	const remove = async () => {
		if (
			!window.confirm(
				`Remove the ${provider.name} app registration? Everyone's ${provider.name} connections are removed with it.`,
			)
		)
			return;
		setBusy(true);
		setErr(null);
		try {
			await api(`/api/plugins/apps/${providerId}`, 'DELETE');
			await onSaved(`The ${provider.name} app registration is removed.`);
		} catch (e2) {
			setErr(e2 instanceof Error ? e2.message : String(e2));
		} finally {
			setBusy(false);
		}
	};

	return (
		<form className={styles.block} onSubmit={save}>
			<span className={styles.label}>App registration (administrators)</span>
			<ol className={styles.steps}>
				<li>Register an app in {provider.console}.</li>
				<li>Add this redirect URI to it:</li>
			</ol>
			<div className={styles.uri}>
				<code data-no-translate>{redirectUri ?? '—'}</code>
				<button
					type="button"
					className={styles.ghost}
					onClick={copy}
					disabled={!redirectUri}
				>
					{copied ? 'Copied' : 'Copy'}
				</button>
			</div>
			<ol className={styles.steps} start={3}>
				<li>Allow the read-only permissions listed above, then enter its details here.</li>
			</ol>
			<div className={styles.formGrid}>
				{providerId === 'microsoft' && (
					<label>
						<span>Tenant ID</span>
						<input
							value={tenant}
							onChange={(e) => setTenant(e.target.value)}
							placeholder="Directory (tenant) ID"
							required
							autoComplete="off"
						/>
					</label>
				)}
				<label>
					<span>Client ID</span>
					<input
						value={clientId}
						onChange={(e) => setClientId(e.target.value)}
						placeholder="Application (client) ID"
						required
						autoComplete="off"
					/>
				</label>
				<label>
					<span>Client secret</span>
					<input
						type="password"
						value={secret}
						onChange={(e) => setSecret(e.target.value)}
						placeholder={
							provider.configured
								? 'Stored — leave empty to keep it'
								: 'Client secret value'
						}
						required={!provider.configured}
						autoComplete="new-password"
					/>
				</label>
			</div>
			<p className={styles.muted}>
				The secret is stored encrypted on the server and is never shown again.
			</p>
			<div className={styles.actions}>
				<button type="submit" className={styles.primary} disabled={busy}>
					{provider.configured ? 'Save changes' : 'Save registration'}
				</button>
				{provider.configured && (
					<button
						type="button"
						className={styles.danger}
						onClick={remove}
						disabled={busy}
					>
						Remove
					</button>
				)}
			</div>
			{err && <p className={styles.noteErr}>{err}</p>}
		</form>
	);
}
