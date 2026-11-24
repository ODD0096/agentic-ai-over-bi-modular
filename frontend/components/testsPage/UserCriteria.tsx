'use client';

/* User criteria ("vanuit de gebruikers"): ten criteria a person judges an answer on.
   - Scorecard: one test run's AI judge scores and reasons, the users' average, and your own rating.
   - UserCriteriaView: the tab with per-criterion averages (AI judge vs users), the bar, and every rated
     chat answer and test run. */

import { useCallback, useEffect, useState } from 'react';
import {
	ScorePicker,
	scoreTone,
	SCORE_WORD,
	useCriteria,
	type AiScore,
	type Criterion,
	type Rubric,
	type Scores,
} from './rubric';
import styles from './tests.module.css';
import { failText, plainError } from '@/lib/failText';

type Avg = { avg: number; n: number; min?: number };
type Bar = { rated: boolean; meets: boolean; reasons: string[]; missing: string[] };
type Item = {
	type: 'answer' | 'run';
	id: string | number;
	title: string;
	text: string;
	kind?: string;
	thumb?: 'up' | 'down' | null;
	scores: Scores;
	comment: string;
	updated_at: string;
	ai?: Record<string, AiScore> | null;
	mine: boolean;
	ai_only?: boolean;
};
type Summary = {
	criteria: Criterion[];
	ai: Record<string, Avg>;
	users: Record<string, Avg>;
	bar: { users: Bar; ai: Bar; p0_avg: number; p0_min: number };
	counts: {
		answers: number;
		run_ratings: number;
		judged_runs: number;
		thumbs_up: number;
		thumbs_down: number;
	};
	items: Item[];
};

export type RatedRun = {
	id: number;
	rubric?: Rubric | null;
	my_rating?: { scores: Scores; comment: string; updated_at: string } | null;
	user_scores?: Record<string, Avg>;
};

const when = (iso: string) =>
	new Date(iso).toLocaleString('en-GB', {
		day: 'numeric',
		month: 'short',
		hour: '2-digit',
		minute: '2-digit',
	});

async function send<T>(url: string, method: string, body?: unknown): Promise<T> {
	const res = await fetch(url, {
		method,
		headers: body ? { 'Content-Type': 'application/json' } : undefined,
		body: body ? JSON.stringify(body) : undefined,
	});
	if (!res.ok) {
		const d = (await res.json().catch(() => ({}))) as { detail?: string };
		throw new Error(failText(res.status, d.detail));
	}
	return res.json() as Promise<T>;
}

function Chip({ n, label }: { n: number | null | undefined; label?: string }) {
	return (
		<span
			className={`${styles.score} ${styles[`sc_${scoreTone(n)}`]}`}
			title={n ? SCORE_WORD[Math.round(n)] : undefined}
		>
			{n == null ? '—' : Number.isInteger(n) ? n : n.toFixed(1)}
			{label ? <small>{label}</small> : null}
		</span>
	);
}

