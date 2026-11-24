'use client';

/* Admin → Feedback: what people said about the chat's answers (thumbs, scores and comments), newest first. */

import { PageHeader } from '@/components/work/ui';
import { useEffect, useState } from 'react';
import styles from './admin.module.css';
import { plainError } from '@/lib/failText';

type Item = {
	message_id: string;
	who: string;
	thumb: 'up' | 'down' | null;
	scores: Record<string, number> | null;
	comment: string | null;
	question: string | null;
	answer: string | null;
	updated_at: string;
	/** the administrator's triage (AI governance): wrong, hallucination, dismissed or fixed, with a note */
	triage: { status: string; note: string | null } | null;
};

const TRIAGE: [string, string][] = [
	['new', 'Not triaged'],
	['wrong', 'Wrong answer'],
	['hallucination', 'Hallucination'],
	['dismissed', 'Dismissed'],
	['fixed', 'Fixed'],
];

/** An administrator triages an answer: wrong or a hallucination (with what was wrong), dismissed or fixed. */
function Triage({ item, onSaved }: { item: Item; onSaved: () => void }) {
	const [status, setStatus] = useState(item.triage?.status ?? 'new');
	const [note, setNote] = useState(item.triage?.note ?? '');
	const [error, setError] = useState<string | null>(null);
	const save = async () => {
		setError(null);
		const r = await fetch(
			`/api/packs/admin/ai-hub/feedback/${encodeURIComponent(item.message_id)}`,
			{
				method: 'PUT',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ status, note }),
			},
		);
		if (!r.ok) setError((await r.json().catch(() => ({}))).detail ?? `Not saved (${r.status})`);
		else onSaved();
	};
	const changed = status !== (item.triage?.status ?? 'new') || note !== (item.triage?.note ?? '');
	return (
		<div className={styles.row}>
			<select
				className={styles.select}
				aria-label="Triage"
				value={status}
				onChange={(e) => setStatus(e.target.value)}
			>
				{TRIAGE.map(([v, l]) => (
					<option key={v} value={v}>
						{l}
					</option>
				))}
			</select>
			<input
				className={styles.select}
				placeholder="What was wrong, or why dismissed"
				aria-label="Triage note"
				value={note}
				onChange={(e) => setNote(e.target.value)}
			/>
			<button
				type="button"
				className={styles.pill}
				disabled={!changed}
				onClick={() => void save()}
			>
				Save triage
			</button>
			{error && <span className={styles.error}>{error}</span>}
		</div>
	);
}

const when = (iso: string) =>
	new Date(iso).toLocaleString('en-GB', {
		day: 'numeric',
		month: 'short',
		hour: '2-digit',
		minute: '2-digit',
	});

export function AdminFeedback() {
	const [filter, setFilter] = useState<'' | 'up' | 'down'>('');
	const [items, setItems] = useState<Item[] | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [version, setVersion] = useState(0);
	useEffect(() => {
		let live = true;
		fetch(`/api/packs/admin/feedback${filter ? `?thumb=${filter}` : ''}`, { cache: 'no-store' })
			.then(async (r) =>
				r.ok
					? r.json()
					: Promise.reject(
							new Error((await r.json().catch(() => ({}))).detail ?? 'Not available'),
						),
			)
			.then((d) => live && setItems(d.items))
			.catch((e: Error) => live && setError(plainError(e)));
		return () => {
			live = false;
		};
	}, [filter, version]);
	return (
		<div className={styles.page}>
			<PageHeader
				title="Feedback"
				sub="What people said about the chat's answers, newest first. Triage each one: a wrong answer or a hallucination is kept with what was wrong and shows in AI governance → Run log."
				actions={
					<div className={styles.row} role="radiogroup" aria-label="Show">
						{(
							[
								['', 'All'],
								['up', 'Helpful'],
								['down', 'Not helpful'],
							] as const
						).map(([v, label]) => (
							<button
								key={v}
								type="button"
								role="radio"
								aria-checked={filter === v}
								className={filter === v ? styles.pillOn : styles.pill}
								onClick={() => {
									setItems(null);
									setFilter(v);
								}}
							>
								{label}
							</button>
						))}
					</div>
				}
			/>
			{error && <p className={styles.error}>{error}</p>}
			{!items && !error && <div className={styles.skeleton} />}
			{items && items.length === 0 && <p className={styles.muted}>No feedback yet.</p>}
			{items && items.length > 0 && (
				<ul className={styles.feed}>
					{items.map((i) => (
						<li key={i.message_id} className={styles.feedItem}>
							<div className={styles.row} style={{ justifyContent: 'space-between' }}>
								<span>
									<b>{i.who}</b>{' '}
									{i.thumb === 'up' && (
										<span className={styles.up}>· helpful</span>
									)}
									{i.thumb === 'down' && (
										<span className={styles.down}>· not helpful</span>
									)}
								</span>
								<span className={styles.muted}>{when(i.updated_at)}</span>
							</div>
							{i.question && (
								<span>
									Question: <q>{i.question}</q>
								</span>
							)}
							{i.comment && <span>“{i.comment}”</span>}
							{i.scores && Object.keys(i.scores).length > 0 && (
								<div className={styles.row}>
									{Object.entries(i.scores).map(([k, v]) => (
										<span key={k} className={styles.tag}>
											{k.replace(/_/g, ' ')}: {v}/5
										</span>
									))}
								</div>
							)}
							{i.answer && <p className={styles.answer}>{i.answer}</p>}
							<Triage item={i} onSaved={() => setVersion((n) => n + 1)} />
						</li>
					))}
				</ul>
			)}
		</div>
	);
}
