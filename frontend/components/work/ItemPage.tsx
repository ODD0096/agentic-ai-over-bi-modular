'use client';

/* One work item on its own page (deep link /work/items/:id?tab=…): the same focus view as the Cockpit, with the
   comments, and a way into the Cockpit at this item. */

import Link from 'next/link';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { useState } from 'react';
import type { Tab } from './ContextPanel';
import { Sidekick } from './Sidekick';
import { workApi } from './api';
import { ErrorBox, ago, useLoad } from './ui';
import { WorkFocus } from './WorkFocus';
import styles from './work.module.css';

function Comments({ itemId }: { itemId: string }) {
	const [n, setN] = useState(0);
	const { data, error } = useLoad(() => workApi.comments(itemId), [itemId, n]);
	const [text, setText] = useState('');
	const [err, setErr] = useState<unknown>(null);
	if (itemId.startsWith('legacy-')) return null;
	return (
		<section className={styles.section} aria-label="Comments">
			<p className={styles.h2}>Comments</p>
			<ErrorBox error={error ?? err} />
			{data?.comments.length ? (
				<ul className={styles.list}>
					{data.comments.map((c) => (
						<li key={c.id} className={styles.listRow}>
							<span className={styles.listMain}>
								<span className={styles.small}>
									<b data-no-translate>{c.actor_name ?? 'Someone'}</b> ·{' '}
									{ago(c.created_at)}
								</span>
								<span data-no-translate style={{ whiteSpace: 'pre-wrap' }}>
									{c.body}
								</span>
							</span>
						</li>
					))}
				</ul>
			) : (
				<p className={styles.muted}>
					No comments yet. Comments are not decisions: they never change the item.
				</p>
			)}
			<div className={styles.row}>
				<textarea
					className={styles.textarea}
					value={text}
					onChange={(e) => setText(e.target.value)}
					placeholder="Add a comment"
					aria-label="Comment"
				/>
				<button
					type="button"
					className={styles.ghost}
					disabled={!text.trim()}
					onClick={() =>
						workApi
							.comment(itemId, text.trim())
							.then(() => {
								setText('');
								setN((x) => x + 1);
							})
							.catch(setErr)
					}
				>
					Comment
				</button>
			</div>
		</section>
	);
}

export function ItemPage({ id }: { id: string }) {
	const router = useRouter();
	const pathname = usePathname();
	const search = useSearchParams();
	const [tab, setTabState] = useState<Tab>((search.get('tab') as Tab) ?? 'context');
	const [ai, setAi] = useState(false);
	const [highlight, setHighlight] = useState<string | null>(null);
	const setTab = (t: Tab) => {
		setTabState(t);
		router.replace(`${pathname}?tab=${t}`, { scroll: false });
	};
	return (
		<div className={styles.cockpit}>
			<div className={styles.cockpitBar}>
				<Link href="/work" className={styles.ghost}>
					← Work
				</Link>
				<div className={styles.row}>
					<button
						type="button"
						className={ai ? styles.primary : styles.ghost}
						aria-pressed={ai}
						onClick={() => setAi((x) => !x)}
					>
						Discuss with AI
					</button>
					<Link
						href={`/work?cockpit=${encodeURIComponent(id)}`}
						className={styles.cockpitBtn}
					>
						Focus mode
					</Link>
				</div>
			</div>
			<div className={`${styles.split} ${ai ? styles.splitOpen : ''}`}>
				<div className={styles.pane}>
					<WorkFocus
						itemId={id}
						aiOpen={ai}
						onToggleAi={() => setAi((x) => !x)}
						tab={tab}
						onTab={setTab}
						highlight={highlight}
					/>
					<div className={styles.taskCard} style={{ marginTop: 14 }}>
						<Comments itemId={id} />
					</div>
				</div>
				{ai && <span className={styles.gutter} aria-hidden />}
				{ai && (
					<Sidekick
						itemId={id}
						onCite={(e) => {
							setTab('evidence');
							setHighlight(e);
						}}
						onClose={() => setAi(false)}
						onAlternative={() => undefined}
						canAlternative={false}
					/>
				)}
			</div>
		</div>
	);
}
