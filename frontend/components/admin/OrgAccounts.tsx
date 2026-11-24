'use client';

/* Admin → People → Accounts and invitations (screen audit 20 Nov 2026, H): an organisation's administrator invites
   people to their own organisation and removes them, with a reason. The API decides who may (tenancy.py, "an
   organisation's own people"); this panel only asks. People without a business function are flagged, because they
   see every dashboard until one is set. */

import { useCallback, useEffect, useState } from 'react';
import styles from './admin.module.css';
import { Role } from '@core/migration/access';

type Person = {
	user_id: string;
	name: string | null;
	email: string | null;
	admin: boolean;
	functions: string[];
};
type Invite = { id: string; email: string; role: string; expires_at: string; url: string | null };

const errorOf = async (r: Response): Promise<string> => {
	const body = (await r.json().catch(() => ({}))) as { error?: string; detail?: string };
	return body.error ?? body.detail ?? `Request failed (${r.status})`;
};

export function OrgAccounts({ selfId }: { selfId: string }) {
	const [people, setPeople] = useState<Person[] | null>(null);
	const [invites, setInvites] = useState<Invite[]>([]);
	const [error, setError] = useState<string | null>(null);
	const [email, setEmail] = useState('');
	const [name, setName] = useState('');
	const [role, setRole] = useState<'viewer' | 'admin'>('viewer');
	const [link, setLink] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const [removing, setRemoving] = useState<string | null>(null);
	const [reason, setReason] = useState('');

	const load = useCallback(async () => {
		const [p, i] = await Promise.all([
			fetch('/api/packs/admin', { cache: 'no-store' }),
			fetch('/api/organisation/invitations', { cache: 'no-store' }),
		]);
		if (!p.ok) return setError(await errorOf(p));
		setPeople(((await p.json()) as { people: Person[] }).people);
		if (i.ok) setInvites(((await i.json()) as { invitations: Invite[] }).invitations);
		else setError(await errorOf(i));
	}, []);
	useEffect(() => {
		// eslint-disable-next-line react-hooks/set-state-in-effect -- the first read of the lists
		void load();
	}, [load]);

	const invite = async () => {
		setBusy(true);
		setError(null);
		setLink(null);
		const r = await fetch('/api/organisation/invitations', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ email, name, role }),
		});
		setBusy(false);
		if (!r.ok) return setError(await errorOf(r));
		setLink(((await r.json()) as { url: string }).url);
		setEmail('');
		setName('');
		void load();
	};
	const withdraw = async (address: string) => {
		const r = await fetch(
			`/api/organisation/invitations?email=${encodeURIComponent(address)}`,
			{
				method: 'DELETE',
			},
		);
		if (!r.ok) return setError(await errorOf(r));
		void load();
	};
	const remove = async (userId: string) => {
		setBusy(true);
		const r = await fetch(`/api/organisation/members/${encodeURIComponent(userId)}`, {
			method: 'DELETE',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ reason }),
		});
		setBusy(false);
		if (!r.ok) return setError(await errorOf(r));
		setRemoving(null);
		setReason('');
		void load();
	};

	const open = (people ?? []).filter((p) => !p.admin && p.functions.length === 0);

	return (
		<section className={styles.panel} aria-labelledby="org-accounts">
			<h2 id="org-accounts">Accounts and invitations</h2>
			<p className={styles.muted}>
				Invite someone to your organisation with a link (valid 48 hours, no email is sent);
				they join when they set their password. Removing a person ends their sessions and
				takes away their access to the organisation&apos;s data at once; the reason is kept
				in the audit trail.
			</p>
			{open.length > 0 && (
				<p className={styles.error} role="status">
					{open.length} {open.length === 1 ? 'person has' : 'people have'} no business
					function and therefore see every dashboard. Set a function below to limit what
					they see.
				</p>
			)}
			{error && (
				<p className={styles.error} role="alert">
					{error}
				</p>
			)}
			<form
				className={styles.row}
				onSubmit={(e) => {
					e.preventDefault();
					void invite();
				}}
			>
				<input
					className={styles.select}
					type="email"
					required
					placeholder="name@company.com"
					aria-label="Email to invite"
					value={email}
					onChange={(e) => setEmail(e.target.value)}
				/>
				<input
					className={styles.select}
					placeholder="Name (optional)"
					aria-label="Name"
					value={name}
					onChange={(e) => setName(e.target.value)}
				/>
				<select
					className={styles.select}
					aria-label="Role"
					value={role}
					onChange={(e) => setRole(e.target.value as 'viewer' | 'admin')}
				>
					<option value="viewer">Member</option>
					<option value="admin">Administrator</option>
				</select>
				<button type="submit" className={styles.primaryBtn} disabled={busy || !email}>
					Create invitation link
				</button>
			</form>
			{link && (
				<p className={styles.muted}>
					Send this link to the person: <code>{link}</code>{' '}
					<button
						type="button"
						className={styles.pill}
						onClick={() => void navigator.clipboard?.writeText(link)}
					>
						Copy
					</button>
				</p>
			)}
			{invites.length > 0 && (
				<div className={styles.tableWrap}>
					<table className={styles.table}>
						<caption className="sr-only">Pending invitations</caption>
						<thead>
							<tr>
								<th>Invited</th>
								<th>Role</th>
								<th>Status</th>
								<th />
							</tr>
						</thead>
						<tbody>
							{invites.map((i) => (
								<tr key={i.id}>
									<td>{i.email}</td>
									<td>{i.role === Role.Admin ? 'Administrator' : 'Member'}</td>
									<td>
										{i.url
											? `Open until ${new Date(i.expires_at).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}`
											: 'Expired'}
									</td>
									<td>
										<button
											type="button"
											className={styles.pill}
											onClick={() => void withdraw(i.email)}
										>
											Withdraw
										</button>
									</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
			)}
			{people && (
				<div className={styles.tableWrap}>
					<table className={styles.table}>
						<caption className="sr-only">People of your organisation</caption>
						<thead>
							<tr>
								<th>Person</th>
								<th>Role</th>
								<th>Dashboards</th>
								<th />
							</tr>
						</thead>
						<tbody>
							{people.map((p) => (
								<tr key={p.user_id}>
									<td>
										{p.name ?? p.email}
										{p.name && p.email ? (
											<span className={styles.muted}> · {p.email}</span>
										) : null}
									</td>
									<td>{p.admin ? 'Administrator' : 'Member'}</td>
									<td>
										{p.admin
											? 'All (administrator)'
											: p.functions.length
												? 'By business function'
												: 'All: no function set'}
									</td>
									<td>
										{p.user_id === selfId ? (
											<span className={styles.muted}>You</span>
										) : removing === p.user_id ? (
											<span className={styles.row}>
												<input
													className={styles.select}
													placeholder="Reason (required)"
													aria-label={`Reason for removing ${p.name ?? p.email}`}
													value={reason}
													onChange={(e) => setReason(e.target.value)}
												/>
												<button
													type="button"
													className={styles.primaryBtn}
													disabled={busy || reason.trim().length < 5}
													onClick={() => void remove(p.user_id)}
												>
													Remove
												</button>
												<button
													type="button"
													className={styles.pill}
													onClick={() => setRemoving(null)}
												>
													Cancel
												</button>
											</span>
										) : (
											<button
												type="button"
												className={styles.pill}
												onClick={() => {
													setRemoving(p.user_id);
													setReason('');
												}}
											>
												Remove…
											</button>
										)}
									</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
			)}
		</section>
	);
}
