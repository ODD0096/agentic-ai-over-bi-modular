'use client';

/* The administrator's console: its own frame in the style of Linear (dark, a quiet sidebar with sections, the page on a
   slightly lighter sheet). No dashboards here: the organisation's settings, its people, who sees which dashboard, how
   the platform is used and what people said about it. The app itself is one click away ("Open Frontier Finance"). */

import { useTenant } from '@/lib/tenant/context';
import { legacyFpaOn } from '@/lib/tenant/types';
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { signOut } from '@/auth/auth-client';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { FrontierLogo } from '@/components/brand/FrontierLogo';
import { adminNavActiveGroup, adminNavGroups, adminNavItemOn } from './adminNav';
import styles from './admin.module.css';

/** Arrow keys move through the sidebar's group buttons and links; Home and End jump to the ends. */
const navKeys = (e: KeyboardEvent<HTMLElement>) => {
	if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key)) return;
	const all = Array.from(e.currentTarget.querySelectorAll<HTMLElement>('a, button')).filter(
		(el) => el.offsetParent !== null,
	);
	const at = all.indexOf(document.activeElement as HTMLElement);
	const next =
		e.key === 'Home'
			? 0
			: e.key === 'End'
				? all.length - 1
				: Math.min(all.length - 1, Math.max(0, at + (e.key === 'ArrowDown' ? 1 : -1)));
	e.preventDefault();
	all[next]?.focus();
};

const ICON: Record<string, ReactNode> = {
	pulse: <path d="M2 8h3l2-5 2 10 2-5h3" />,
	people: (
		<>
			<circle cx="6" cy="5.5" r="2.5" />
			<path d="M1.5 14c.6-2.6 2.4-4 4.5-4s3.9 1.4 4.5 4M11 3.2a2.5 2.5 0 0 1 0 4.6M12.5 10.2c1.2.6 2 1.9 2.3 3.8" />
		</>
	),
	grid: (
		<>
			<rect x="2" y="2" width="5" height="5" rx="1.2" />
			<rect x="9" y="2" width="5" height="5" rx="1.2" />
			<rect x="2" y="9" width="5" height="5" rx="1.2" />
			<rect x="9" y="9" width="5" height="5" rx="1.2" />
		</>
	),
	chat: <path d="M2.5 3.5h11v7h-6l-3 2.5v-2.5h-2z" />,
	chart: <path d="M2 13.5h12M4 11V7M7.3 11V4M10.6 11V8.5M13.5 11V5.5" />,
	shield: <path d="M8 1.8 13 3.6v4c0 3-2.1 5.4-5 6.6-2.9-1.2-5-3.6-5-6.6v-4z" />,
	db: (
		<>
			<ellipse cx="8" cy="3.5" rx="5" ry="1.8" />
			<path d="M3 3.5v9c0 1 2.2 1.8 5 1.8s5-.8 5-1.8v-9M3 8c0 1 2.2 1.8 5 1.8s5-.8 5-1.8" />
		</>
	),
	key: (
		<>
			<circle cx="5.5" cy="10.5" r="3" />
			<path d="m7.6 8.4 5.9-5.9M11.5 4.5l1.5 1.5" />
		</>
	),
	spark: (
		<path d="M8 1.5v4M8 10.5v4M1.5 8h4M10.5 8h4M3.4 3.4l2.4 2.4M10.2 10.2l2.4 2.4M3.4 12.6l2.4-2.4M10.2 5.8l2.4-2.4" />
	),
	box: <path d="M2 5 8 2l6 3v6l-6 3-6-3zM2 5l6 3 6-3M8 8v6" />,
	out: <path d="M9.5 2.5h4v4M13.5 2.5 7.5 8.5M11.5 9.5v4h-9v-9h4" />,
	tool: (
		<path d="M10.2 2.3a3.2 3.2 0 0 0-3.9 4.3L2.4 10.5a1.3 1.3 0 0 0 1.9 1.9l3.9-3.9a3.2 3.2 0 0 0 4.3-3.9l-2 2-1.7-.4-.4-1.7z" />
	),
	book: <path d="M3 2.5h7.5a2 2 0 0 1 2 2v9H5a2 2 0 0 1-2-2zM3 11.5a2 2 0 0 1 2-2h7.5M6 5.5h4" />,
	doc: <path d="M4 1.8h5.5L12.5 5v9.2H4zM9.5 1.8V5h3M6 8h4.5M6 10.5h4.5" />,
	exit: <path d="M6.5 2.5h-4v11h4M10.5 5l3 3-3 3M13.5 8h-7" />,
	moon: <path d="M13 9.5A5.5 5.5 0 1 1 6.5 3a4.5 4.5 0 0 0 6.5 6.5z" />,
};

