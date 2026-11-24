'use client';

/* Rate a chat answer the way users judge answers (the User criteria rubric on the Tests screen):
   a quiet thumbs up / down, which opens the ten criteria (1–5 each) and a comment. Stored per
   message and person, editable later; every rating shows on Tests → User criteria. */

import { useEffect, useState } from 'react';
import { ScorePicker, useCriteria, type Scores } from '@/components/testsPage/rubric';
import styles from './RateAnswer.module.css';

type Rating = {
	thumb: 'up' | 'down' | null;
	scores: Scores;
	comment: string;
	/** flagged as wrong, with the person's reason (audit 20 Nov 2026) */
	flagged_wrong?: boolean;
	wrong_reason?: string;
};

// one request for every answer on the screen: ids asked within a moment are read together
const waiting = new Map<string, ((r: Rating | null) => void)[]>();
let timer: ReturnType<typeof setTimeout> | null = null;
function readRating(id: string): Promise<Rating | null> {
	return new Promise((resolve) => {
		waiting.set(id, [...(waiting.get(id) ?? []), resolve]);
		timer ??= setTimeout(async () => {
			const batch = new Map(waiting);
			waiting.clear();
			timer = null;
			let found: Record<string, Rating> = {};
			try {
				const res = await fetch(
					`/api/tests/answers/ratings?ids=${encodeURIComponent([...batch.keys()].join(','))}`,
					{ cache: 'no-store' },
				);
				if (res.ok)
					found = ((await res.json()) as { ratings: Record<string, Rating> }).ratings;
			} catch {
				/* no rating shown */
			}
			batch.forEach((fns, key) => fns.forEach((fn) => fn(found[key] ?? null)));
		}, 40);
	});
}

