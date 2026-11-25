// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

/* The app's sidebar: Home at the top (the person's cockpit), then Ask, Analyse and Work, as in ChatGPT and Linear,
   and Settings at the bottom. The screens of the data model (Discovery, Terms, Analysis, Exploration) sit under Settings →
   Data model. A pill of icons, centred on the left; pointing at it opens it with its labels over the page,
   and it closes again when the pointer leaves. Always icons on a phone. */

import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { Icon, IconName } from '@/common/icons';
import { useDashboardHome, useTenant } from '@lib/tenant/context';
import { workItemsBrowserService } from '@core/services/browser/workItems';

type NavItem = {
	icon: IconName;
	href: string;
	label: string;
	/** other routes that count as this item (a page belongs to Spaces) */
	also?: string[];
	adminOnly?: boolean;
	children?: NavItem[];
	/** a small count beside the item: tasks waiting for your review */
	badge?: 'review';
	/** only for organisations that use this module (its tools still read that module's data) */
	module?: string;
};
type NavGroup = { id: string; label: string; items: NavItem[]; bottom?: boolean };

const GROUPS: NavGroup[] = [
	// Home first: the person's cockpit (their priorities, decisions, projects and tasks)
	{
		id: 'home',
		label: 'AI Cockpit',
		items: [
			{ icon: IconName.Discovery, href: '/home', label: 'AI Cockpit' },
			{ icon: IconName.ChatBubble, href: '/chat', label: 'Chief of Staff' },
		],
	},
	// what the numbers say: dashboards and forecasts
	{
		id: 'analyse',
		label: 'Analyse',
		items: [
			{
				icon: IconName.ChartLine,
				href: '/dashboards',
				label: 'Dashboards',
				// owner, 13 Nov 2026: no Forecasts or Widget library item — approved forecasts are widgets, and the
				// widget library opens where a widget is picked (a custom dashboard, the AI Cockpit)
				also: ['/dashboards', '/forecasts', '/widgets'],
			},
		],
	},
	// the work people do together
	{
		id: 'work',
		label: 'Work',
		items: [
			{
				icon: IconName.Check,
				href: '/work',
				// one name for one page (screen audit 20 Nov 2026: Work / "Agent tasks" / "Task Cockpit")
				label: 'Work',
				badge: 'review',
				// the old agent task list (/tasks) is folded into Work (owner, 12 Nov 2026)
				also: ['/work/cockpit', '/work/items', '/tasks'],
			},
			{
				icon: IconName.Schema,
				href: '/projects',
				label: 'Workspaces',
				also: ['/processes'],
			},
			// was "Spaces", too close to Workspaces (screen audit 20 Nov 2026); the route stays
			{ icon: IconName.Users, href: '/spaces', label: 'Canvas', also: ['/pages'] },
			{
				icon: IconName.Lightning,
				href: '/automations',
				label: 'Automations',
				also: ['/reports'],
			},
		],
	},
	// where the figures come from
	{
		id: 'data',
		label: 'Data',
		items: [
			{ icon: IconName.Database, href: '/data', label: 'Data catalog' },
			{ icon: IconName.Connection, href: '/exploration', label: 'Ontology explorer' },
		],
	},
];

const matches = (path: string, item: NavItem): boolean =>
	[item.href, ...(item.also ?? [])].some((h) => path === h || path.startsWith(`${h}/`)) ||
	!!item.children?.some((c) => matches(path, c));

/** How many of your items wait for your review or decision: read on each page change and every minute. */
function useReviewCount(pathname: string, enabled: boolean): number {
	const [n, setN] = useState(0);
	useEffect(() => {
		if (!enabled) return;
		let alive = true;
		// the unified inbox (canonical and legacy work, each once): what waits for review or a decision
		const read = () =>
			workItemsBrowserService
				.getReviewCount()
				.then((r) =>
					r.ok ? (r.json() as Promise<{ counts?: Record<string, number> }>) : null,
				)
				.then((d) => alive && d?.counts && setN(d.counts.review ?? 0))
				.catch(() => undefined);
		void read();
		const t = setInterval(read, 60_000);
		return () => {
			alive = false;
			clearInterval(t);
		};
	}, [pathname, enabled]);
	return enabled ? n : 0;
}