export function AdminShell({
	children,
	organisation,
	label,
	email,
	connectionsEnvManaged,
	platformAdmin = false,
	initialTheme = 'dark',
}: {
	initialTheme?: 'dark' | 'light';
	children: ReactNode;
	organisation: string;
	label: string | null;
	email: string;
	connectionsEnvManaged: boolean;
	platformAdmin?: boolean;
}) {
	const pathname = usePathname() ?? '';
	const tenant = useTenant();
	const [signingOut, setSigningOut] = useState(false);
	// from the server (the layout read the cookie), so the first render matches on both sides
	const [theme, setTheme] = useState<'dark' | 'light'>(initialTheme);
	const toggleTheme = () => {
		const next = theme === 'dark' ? 'light' : 'dark';
		document.cookie = `ff_theme=${next}; path=/; max-age=31536000; samesite=lax`;
		document.documentElement.dataset.theme = next;
		setTheme(next);
	};
	const leave = async () => {
		setSigningOut(true);
		await signOut();
		// a full navigation, so the layout runs again without a session
		// eslint-disable-next-line @next/next/no-location-assign-relative-destination -- a hard navigation is the point here
		window.location.assign('/login');
	};
	const icon = (k: string) => (
		<svg viewBox="0 0 16 16" width="15" height="15" aria-hidden>
			<g
				fill="none"
				stroke="currentColor"
				strokeWidth="1.4"
				strokeLinecap="round"
				strokeLinejoin="round"
			>
				{ICON[k]}
			</g>
		</svg>
	);
	const all = adminNavGroups(connectionsEnvManaged, legacyFpaOn(tenant), platformAdmin);
	// the group of the page on screen is open; any other group opens when the person opens it
	const active = adminNavActiveGroup(all, pathname);
	const [toggled, setToggled] = useState<Record<string, boolean>>({});
	const navRef = useRef<HTMLElement>(null);
	// on a narrow screen the sidebar is a horizontal strip: bring the page's own item into view
	useEffect(() => {
		navRef.current
			?.querySelector('[aria-current="page"]')
			?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
	}, [pathname]);
	return (
		<div className={`${styles.shell} ff-topbar-glass ff-accent-pink`}>
			<aside className={styles.side} aria-label="Admin">
				<div className={styles.brand}>
					<FrontierLogo size={35} />
					<span className={styles.brandText}>
						<small>{label ?? organisation} · Admin</small>
					</span>
				</div>
				<nav
					className={styles.nav}
					aria-label="Admin sections"
					onKeyDown={navKeys}
					ref={navRef}
				>
					{all.map((g) => {
						if (g.items.length === 1) {
							const i = g.items[0];
							const here = adminNavItemOn(pathname, i);
							return (
								<div key={g.key} className={styles.group}>
									<Link
										href={i.href}
										className={here ? styles.itemOn : styles.item}
										aria-current={here ? 'page' : undefined}
									>
										{icon(g.icon)}
										{g.title}
									</Link>
								</div>
							);
						}
						const open = toggled[g.key] ?? g.key === active;
						const id = `admin-nav-${g.key}`;
						return (
							<div key={g.key} className={styles.group}>
								<button
									type="button"
									className={
										g.key === active ? styles.groupHeadOn : styles.groupHead
									}
									aria-expanded={open}
									aria-controls={id}
									onClick={() => setToggled((t) => ({ ...t, [g.key]: !open }))}
									onKeyDown={(e) => {
										if (e.key === 'ArrowRight' && !open)
											setToggled((t) => ({ ...t, [g.key]: true }));
										if (e.key === 'ArrowLeft' && open)
											setToggled((t) => ({ ...t, [g.key]: false }));
									}}
								>
									{icon(g.icon)}
									<span className={styles.groupLabel}>{g.title}</span>
									<svg
										viewBox="0 0 16 16"
										width="12"
										height="12"
										aria-hidden
										className={open ? styles.caretOpen : styles.caret}
									>
										<path
											d="m6 4 4 4-4 4"
											fill="none"
											stroke="currentColor"
											strokeWidth="1.5"
											strokeLinecap="round"
											strokeLinejoin="round"
										/>
									</svg>
								</button>
								<div id={id} className={styles.groupItems} hidden={!open}>
									{g.items.map((i) => {
										const here = adminNavItemOn(pathname, i);
										return (
											<Link
												key={i.href}
												href={i.href}
												className={here ? styles.itemOn : styles.item}
												aria-current={here ? 'page' : undefined}
											>
												{i.label}
											</Link>
										);
									})}
								</div>
							</div>
						);
					})}
				</nav>
				<div className={styles.foot}>
					{/* the app has its own frame: a full navigation, so the layout draws it */}
					<a href="/chat" className={styles.item}>
						<svg viewBox="0 0 16 16" width="15" height="15" aria-hidden>
							<g
								fill="none"
								stroke="currentColor"
								strokeWidth="1.4"
								strokeLinecap="round"
								strokeLinejoin="round"
							>
								{ICON.out}
							</g>
						</svg>
						Open Frontier Finance
					</a>
					<button type="button" className={styles.item} onClick={toggleTheme}>
						{icon('moon')}
						{theme === 'dark' ? 'Light theme' : 'Dark theme'}
					</button>
					<button
						type="button"
						className={styles.item}
						onClick={() => void leave()}
						disabled={signingOut}
					>
						{icon('exit')}
						{signingOut ? 'Signing out…' : 'Sign out'}
					</button>
					<p className={styles.who} title={email}>
						{email}
					</p>
				</div>
			</aside>
			<main className={styles.sheet}>{children}</main>
		</div>
	);
}
