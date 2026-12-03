// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { Breadcrumbs } from '@/common/Breadcrumbs';
import { FrontierLogo } from '@components/brand/FrontierLogo';
import { NotificationBell } from '@/common/NotificationBell';
import { UserMenu } from '@/common/UserMenu';
import { useBreadcrumbs } from '@/contexts/BreadcrumbContext';
import { useAppName, useDashboardHome, useTenant } from '@lib/tenant/context';

export const AppTopBar = ({ version, lang = 'en' }: { version?: string; lang?: 'en' | 'ar' }) => {
	const { items, rightSlot } = useBreadcrumbs();
	const appName = useAppName();
	const home = useDashboardHome();
	const tenant = useTenant();
	// Home's soft glass look reaches up into the bar: the same grey ground, no line, round glass buttons
	// every screen shares the glass look and the one accent (CLAUDE.md design rules)
	const glass = true;
	const pink = true;

	return (
		<header
			className={
				glass
					? 'ff-topbar-glass ff-accent-pink relative flex h-[76px] shrink-0 items-center ps-3 pe-3 sm:ps-4 sm:pe-[40px]'
					: `${pink ? 'ff-accent-pink ' : ''}flex h-[52px] shrink-0 items-center border-b border-zinc-200 bg-white ps-3 pe-3 sm:ps-4 sm:pe-[40px] dark:border-zinc-800 dark:bg-zinc-950`
			}
		>
			<a
				href={home}
				className="me-2 flex shrink-0 items-center gap-2 sm:me-4"
				aria-label={`${appName} home`}
			>
				<FrontierLogo size={58} />
			</a>
			{!glass && tenant?.short_label && (
				<span
					className="ff-tenant-label me-3 hidden md:inline-flex"
					title={tenant.display_name}
				>
					{tenant.short_label}
				</span>
			)}
			{/* on a phone the title is cut to a word and the bottom navigation names the section: the bar keeps its room
			    for the bell and the profile picture (H5) */}
			<div className="flex min-w-0 max-sm:hidden">
				<Breadcrumbs items={items} />
			</div>
			{/* the dashboard toggle bar, in the logo's row on a desk (owner, 18 Nov 2026): DashboardSwitcher draws itself
			    here from 1024 px; on phones and tablets it stays below the bar */}
			<div id="ff-topbar-center" className="ff-topbar-center" />
			<div className="ms-auto flex min-w-0 items-center gap-1.5 sm:gap-3">
				{rightSlot ? <div className="flex items-center gap-2">{rightSlot}</div> : null}
				{/* H5: the person's own notifications (a Chief of Staff answer ready while away, Work's own) */}
				{/* a phone keeps room for the page title and the profile picture: the bell's circle is smaller there */}
				<span
					className={
						glass
							? 'ff-glass-round ff-unzoom max-sm:!h-[38px] max-sm:!w-[38px]'
							: 'ff-unzoom'
					}
				>
					<NotificationBell />
				</span>
				<span className={glass ? 'ff-glass-round ff-unzoom' : 'ff-unzoom'}>
					<UserMenu version={version} lang={lang} />
				</span>
			</div>
		</header>
	);
};