export const NavRail = ({ isAdmin = false }: { isAdmin?: boolean }) => {
	const pathname = usePathname() ?? '';
	// the organisation's dashboards (one engine for every organisation)
	const dashHome = useDashboardHome();
	const tenant = useTenant();
	const review = useReviewCount(pathname, true);
	// always the pill of icons, centred on the left; pointing at it opens it with labels over the page
	const collapsed = true;
	const [openModel, setOpenModel] = useState<boolean | null>(null);
	// collapsed: the pill opens over the page while the pointer is on it, and closes again when it leaves
	const [peek, setPeek] = useState(false);
	const leaveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
	const enter = () => {
		if (leaveTimer.current) clearTimeout(leaveTimer.current);
		if (collapsed && window.matchMedia('(min-width: 768px) and (hover: hover)').matches)
			setPeek(true);
	};
	const leave = () => {
		if (leaveTimer.current) clearTimeout(leaveTimer.current);
		leaveTimer.current = setTimeout(() => setPeek(false), 180);
	};
	const small = collapsed && !peek;

	const link = (item: NavItem, nested = false) => {
		const active =
			matches(pathname, item) &&
			!(item.children && item.children.some((c) => matches(pathname, c)) && !small);
		return (
			<Link
				key={item.href}
				href={item.href === '/dashboards' ? dashHome : item.href}
				title={small ? item.label : undefined}
				aria-label={
					item.badge === 'review' && review > 0
						? `${item.label}, ${review} waiting for your review`
						: item.label
				}
				aria-current={active ? 'page' : undefined}
				className={`ff-nav-item ${active ? 'ff-nav-on' : ''} ${nested ? 'ff-nav-nested' : ''}`}
			>
				<Icon name={item.icon} className="h-[18px] w-[18px] shrink-0" />
				<span className="ff-nav-label">{item.label}</span>
				{item.badge === 'review' && review > 0 && (
					<span
						className="ff-nav-badge"
						aria-label={`${review} waiting for your review`}
						title={`${review} waiting for your review`}
					>
						{review > 99 ? '99+' : review}
					</span>
				)}
			</Link>
		);
	};

	const group = (g: NavGroup) => {
		const items = g.items.filter(
			(i) =>
				(!i.adminOnly || isAdmin) &&
				(!i.module || (tenant?.modules ?? []).includes(i.module)),
		);
		return (
			<div
				key={g.id}
				className={`ff-nav-group ${g.bottom ? 'ff-nav-bottom' : ''}`}
				role="group"
				aria-label={g.label}
			>
				<p className="ff-nav-head" aria-hidden>
					{g.label}
				</p>
				{items.map((item) => {
					if (!item.children || small) return link(item);
					const inModel =
						item.children.some((c) => matches(pathname, c)) ||
						pathname.startsWith(item.href);
					const open = openModel ?? inModel;
					return (
						<div key={item.href}>
							{/* on a phone the item opens its overview page; on a desk it folds its screens open */}
							<Link
								href={item.href}
								className={`ff-nav-item ff-nav-phone ${matches(pathname, item) ? 'ff-nav-on' : ''}`}
								title={item.label}
								aria-label={item.label}
							>
								<Icon name={item.icon} className="h-[18px] w-[18px] shrink-0" />
							</Link>
							<button
								type="button"
								className={`ff-nav-item ff-nav-desk ${pathname === item.href ? 'ff-nav-on' : ''}`}
								aria-expanded={open}
								onClick={() => setOpenModel(!open)}
							>
								<Icon name={item.icon} className="h-[18px] w-[18px] shrink-0" />
								<span className="ff-nav-label">{item.label}</span>
								<span
									className={`ff-nav-chevron ${open ? 'ff-nav-chevron-open' : ''}`}
									aria-hidden
								>
									›
								</span>
							</button>
							{open && (
								<div className="ff-nav-children">
									{item.children.map((c) => link(c, true))}
								</div>
							)}
						</div>
					);
				})}
			</div>
		);
	};

	const nav = (
		<nav
			className={`ff-nav ${small ? 'ff-nav-collapsed' : ''} ${collapsed ? 'ff-nav-float' : ''} ${peek ? 'ff-nav-peek' : ''}`}
			aria-label="Main"
			onMouseEnter={enter}
			onMouseLeave={leave}
			onFocus={enter}
			onBlur={(e) => {
				if (!e.currentTarget.contains(e.relatedTarget as Node | null)) leave();
			}}
		>
			<div className="ff-nav-scroll">{GROUPS.map(group)}</div>
		</nav>
	);
	// collapsed, the nav floats in a fixed slot so opening it over the page moves nothing. Below 768px the rail gives
	// way to the bottom tab bar (audit M1), so the page keeps the phone's whole width.
	const items = GROUPS.flatMap((g) => g.items).filter(
		(i) =>
			(!i.adminOnly || isAdmin) && (!i.module || (tenant?.modules ?? []).includes(i.module)),
	);
	return (
		<>
			{collapsed ? <div className="ff-nav-slot max-md:!hidden">{nav}</div> : nav}
			<PhoneTabBar items={items} pathname={pathname} dashHome={dashHome} review={review} />
		</>
	);
};

/** The four destinations a phone shows in the tab bar; the rest sit under More. */
const PHONE_TABS = ['/home', '/dashboards', '/work', '/chat'];

/** Phones (below 768px): a glass tab bar at the bottom with four items and More, which opens the rest as a sheet. Its
    layers (55-57) stay below the app's dialogs (60 and up), so a dialog's buttons are never hidden behind the bar. */