export function RateAnswer({
	messageId,
	question,
	answerText,
}: {
	messageId: string;
	question: string;
	answerText: string;
}) {
	const [rating, setRating] = useState<Rating>({ thumb: null, scores: {}, comment: '' });
	const [open, setOpen] = useState(false);
	const [busy, setBusy] = useState(false);
	const [saved, setSaved] = useState<string | null>(null);
	const criteria = useCriteria(open);
	const [flagOpen, setFlagOpen] = useState(false);
	const [reason, setReason] = useState('');

	useEffect(() => {
		let live = true;
		readRating(messageId).then((r) => {
			if (!live || !r) return;
			setRating({
				thumb: r.thumb,
				scores: r.scores ?? {},
				comment: r.comment ?? '',
				flagged_wrong: !!r.flagged_wrong,
				wrong_reason: r.wrong_reason ?? '',
			});
			setReason(r.wrong_reason ?? '');
		});
		return () => {
			live = false;
		};
	}, [messageId]);

	const save = async (next: Rating, note: string) => {
		setBusy(true);
		setSaved(null);
		try {
			const res = await fetch(`/api/tests/answers/${encodeURIComponent(messageId)}/rating`, {
				method: 'PUT',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ question, answer_text: answerText, ...next }),
			});
			setSaved(res.ok ? note : 'Not saved, try again');
			return res.ok;
		} catch {
			setSaved('Not saved, try again');
			return false;
		} finally {
			setBusy(false);
		}
	};

	const thumb = (t: 'up' | 'down') => {
		const next = { ...rating, thumb: rating.thumb === t ? null : t };
		setRating(next);
		setOpen(next.thumb != null);
		void save(next, next.thumb ? 'Thanks, saved' : 'Removed');
	};

	return (
		<div className={styles.rate}>
			<div className={styles.row}>
				<button
					type="button"
					className={`${styles.thumb} ${rating.thumb === 'up' ? styles.on : ''}`}
					aria-pressed={rating.thumb === 'up'}
					aria-label="Good answer"
					title="Good answer"
					onClick={() => thumb('up')}
					disabled={busy}
				>
					<svg viewBox="0 0 20 20" aria-hidden>
						<path d="M7 9v8H4V9h3Zm2 8V9l3.4-5.6c.4-.6 1.3-.5 1.5.2.1.3.1.6 0 .9L13 8h3.3c.9 0 1.6.9 1.3 1.8l-1.7 5.8c-.2.8-.9 1.4-1.7 1.4H9Z" />
					</svg>
				</button>
				<button
					type="button"
					className={`${styles.thumb} ${rating.thumb === 'down' ? styles.onDown : ''}`}
					aria-pressed={rating.thumb === 'down'}
					aria-label="Poor answer"
					title="Poor answer"
					onClick={() => thumb('down')}
					disabled={busy}
				>
					<svg viewBox="0 0 20 20" aria-hidden style={{ transform: 'rotate(180deg)' }}>
						<path d="M7 9v8H4V9h3Zm2 8V9l3.4-5.6c.4-.6 1.3-.5 1.5.2.1.3.1.6 0 .9L13 8h3.3c.9 0 1.6.9 1.3 1.8l-1.7 5.8c-.2.8-.9 1.4-1.7 1.4H9Z" />
					</svg>
				</button>
				<button
					type="button"
					className={styles.more}
					onClick={() => setOpen((o) => !o)}
					aria-expanded={open}
				>
					{open
						? 'Close rating'
						: Object.keys(rating.scores).length
							? `Rated on ${Object.keys(rating.scores).length} ${Object.keys(rating.scores).length === 1 ? 'criterion' : 'criteria'}`
							: 'Rate in detail'}
				</button>
				<button
					type="button"
					className={`${styles.more} ${rating.flagged_wrong ? styles.flagged : ''}`}
					onClick={() => setFlagOpen((o) => !o)}
					aria-expanded={flagOpen}
					title="Tell us the answer is wrong, and why; it is reviewed in Admin → Feedback"
				>
					{rating.flagged_wrong ? 'Flagged as wrong' : 'Flag as wrong'}
				</button>
				{saved && (
					<span className={styles.saved} role="status">
						{saved}
					</span>
				)}
			</div>
			{flagOpen && (
				<div className={styles.panel}>
					<textarea
						className={styles.comment}
						rows={2}
						maxLength={2000}
						value={reason}
						placeholder="What is wrong? E.g. the figure, the period or the source"
						aria-label="What is wrong with the answer"
						onChange={(e) => setReason(e.target.value)}
					/>
					<div className={styles.row}>
						<button
							type="button"
							className={styles.save}
							disabled={busy || !reason.trim()}
							onClick={async () => {
								const next = {
									...rating,
									thumb: 'down' as const,
									flagged_wrong: true,
									wrong_reason: reason.trim(),
								};
								if (await save(next, 'Flagged as wrong')) {
									setRating(next);
									setFlagOpen(false);
								}
							}}
						>
							{busy ? 'Saving…' : 'Flag as wrong'}
						</button>
						{rating.flagged_wrong && (
							<button
								type="button"
								className={styles.more}
								disabled={busy}
								onClick={async () => {
									const next = {
										...rating,
										flagged_wrong: false,
										wrong_reason: '',
									};
									if (await save(next, 'Flag removed')) {
										setRating(next);
										setReason('');
										setFlagOpen(false);
									}
								}}
							>
								Remove the flag
							</button>
						)}
					</div>
				</div>
			)}
			{open && (
				<div className={styles.panel}>
					{!criteria ? (
						<p className={styles.muted}>Loading the criteria…</p>
					) : (
						<ul className={styles.list}>
							{criteria.map((c) => (
								<li key={c.id}>
									<span className={styles.name}>
										<b>{c.name}</b>
										<em className={c.priority === 'P0' ? styles.p0 : styles.p1}>
											{c.priority}
										</em>
										<small>{c.question}</small>
									</span>
									<ScorePicker
										label={c.name}
										value={rating.scores[c.id]}
										onChange={(v) =>
											setRating((r) => {
												const scores = { ...r.scores };
												if (v == null) delete scores[c.id];
												else scores[c.id] = v;
												return { ...r, scores };
											})
										}
										className={styles.picker}
										btnClass={styles.pick}
										onClass={styles.pickOn}
									/>
								</li>
							))}
						</ul>
					)}
					<textarea
						className={styles.comment}
						rows={2}
						maxLength={2000}
						value={rating.comment}
						placeholder="What would make this answer better?"
						aria-label="Comment"
						onChange={(e) => setRating((r) => ({ ...r, comment: e.target.value }))}
					/>
					<div className={styles.row}>
						<button
							type="button"
							className={styles.save}
							disabled={busy}
							onClick={() => void save(rating, 'Rating saved')}
						>
							{busy ? 'Saving…' : 'Save rating'}
						</button>
					</div>
				</div>
			)}
		</div>
	);
}
