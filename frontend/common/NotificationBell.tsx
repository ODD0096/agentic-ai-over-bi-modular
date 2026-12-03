/* The bell in the top bar (Harness V3.1 H5, FF-H5-01): the person's own in-app notifications — a Chief of Staff answer
   that became ready while they were away, a question it waits on, a run that could not finish, and Work's own — newest
   first, unread marked. A click marks it read and opens where it belongs: the original conversation or the work item.
   Nothing here says "ready" on its own: the API writes a ready notification only once the answer is stored. */

'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import { workApi } from '@/components/work/api';
import type { WorkNotification } from '@/components/work/types';

const POLL_MS = 60_000;
/** fired when notifications change elsewhere (the chat marked an answer seen): the bell reloads */
export const NOTIFICATIONS_CHANGED = 'ff-notifications-changed';

const when = (iso: string): string => {
	const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
	if (s < 60) return 'just now';
	if (s < 3600) return `${Math.floor(s / 60)} min ago`;
	if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
	return new Date(iso).toLocaleDateString('en', { day: 'numeric', month: 'short' });
};

const BellIcon = () => (
	<svg
		viewBox="0 0 24 24"
		width="20"
		height="20"
		fill="none"
		stroke="currentColor"
		strokeWidth="1.7"
		strokeLinecap="round"
		strokeLinejoin="round"
		aria-hidden
	>
		<path d="M10 5a2 2 0 1 1 4 0a7 7 0 0 1 4 6v3a4 4 0 0 0 2 3h-16a4 4 0 0 0 2 -3v-3a7 7 0 0 1 4 -6" />
		<path d="M9 17v1a3 3 0 0 0 6 0v-1" />
	</svg>
);

export const NotificationBell = () => {
	const router = useRouter();
	const [open, setOpen] = useState(false);
	const [items, setItems] = useState<WorkNotification[]>([]);
	const [unread, setUnread] = useState(0);
	const [failed, setFailed] = useState(false);
	const root = useRef<HTMLDivElement>(null);

	const load = useCallback(() => {
		workApi
			.notifications()
			.then((d) => {
				setItems(d.notifications);
				setUnread(d.unread);
				setFailed(false);
			})
			.catch(() => setFailed(true));
	}, []);

	useEffect(() => {
		load();
		const t = setInterval(load, POLL_MS);
		window.addEventListener('focus', load);
		window.addEventListener(NOTIFICATIONS_CHANGED, load);
		return () => {
			clearInterval(t);
			window.removeEventListener('focus', load);
			window.removeEventListener(NOTIFICATIONS_CHANGED, load);
		};
	}, [load]);

	// a click outside or Escape closes the list (as the account menu)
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

	const openOne = (n: WorkNotification) => {
		setOpen(false);
		if (!n.read_at) {
			setItems((xs) =>
				xs.map((x) => (x.id === n.id ? { ...x, read_at: new Date().toISOString() } : x)),
			);
			setUnread((u) => Math.max(0, u - 1));
			void workApi.notificationRead(n.id).catch(() => load());
		}
		if (n.href) router.push(n.href);
	};

	const readAll = () => {
		setItems((xs) =>
			xs.map((x) => (x.read_at ? x : { ...x, read_at: new Date().toISOString() })),
		);
		setUnread(0);
		void workApi.notificationsRead().catch(() => load());
	};

	return (
		<div className="ff-umenu" ref={root}>
			<button
				type="button"
				onClick={() => {
					setOpen((x) => !x);
					if (!open) load();
				}}
				aria-haspopup="menu"
				aria-expanded={open}
				aria-label={unread ? `Notifications, ${unread} unread` : 'Notifications'}
				className="relative grid h-[34px] w-[34px] place-items-center rounded-full text-[var(--ff-fg)] transition active:scale-[0.94]"
			>
				<BellIcon />
				{unread > 0 && (
					<span className="absolute -end-1 -top-1 grid h-[18px] min-w-[18px] place-items-center rounded-full bg-[var(--ff-accent)] px-1 text-[11px] font-semibold text-[var(--ff-on-accent,#1c1c1f)]">
						{unread > 9 ? '9+' : unread}
					</span>
				)}
			</button>
			{open && (
				<div
					className="ff-umenu-panel !w-[min(360px,calc(100vw-32px))] max-sm:!fixed max-sm:!start-4 max-sm:!end-4 max-sm:!top-[84px] max-sm:!w-auto"
					role="menu"
					aria-label="Notifications"
				>
					<div className="flex items-center justify-between px-3 pt-2 pb-1">
						<p className="ff-umenu-head !m-0">Notifications</p>
						{unread > 0 && (
							<button
								type="button"
								onClick={readAll}
								className="text-xs text-[var(--ff-fg-muted)] hover:text-[var(--ff-fg)]"
							>
								Mark all read
							</button>
						)}
					</div>
					<div className="max-h-[min(420px,calc(var(--ff-dvh,100dvh)-140px))] overflow-y-auto">
						{failed && items.length === 0 ? (
							<p className="px-3 py-4 text-sm text-[var(--ff-fg-muted)]">
								Notifications could not be loaded.
							</p>
						) : items.length === 0 ? (
							<p className="px-3 py-4 text-sm text-[var(--ff-fg-muted)]">
								Nothing new.
							</p>
						) : (
							items.map((n) => (
								<button
									key={n.id}
									type="button"
									role="menuitem"
									onClick={() => openOne(n)}
									className="ff-umenu-item !flex w-full items-start gap-2 text-start"
								>
									<span
										aria-hidden
										className={`mt-[7px] h-2 w-2 shrink-0 rounded-full ${n.read_at ? 'bg-transparent' : 'bg-[var(--ff-accent)]'}`}
									/>
									<span className="min-w-0 flex-1">
										<span
											className={`block text-sm leading-snug ${n.read_at ? 'text-[var(--ff-fg-muted)]' : 'font-medium'}`}
										>
											{n.body}
										</span>
										<span className="block text-xs text-[var(--ff-fg-muted)]">
											{when(n.created_at)}
										</span>
									</span>
								</button>
							))
						)}
					</div>
				</div>
			)}
		</div>
	);
};
