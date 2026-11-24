'use client';

/* Canvas (route /spaces): your own canvas and the shared canvases you share with colleagues; where you were mentioned; and on the Exports tab
   every file the app made for you (`?tab=exports`). */

import Link from 'next/link';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { useEffect, useRef, useState } from 'react';
import { PageHeader } from '@/components/work/ui';
import { AgentAvatar } from '@/components/personal/agents';
import {
	canvasApi,
	timeAgo,
	type AgentInfo,
	type MentionItem,
	type SpaceSummary,
} from '@/lib/canvas/api';
import styles from './canvas.module.css';
import { ExportsList } from './ExportsList';

export function SpacesView() {
	const router = useRouter();
	const pathname = usePathname();
	const tab = useSearchParams().get('tab') === 'exports' ? 'exports' : 'spaces';
	const setTab = (t: 'spaces' | 'exports') =>
		router.replace(t === 'exports' ? `${pathname}?tab=exports` : pathname, { scroll: false });
	const [spaces, setSpaces] = useState<SpaceSummary[] | null>(null);
	const [agent, setAgent] = useState<AgentInfo | null>(null);
	const [mentions, setMentions] = useState<MentionItem[]>([]);
	const [name, setName] = useState('');
	const [error, setError] = useState<string | null>(null);
	const nameRef = useRef<HTMLInputElement | null>(null);

	useEffect(() => {
		canvasApi
			.me()
			.then((m) => {
				setSpaces(m.spaces);
				setAgent(m.agent);
			})
			.catch(() => setError('Canvas is not reachable right now.'));
		canvasApi
			.mentions()
			.then(setMentions)
			.catch(() => setMentions([]));
	}, []);

	return (
		<div className={styles.page}>
			<div className={styles.pageInner}>
				<PageHeader
					title="Canvas"
					sub={`Notes and saved chat answers, kept as pages: your own, or shared with colleagues to write and comment together. Ask ${agent?.name ?? 'your agent'} in any page. Workspaces are where processes run; Canvas is for writing.`}
					actions={
						<form
							className={styles.newSpace}
							onSubmit={(e) => {
								e.preventDefault();
								if (!name.trim()) {
									setError(
										'Give the shared canvas a name first, e.g. “FY27 budget review”.',
									);
									nameRef.current?.focus();
									return;
								}
								canvasApi
									.createSpace(name.trim())
									.then((s) => router.push(`/spaces/${s.id}`))
									.catch((err: unknown) =>
										setError(
											err instanceof Error
												? err.message
												: 'The shared canvas was not made',
										),
									);
							}}
						>
							<input
								ref={nameRef}
								aria-label="Name of the new shared canvas"
								placeholder="Name, e.g. FY27 budget review"
								value={name}
								maxLength={80}
								onChange={(e) => {
									setName(e.target.value);
									setError(null);
								}}
							/>
							<button type="submit" className={styles.primary}>
								New shared canvas
							</button>
						</form>
					}
				/>
				<div
					className={`${styles.seg} mb-4 w-fit self-start`}
					role="tablist"
					aria-label="Canvas"
				>
					{(['spaces', 'exports'] as const).map((t) => (
						<button
							key={t}
							type="button"
							role="tab"
							aria-selected={tab === t}
							className={tab === t ? styles.segOn : styles.segBtn}
							onClick={() => setTab(t)}
						>
							{t === 'spaces' ? 'Pages' : 'Exports'}
						</button>
					))}
				</div>
				{tab === 'exports' ? (
					<ExportsList />
				) : (
					<>
						{error && <p className={styles.errMsg}>{error}</p>}

						{spaces !== null && spaces.every((s) => s.pages === 0) ? (
							<div className="mb-4 flex flex-col gap-3 rounded-[28px] border border-[var(--ff-border)] bg-[var(--ff-glass)] px-6 py-8">
								<h2 className="m-0 text-xl font-normal tracking-[-0.02em]">
									Nothing saved to a canvas yet
								</h2>
								<ol className="m-0 flex max-w-[64ch] list-decimal flex-col gap-1.5 pl-5 text-sm text-[var(--ff-fg-muted)]">
									<li>
										In <Link href="/chat">Chat</Link>, ask a question; under the
										answer, “+ Save to canvas” keeps it as a page in My canvas
										(only you see it).
									</li>
									<li>
										To work on it with colleagues, name a shared canvas above
										and press “New shared canvas”, then share it and add the
										page to it.
									</li>
									<li>
										Mentions, below, lists the comments in which a colleague
										named you, with the page they are on.
									</li>
								</ol>
							</div>
						) : null}
						<div className={styles.spaceGrid}>
							{spaces === null
								? [0, 1, 2].map((i) => <div key={i} className={styles.cardSkel} />)
								: spaces.map((s) => (
										<Link
											key={s.id}
											href={`/spaces/${s.id}`}
											className={styles.spaceCard}
										>
											<span className={styles.spaceIconLg} aria-hidden>
												{s.personal && agent ? (
													<AgentAvatar look={agent.look} size={40} />
												) : (
													s.name.slice(0, 1).toUpperCase()
												)}
											</span>
											<b data-no-translate={s.personal ? undefined : ''}>
												{s.name}
											</b>
											<small>
												{s.pages} {s.pages === 1 ? 'page' : 'pages'} ·{' '}
												{s.personal
													? 'only you'
													: `${s.members} ${s.members === 1 ? 'member' : 'members'}`}
												{s.last_edit ? ` · ${timeAgo(s.last_edit)}` : ''}
											</small>
										</Link>
									))}
						</div>

						<section className={styles.mentionsBox} aria-label="Mentions">
							<h2 className={styles.h2}>Mentions</h2>
							{!mentions.length ? (
								<p className={styles.muted}>
									When a colleague mentions you in a comment, it shows here.
								</p>
							) : (
								<ul className={styles.mentionList}>
									{mentions.map((m) => (
										<li key={m.id}>
											<Link href={`/pages/${m.page_id}`}>
												<b data-no-translate>{m.author_name}</b>{' '}
												<span>in</span>{' '}
												<b data-no-translate>{m.page_title}</b>
												<span className={styles.muted}>
													{' '}
													· {m.space_name} · {timeAgo(m.created_at)}
												</span>
												<p data-no-translate>{m.body}</p>
											</Link>
										</li>
									))}
								</ul>
							)}
						</section>
					</>
				)}
			</div>
		</div>
	);
}
