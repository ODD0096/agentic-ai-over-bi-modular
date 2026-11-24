// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

/* The Settings menu: grouped, quiet sections (data, people, assistant, predictions, transfer) in an inset list on a
   light grey surface. The current page is marked by a soft fill and its own colour, not a heavy box. */

import Link from 'next/link';
import { usePathname } from 'next/navigation';

type NavItem = { label: string; href: string; exact?: boolean };
type NavGroup = { title: string; items: NavItem[] };

export type SettingsNavProps = {
	/**
	 * Connections come from the CONNECTION_STRINGS env var, so they are fixed by
	 * config and the section is dropped. Resolved by the server layout rather
	 * than fetched here: a client-side lookup rendered the link for as long as
	 * the request took, then took it away again.
	 */
	connectionsEnvManaged: boolean;
};

function groups(connectionsEnvManaged: boolean): NavGroup[] {
	return [
		{
			title: 'Data',
			items: [
				...(connectionsEnvManaged
					? []
					: [{ label: 'Connections', href: '/settings/connections' }]),
				{ label: 'Zones', href: '/settings/zones' },
				{ label: 'Tags', href: '/settings/tags' },
				{ label: 'Rules', href: '/settings/rules' },
				{ label: 'Sensitive data (PII)', href: '/settings/pii' },
				{ label: 'Semantic input', href: '/settings/semantic-input' },
				{ label: 'Semantic compilation', href: '/settings/semantic-compilation' },
			],
		},
		{
			title: 'Dashboards',
			items: [{ label: 'Modules and access', href: '/admin/dashboards' }],
		},
		{
			title: 'People and access',
			items: [
				{ label: 'Users', href: '/settings/users' },
				{ label: 'Single sign-on', href: '/settings/sso' },
			],
		},
		{
			title: 'Assistant',
			items: [{ label: 'Agent settings', href: '/settings/agent-settings' }],
		},
		{
			title: 'Predictive Intelligence',
			items: [
				{ label: 'New predictions', href: '/settings/predictive', exact: true },
				{ label: 'Governance & Monitoring', href: '/settings/predictive/governance' },
			],
		},
		{
			title: 'Transfer',
			items: [{ label: 'Import and export', href: '/settings/import-export' }],
		},
	];
}

// The whole Settings section is admin-only (gated in app/settings/layout.tsx),
// so no per-item role checks are needed here.
export const SettingsNav = ({ connectionsEnvManaged }: SettingsNavProps) => {
	const pathname = usePathname();
	return (
		<nav
			className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto bg-[#f5f5f7] px-3 py-4 dark:bg-zinc-900"
			aria-label="Settings sections"
		>
			{groups(connectionsEnvManaged).map((g) => (
				<div key={g.title} className="flex flex-col gap-1">
					<span className="px-3 text-[11px] font-semibold uppercase tracking-[0.04em] text-zinc-500">
						{g.title}
					</span>
					<div className="overflow-hidden rounded-[14px] bg-white shadow-[0_1px_2px_rgba(0,0,0,0.04)] ring-1 ring-black/[0.05] dark:bg-zinc-950 dark:ring-white/10">
						{g.items.map((item, i) => {
							const selected =
								pathname === item.href ||
								(!item.exact && pathname.startsWith(`${item.href}/`));
							return (
								<Link
									key={item.href}
									href={item.href}
									aria-current={selected ? 'page' : undefined}
									className={`flex min-h-10 items-center justify-between px-3 text-[13.5px] no-underline transition-colors ${
										i ? 'border-t border-black/[0.06] dark:border-white/10' : ''
									} ${
										selected
											? 'bg-[#eceefb] font-semibold text-[var(--ff-accent-text)] dark:bg-violet-950/40 dark:text-violet-200'
											: 'text-[#1d1d1f] hover:bg-zinc-50 dark:text-zinc-200 dark:hover:bg-zinc-900'
									}`}
								>
									{item.label}
									<span
										aria-hidden
										className={
											selected
												? 'text-[var(--ff-accent-text)]'
												: 'text-zinc-300'
										}
									>
										›
									</span>
								</Link>
							);
						})}
					</div>
				</div>
			))}
		</nav>
	);
};