const PhoneTabBar = ({
	items,
	pathname,
	dashHome,
	review,
}: {
	items: NavItem[];
	pathname: string;
	dashHome: string;
	review: number;
}) => {
	const [more, setMore] = useState(false);
	const sheet = useRef<HTMLDivElement | null>(null);
	const tabs = PHONE_TABS.map((h) => items.find((i) => i.href === h)).filter(
		(i): i is NavItem => !!i,
	);
	const rest = items.filter((i) => !PHONE_TABS.includes(i.href));
	const restActive = rest.some((i) => matches(pathname, i));
	// a new page closes the sheet (the sheet remembers the page it opened on); Escape closes it too
	const [openedOn, setOpenedOn] = useState(pathname);
	if (more && openedOn !== pathname) {
		setMore(false);
		setOpenedOn(pathname);
	}
	useEffect(() => {
		if (!more) return;
		const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setMore(false);
		window.addEventListener('keydown', onKey);
		sheet.current?.querySelector<HTMLElement>('a')?.focus();
		return () => window.removeEventListener('keydown', onKey);
	}, [more]);
	const tabClass = (on: boolean) =>
		`relative flex min-h-[48px] min-w-[44px] flex-1 flex-col items-center justify-center gap-0.5 rounded-2xl text-[11px] leading-tight ${
			on ? 'font-semibold text-[var(--ff-fg)]' : 'text-[var(--ff-fg-muted)]'
		}`;
	const dot = (on: boolean) =>
		on ? (
			<span
				aria-hidden
				className="absolute top-1 h-1.5 w-1.5 rounded-full bg-[var(--ff-accent)]"
			/>
		) : null;
	return (
		<div className="md:hidden">
			{more && (
				<>
					<button
						type="button"
						aria-label="Close the menu"
						className="fixed inset-0 z-[55] bg-black/20"
						onClick={() => setMore(false)}
					/>
					<div
						ref={sheet}
						id="ff-phone-more"
						role="dialog"
						aria-label="More"
						className="fixed inset-x-3 z-[56] max-h-[calc(var(--ff-dvh)-140px)] overflow-y-auto rounded-[28px] border border-white/60 bg-[var(--ff-glass)] p-2 shadow-[0_22px_44px_-22px_rgba(20,20,30,.35)] backdrop-blur-xl"
						style={{ bottom: 'calc(76px + env(safe-area-inset-bottom))' }}
					>
						{rest.map((i) => {
							const on = matches(pathname, i);
							return (
								<Link
									key={i.href}
									href={i.href === '/dashboards' ? dashHome : i.href}
									aria-current={on ? 'page' : undefined}
									className={`flex min-h-[44px] items-center gap-3 rounded-2xl px-3 text-sm ${
										on
											? 'bg-[var(--ff-hover-strong)] font-semibold text-[var(--ff-fg)]'
											: 'text-[var(--ff-fg)]'
									}`}
								>
									<Icon name={i.icon} className="h-[18px] w-[18px] shrink-0" />
									{i.label}
								</Link>
							);
						})}
					</div>
				</>
			)}
			<nav
				aria-label="Main"
				className="fixed inset-x-2 z-[57] flex items-stretch gap-1 rounded-[26px] border border-white/60 bg-[var(--ff-glass)] p-1.5 shadow-[0_22px_44px_-22px_rgba(20,20,30,.35)] backdrop-blur-xl"
				style={{ bottom: 'calc(8px + env(safe-area-inset-bottom))' }}
			>
				{tabs.map((i) => {
					const on = matches(pathname, i);
					return (
						<Link
							key={i.href}
							href={i.href === '/dashboards' ? dashHome : i.href}
							aria-current={on ? 'page' : undefined}
							aria-label={
								i.badge === 'review' && review > 0
									? `${i.label}, ${review} waiting for your review`
									: undefined
							}
							className={tabClass(on)}
						>
							{dot(on)}
							<Icon name={i.icon} className="h-[18px] w-[18px] shrink-0" />
							<span className="max-w-full truncate px-0.5">
								{i.href === '/home' ? 'Cockpit' : i.label}
							</span>
							{i.badge === 'review' && review > 0 && (
								<span
									aria-hidden
									className="absolute top-1 right-[calc(50%-20px)] min-w-[16px] rounded-full bg-[var(--ff-solid)] px-1 text-center text-[10px] leading-4 text-[var(--ff-on-solid)]"
								>
									{review > 99 ? '99+' : review}
								</span>
							)}
						</Link>
					);
				})}
				<button
					type="button"
					aria-expanded={more}
					aria-controls="ff-phone-more"
					className={tabClass(more || restActive)}
					onClick={() => {
						setOpenedOn(pathname);
						setMore((m) => !m);
					}}
				>
					{dot(restActive)}
					<span aria-hidden className="text-lg leading-[18px]">
						⋯
					</span>
					<span>More</span>
				</button>
			</nav>
		</div>
	);
};
