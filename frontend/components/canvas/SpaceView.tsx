'use client';

/* One space: its pages (search, New ▾ Page), its members and Share. */

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useRef, useState } from 'react';
import {
	canvasApi,
	CanvasError,
	colourOf,
	initials,
	timeAgo,
	type SpaceDetail,
} from '@/lib/canvas/api';
import { ShareDialog } from './PageBits';
import styles from './canvas.module.css';

export function SpaceView({ id }: { id: number }) {
	const router = useRouter();
	const [detail, setDetail] = useState<SpaceDetail | null>(null);
	const [q, setQ] = useState('');
	const [error, setError] = useState<string | null>(null);
	const [menu, setMenu] = useState(false);
	const [share, setShare] = useState(false);
	const [view, setView] = useState<'list' | 'grid'>('list');
	const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

	const load = (query: string) =>
		canvasApi
			.space(id, query)
			.then(setDetail)
			.catch((e: unknown) =>
				setError(
					e instanceof CanvasError && e.status === 404
						? 'This canvas does not exist, or you are not a member.'
						: 'This canvas could not be opened.',
				),
			);
	useEffect(() => {
		load('');
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [id]);

	const search = (v: string) => {
		setQ(v);
		if (timer.current) clearTimeout(timer.current);
		timer.current = setTimeout(() => load(v), 250);
	};
	const newPage = () => {
		setMenu(false);
		canvasApi
			.createPage(id)
			.then((p) => router.push(`/pages/${p.id}`))
			.catch((e: unknown) =>
				setError(e instanceof Error ? e.message : 'The page was not made'),
			);
	};

	if (error)
		return (
			<div className={styles.page}>
				<div className={styles.pageInner}>
					<p className={styles.errMsg}>{error}</p>
					<Link href="/spaces" className={styles.link}>
						Back to Canvas
					</Link>
				</div>
			</div>
		);
	if (!detail)
		return (
			<div className={styles.page}>
				<div className={styles.pageInner}>
					<div className={styles.cardSkel} />
				</div>
			</div>
		);
	const canEdit = detail.role !== 'viewer';

	return (
		<div className={styles.page}>
			<div className={styles.pageInner}>
				<nav className={styles.crumbs} aria-label="Breadcrumb">
					<Link href="/spaces">Canvas</Link>
				</nav>
				<header className={styles.listHead}>
					<div>
						<h1
							className={styles.h1Space}
							data-no-translate={detail.space.personal ? undefined : ''}
						>
							{detail.space.name}
						</h1>
						<div className={styles.memberRow}>
							{detail.members.slice(0, 6).map((m) => (
								<span
									key={m.user_id}
									className={styles.avatarSm}
									style={{ background: colourOf(`person:${m.user_id}`) }}
									title={`${m.name} · ${m.role}`}
								>
									{initials(m.name)}
								</span>
							))}
							<small className={styles.muted}>
								{detail.space.personal
									? 'Only you'
									: `${detail.members.length} members · you are ${detail.role}`}
							</small>
						</div>
					</div>
					<div className={styles.spaceTools}>
						<div className={styles.viewToggle} role="group" aria-label="View">
							<button
								type="button"
								aria-pressed={view === 'grid'}
								className={view === 'grid' ? styles.segOn : styles.segBtn}
								onClick={() => setView('grid')}
							>
								Grid
							</button>
							<button
								type="button"
								aria-pressed={view === 'list'}
								className={view === 'list' ? styles.segOn : styles.segBtn}
								onClick={() => setView('list')}
							>
								List
							</button>
						</div>
						<input
							className={styles.search}
							type="search"
							placeholder="Search"
							aria-label="Search pages"
							value={q}
							onChange={(e) => search(e.target.value)}
						/>
						<button
							type="button"
							className={styles.ghostSm}
							onClick={() => setShare(true)}
						>
							Share
						</button>
						{canEdit && (
							<div className={styles.newWrap}>
								<button
									type="button"
									className={styles.primary}
									aria-haspopup="menu"
									aria-expanded={menu}
									onClick={() => setMenu((m) => !m)}
								>
									New ▾
								</button>
								{menu && (
									<div className={styles.newMenu} role="menu">
										<button type="button" role="menuitem" onClick={newPage}>
											<span aria-hidden>▤</span> Page
										</button>
										<button type="button" role="menuitem" disabled>
											<span aria-hidden>▦</span> Sheet{' '}
											<small>Coming soon</small>
										</button>
										<button type="button" role="menuitem" disabled>
											<span aria-hidden>▭</span> Slides{' '}
											<small>Coming soon</small>
										</button>
									</div>
								)}
							</div>
						)}
					</div>
				</header>

				{!detail.pages.length ? (
					<div className={styles.empty}>
						<p>{q ? 'No page matches.' : 'No pages yet.'}</p>
						{canEdit && !q && (
							<button type="button" className={styles.primary} onClick={newPage}>
								New page
							</button>
						)}
					</div>
				) : view === 'list' ? (
					<ul className={styles.pageList}>
						<li className={styles.pageListHead} aria-hidden>
							<span>Name</span>
							<span>Last edit</span>
						</li>
						{detail.pages.map((p) => (
							<li key={p.id}>
								<Link href={`/pages/${p.id}`}>
									<span className={styles.pageIcon} aria-hidden>
										▤
									</span>
									<span className={styles.pageName}>
										<b data-no-translate>{p.title}</b>
										{p.excerpt && <small data-no-translate>{p.excerpt}</small>}
									</span>
									<span className={styles.muted}>
										<span data-no-translate>{p.updated_by_name}</span> ·{' '}
										{timeAgo(p.updated_at)}
									</span>
								</Link>
							</li>
						))}
					</ul>
				) : (
					<div className={styles.spaceGrid}>
						{detail.pages.map((p) => (
							<Link key={p.id} href={`/pages/${p.id}`} className={styles.pageCard}>
								<b data-no-translate>{p.title}</b>
								{p.excerpt && <small data-no-translate>{p.excerpt}</small>}
								<span className={styles.muted}>{timeAgo(p.updated_at)}</span>
							</Link>
						))}
					</div>
				)}
			</div>
			{share && (
				<ShareDialog
					spaceId={id}
					personal={detail.space.personal}
					onClose={() => {
						setShare(false);
						load(q);
					}}
				/>
			)}
		</div>
	);
}