/** One run's rubric: AI judge, the users' average, and your rating. */
export function Scorecard({ run, onChanged }: { run: RatedRun; onChanged: () => void }) {
	const criteria = useCriteria();
	const rubric = run.rubric ?? null;
	const [mine, setMine] = useState<Scores>(run.my_rating?.scores ?? {});
	const [comment, setComment] = useState(run.my_rating?.comment ?? '');
	const [busy, setBusy] = useState<'save' | 'judge' | null>(null);
	const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
	const applies = rubric?.applies;

	const save = () => {
		setBusy('save');
		setMsg(null);
		send(`/api/tests/runs/${run.id}/rating`, 'PUT', { scores: mine, comment })
			.then(() => {
				setMsg({ ok: true, text: 'Your rating is saved.' });
				onChanged();
			})
			.catch((e: Error) => setMsg({ ok: false, text: e.message }))
			.finally(() => setBusy(null));
	};
	const judge = () => {
		setBusy('judge');
		setMsg(null);
		send(`/api/tests/runs/${run.id}/judge`, 'POST')
			.then(() => onChanged())
			.catch((e: Error) => setMsg({ ok: false, text: e.message }))
			.finally(() => setBusy(null));
	};

	return (
		<div className={styles.rubricBox}>
			<div className={styles.rubricHead}>
				<div>
					<p className={styles.eyebrow}>User criteria</p>
					<p className={styles.muted}>
						{rubric?.judged_at
							? `AI judge · ${when(rubric.judged_at)}`
							: rubric?.error
								? rubric.error
								: 'Not judged yet.'}
					</p>
				</div>
				<button
					type="button"
					className={styles.ghost}
					onClick={judge}
					disabled={busy !== null}
				>
					{busy === 'judge'
						? 'Judging…'
						: rubric?.scores
							? 'Judge again'
							: 'Judge this run'}
				</button>
			</div>
			<ul className={styles.rubricList}>
				{(criteria ?? []).map((c) => {
					const na = applies ? !applies.includes(c.id) : false;
					const ai = rubric?.scores?.[c.id] ?? null;
					const users = run.user_scores?.[c.id];
					return (
						<li key={c.id} className={na ? styles.rubricNa : undefined}>
							<div className={styles.rubricName}>
								<b>{c.name}</b>
								<em className={c.priority === 'P0' ? styles.p0 : styles.p1}>
									{c.priority}
								</em>
								<small>{c.question}</small>
							</div>
							{na ? (
								<span className={styles.muted}>n/a for this kind of test</span>
							) : (
								<>
									<div className={styles.rubricAi}>
										<Chip n={ai?.score} label="AI" />
										<span>{ai?.reason ?? ''}</span>
									</div>
									<div className={styles.rubricUser}>
										<Chip
											n={users?.avg}
											label={users ? `users · ${users.n}` : 'users'}
										/>
										<ScorePicker
											label={`Your rating: ${c.name}`}
											value={mine[c.id]}
											onChange={(v) =>
												setMine((m) => {
													const next = { ...m };
													if (v == null) delete next[c.id];
													else next[c.id] = v;
													return next;
												})
											}
											className={styles.picker}
											btnClass={styles.pick}
											onClass={styles.pickOn}
										/>
									</div>
								</>
							)}
						</li>
					);
				})}
			</ul>
			<label className={styles.rubricComment}>
				<span>Your comment</span>
				<textarea
					rows={2}
					maxLength={2000}
					value={comment}
					onChange={(e) => setComment(e.target.value)}
					placeholder="What would make this answer better?"
				/>
			</label>
			<div className={styles.actions}>
				<button
					type="button"
					className={styles.primary}
					onClick={save}
					disabled={busy !== null}
				>
					{busy === 'save' ? 'Saving…' : 'Save my rating'}
				</button>
				{msg && <span className={msg.ok ? styles.okText : styles.errText}>{msg.text}</span>}
			</div>
		</div>
	);
}

function BarBanner({ who, bar, avg, min }: { who: string; bar: Bar; avg: number; min: number }) {
	const state = !bar.rated ? 'none' : bar.meets ? 'ok' : 'ko';
	return (
		<div className={`${styles.barBox} ${styles[`bar_${state}`]}`}>
			<b>{who}</b>
			<span>
				{!bar.rated ? 'No ratings yet' : bar.meets ? 'Meets the bar' : 'Below the bar'}
			</span>
			<small>
				Every P0 criterion averages at least {avg} and no single P0 rating is below {min}.
				{bar.reasons.length ? ` ${bar.reasons.join('; ')}.` : ''}
				{bar.rated && bar.missing.length
					? ` Not rated yet: ${bar.missing.join(', ')}.`
					: ''}
			</small>
		</div>
	);
}

