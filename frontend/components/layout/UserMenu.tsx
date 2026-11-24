// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import { signOut, useSession } from '@/auth/auth-client';
import { userCan } from '@/auth/permissions';
import { usePreferences } from '@core/store';
import { personName } from '@lib/personName';

const ZOOMS = [
	['80', '80%'],
	['90', '90%'],
	['100', '100%'],
] as const;
const TEXTS = [
	['s', 'Small'],
	['m', 'Medium'],
	['l', 'Large'],
] as const;

/** The profile menu: a glass panel with who you are, your account, tools and (for administrators) administration,
    the theme as a Light/Dark switch, the language, and signing out. */
export const UserMenu = ({ version, lang = 'en' }: { version?: string; lang?: 'en' | 'ar' }) => {
	// the theme, scale, text size and language live in the preferences store (core/store), which keeps their cookies
	const theme = usePreferences((s) => s.theme);
	const setTheme = usePreferences((s) => s.setTheme);
	const zoom = usePreferences((s) => s.zoom);
	const setZoom = usePreferences((s) => s.setZoom);
	const text = usePreferences((s) => s.text);
	const setText = usePreferences((s) => s.setText);
	const setLanguage = usePreferences((s) => s.setLanguage);
	const { data } = useSession();
	const router = useRouter();
	const [signingOut, setSigningOut] = useState(false);
	const [open, setOpen] = useState(false);
	const root = useRef<HTMLDivElement>(null);
	// a click outside or Escape closes the menu
	useEffect(() => {
		if (!open) return;
		const down = (e: PointerEvent) => {
			if (!root.current?.contains(e.target as Node)) setOpen(false);
		};
		const key = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false);
		document.addEventListener('pointerdown', down, true);
		window.addEventListener('keydown', key);
		return () => {
			document.removeEventListener('pointerdown', down, true);
			window.removeEventListener('keydown', key);
		};
	}, [open]);

	if (!data) return null;

	const { user } = data;
	// the person's name, never their e-mail (UI/UX audit H2)
	const fullName = personName(user.name, user.email);
	const initial = (fullName || '?').charAt(0).toUpperCase();
	// The platform role as words (UI/UX audit AD13): administrators manage the organisation, members work in it.
	const roleLabel = user.role
		? String(user.role) === 'admin'
			? 'Administrator'
			: 'Member'
		: null;

	const isAdmin = String(user.role ?? '') === 'admin';
	const canManageTokens = userCan(
		{ id: user.id, role: user.role ?? null },
		{ apiToken: ['manage'] },
	);

	const handleSignOut = async () => {
		setSigningOut(true);
		await signOut();
		// Hard navigation so the root layout re-runs server-side without a
		// session and drops the app shell (NavRail / top bar).
		// eslint-disable-next-line @next/next/no-location-assign-relative-destination -- a full reload drops the app shell
		window.location.href = '/login';
	};

	const go = (href: string) => {
		setOpen(false);
		router.push(href);
	};
	const groups: { title: string; items: { label: string; onClick: () => void }[] }[] = [
		{
			title: 'Account',
			items: [
				{ label: 'Personalization', onClick: () => go('/personalize') },
				...(canManageTokens
					? [{ label: 'API tokens', onClick: () => go('/account/api-tokens') }]
					: []),
			],
		},
		{
			title: 'Tools',
			items: [
				{ label: 'Plugins', onClick: () => go('/plugins') },
				{ label: 'Tests', onClick: () => go('/tests') },
				{ label: 'Models', onClick: () => go('/models') },
				{ label: 'Data model', onClick: () => go('/data-model') },
			],
		},
		...(isAdmin
			? [
					{
						title: 'Administration',
						items: [
							{ label: 'Analytics', onClick: () => go('/analytics') },
							{
								label: 'Admin console',
								// the console has its own frame, drawn by the layout: a full navigation
								// eslint-disable-next-line @next/next/no-location-assign-relative-destination
								onClick: () => window.location.assign('/admin'),
							},
						],
					},
				]
			: []),
	];

	return (
		<div className="ff-umenu" ref={root}>
			<button
				type="button"
				className="ff-umenu-trigger"
				onClick={() => setOpen((x) => !x)}
				aria-haspopup="menu"
				aria-expanded={open}
				aria-label="User menu"
			>
				{initial}
			</button>
			{open ? (
				<div className="ff-umenu-panel" role="menu" aria-label="Your account">
					<div className="ff-umenu-who">
						<span className="ff-umenu-avatar" aria-hidden>
							{initial}
						</span>
						<span className="ff-umenu-id">
							<b>{fullName}</b>
							<span>
								{[roleLabel, version ? `Version ${version}` : null]
									.filter(Boolean)
									.join(' · ')}
							</span>
						</span>
					</div>
					{groups.map((g) => (
						<div
							key={g.title}
							className="ff-umenu-group"
							role="group"
							aria-label={g.title}
						>
							<p className="ff-umenu-head">{g.title}</p>
							{g.items.map((i) => (
								<button
									key={i.label}
									type="button"
									role="menuitem"
									className="ff-umenu-item"
									onClick={i.onClick}
								>
									{i.label}
								</button>
							))}
						</div>
					))}
					<div className="ff-umenu-group" role="group" aria-label="Appearance">
						<p className="ff-umenu-head">Appearance</p>
						<div className="ff-umenu-seg" role="radiogroup" aria-label="Theme">
							{(['light', 'dark'] as const).map((t) => (
								<button
									key={t}
									type="button"
									role="radio"
									aria-checked={theme === t}
									className={theme === t ? 'ff-umenu-segOn' : ''}
									onClick={() => {
										setTheme(t);
									}}
								>
									{t === 'light' ? 'Light' : 'Dark'}
								</button>
							))}
						</div>
						<div className="ff-umenu-seg" role="radiogroup" aria-label="Scale">
							{ZOOMS.map(([v, l]) => (
								<button
									key={v}
									type="button"
									role="radio"
									aria-checked={zoom === v}
									className={zoom === v ? 'ff-umenu-segOn' : ''}
									onClick={() => {
										setZoom(v);
									}}
								>
									{l}
								</button>
							))}
						</div>
						<div className="ff-umenu-seg" role="radiogroup" aria-label="Text size">
							{TEXTS.map(([v, l]) => (
								<button
									key={v}
									type="button"
									role="radio"
									aria-checked={text === v}
									className={text === v ? 'ff-umenu-segOn' : ''}
									onClick={() => {
										setText(v);
									}}
								>
									{l}
								</button>
							))}
						</div>
						<button
							type="button"
							role="menuitem"
							className="ff-umenu-item"
							onClick={() => setLanguage(lang === 'ar' ? 'en' : 'ar')}
						>
							{lang === 'ar' ? 'English' : 'العربية'}
						</button>
					</div>
					<button
						type="button"
						role="menuitem"
						className="ff-umenu-item ff-umenu-out"
						disabled={signingOut}
						onClick={() => void handleSignOut()}
					>
						{signingOut ? 'Signing out…' : 'Sign out'}
					</button>
				</div>
			) : null}
		</div>
	);
};