/** The User criteria tab. */
export function UserCriteriaView() {
	const [data, setData] = useState<Summary | null>(null);
	const [error, setError] = useState<string | null>(null);

	const load = useCallback(() => {
		fetch('/api/tests/rubric', { cache: 'no-store' })
			.then(async (r) => {
				if (!r.ok) throw new Error(failText(r.status));
				setData((await r.json()) as Summary);
			})
			.catch((e: Error) => setError(plainError(e)));
	}, []);
	useEffect(() => {
		load();
	}, [load]);

	if (error) return <p className={styles.error}>{error}</p>;
	if (!data) return <p className={styles.muted}>Loading the user criteria…</p>;
	const name = (id: string) => data.criteria.find((c) => c.id === id)?.name ?? id;

	return (
		<div className={styles.criteriaPage}>
			<div className={styles.barRow}>
				<BarBanner
					who="Users"
					bar={data.bar.users}
					avg={data.bar.p0_avg}
					min={data.bar.p0_min}
				/>
				<BarBanner
					who="AI judge"
					bar={data.bar.ai}
					avg={data.bar.p0_avg}
					min={data.bar.p0_min}
				/>
			</div>
			<p className={styles.muted}>
				{data.counts.answers} rated chat answers ({data.counts.thumbs_up} 👍 ·{' '}
				{data.counts.thumbs_down} 👎) · {data.counts.run_ratings} rated test runs ·{' '}
				{data.counts.judged_runs} tests judged by AI (latest run per test)
			</p>

			<div className={styles.critTableWrap}>
				<table className={styles.critTable}>
					<thead>
						<tr>
							<th>Criterion</th>
							<th>AI judge</th>
							<th>Users</th>
						</tr>
					</thead>
					<tbody>
						{data.criteria.map((c) => {
							const ai = data.ai[c.id];
							const us = data.users[c.id];
							return (
								<tr
									key={c.id}
									className={c.priority === 'P0' ? styles.critP0 : undefined}
								>
									<td>
										<span className={styles.critName}>
											<b>{c.name}</b>
											<em
												className={
													c.priority === 'P0' ? styles.p0 : styles.p1
												}
											>
												{c.priority}
											</em>
										</span>
										<small>{c.question}</small>
									</td>
									<td data-label="AI judge">
										<Meter avg={ai?.avg} n={ai?.n} />
									</td>
									<td data-label="Users">
										<Meter avg={us?.avg} n={us?.n} min={us?.min} />
									</td>
								</tr>
							);
						})}
					</tbody>
				</table>
			</div>

			<h3 className={styles.h3}>Rated answers and runs</h3>
			{!data.items.length ? (
				<p className={styles.muted}>
					Nothing rated yet. Rate a chat answer with 👍 / 👎, or a test run on the Cases
					tab.
				</p>
			) : (
				<ul className={styles.ratedList}>
					{data.items.map((it) => (
						<li key={`${it.type}${it.id}`}>
							<details>
								<summary>
									<span className={styles.ratedType}>
										{it.type === 'answer' ? 'Chat answer' : 'Test run'}
									</span>
									<b>{it.title}</b>
									{it.thumb && (
										<span
											aria-label={
												it.thumb === 'up' ? 'Thumbs up' : 'Thumbs down'
											}
										>
											{it.thumb === 'up' ? '👍' : '👎'}
										</span>
									)}
									<span className={styles.muted}>
										{when(it.updated_at)}
										{it.mine ? ' · you' : ''}
										{it.ai_only ? ' · AI judge only' : ''}
									</span>
								</summary>
								{it.text && <p className={styles.ratedText}>{it.text}</p>}
								<ul className={styles.ratedScores}>
									{data.criteria.map((c) => {
										const u = it.scores?.[c.id];
										const a = it.ai?.[c.id];
										if (u == null && !a) return null;
										return (
											<li key={c.id}>
												<span>{name(c.id)}</span>
												{a && <Chip n={a.score} label="AI" />}
												{u != null && <Chip n={u} label="user" />}
												{a?.reason && <small>{a.reason}</small>}
											</li>
										);
									})}
								</ul>
								{it.comment && (
									<p className={styles.ratedComment}>“{it.comment}”</p>
								)}
							</details>
						</li>
					))}
				</ul>
			)}
		</div>
	);
}

function Meter({ avg, n, min }: { avg?: number; n?: number; min?: number }) {
	if (!n || avg == null) return <span className={styles.muted}>—</span>;
	return (
		<span className={styles.meter}>
			<span className={styles.meterTrack} aria-hidden>
				<span
					className={`${styles.meterFill} ${styles[`mf_${scoreTone(avg)}`]}`}
					style={{ width: `${(avg / 5) * 100}%` }}
				/>
			</span>
			<b>{avg.toFixed(1)}</b>
			<small>
				n={n}
				{min != null ? ` · min ${min}` : ''}
			</small>
		</span>
	);
}
