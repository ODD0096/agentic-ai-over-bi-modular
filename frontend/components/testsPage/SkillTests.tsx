'use client';

/* Skill tests: each skill (AI Insights, report narrative, Canvas writing) runs a handful of cases drawn from
   your organisation's own dashboards, on its own data, with your current skill text. A case passes when every check in code passes (every
   figure in the data, the right shape and language, no filler) and the judge (Claude Opus 5.5, a different
   model from the writer) scores every rubric dimension at least 4 out of 5, with a mean of at least 4.2.
   The latest run of each skill is kept (skill_evals.py). */

import { useCallback, useEffect, useState } from 'react';
import styles from './tests.module.css';
import { plainError } from '@/lib/failText';

type Check = { name: string; pass: boolean; detail: string };
type Score = { dimension: string; score: number; reason: string };
type Judge = {
	ok: boolean;
	mean?: number;
	scores: Score[];
	missing?: string[];
	error?: string;
} | null;
type Result = {
	case_id: string;
	label: string;
	passed: boolean;
	checks: Check[];
	judge: Judge;
	output: { text?: string };
	seconds: number;
};
type Run = {
	id: number;
	status: 'running' | 'done' | 'error';
	passed: number;
	total: number;
	started_at: string;
	finished_at: string | null;
	error: string | null;
};
type SkillState = {
	run: Run | null;
	results: Result[];
	cases: { id: string; label: string }[];
	rubric: { dimension: string; text: string }[];
};
type Data = { organisation?: string; skills: Record<string, SkillState>; pass_rule: string };

const NAME: Record<string, string> = {
	insights: 'AI Insights',
	report: 'Report narrative',
	canvas: 'Canvas writing',
};
const DIM = (d: string) => d.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase());

export function SkillTests() {
	const [data, setData] = useState<Data | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [open, setOpen] = useState<string | null>(null);

	const load = useCallback(
		() =>
			fetch('/api/tests/skill-evals', { cache: 'no-store' })
				.then((r) =>
					r.ok
						? (r.json() as Promise<Data>)
						: Promise.reject(new Error(`Could not read the skill tests (${r.status})`)),
				)
				.then((d) => {
					setData(d);
					setError(null);
				})
				.catch((e: unknown) => setError(plainError(e))),
		[],
	);
	const running = !!data && Object.values(data.skills).some((s) => s.run?.status === 'running');
	useEffect(() => {
		void load();
		const t = setInterval(load, running ? 3000 : 30000);
		return () => clearInterval(t);
	}, [load, running]);

	const start = (skill: string) =>
		fetch('/api/tests/skill-evals/run', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ skill }),
		})
			.then(async (r) => {
				if (r.ok) return load();
				const b = (await r.json().catch(() => null)) as { detail?: string } | null;
				throw new Error(b?.detail ?? `The tests could not start (${r.status})`);
			})
			.catch((e: unknown) => setError(plainError(e)));

	if (!data) return <p className={styles.muted}>{error ?? 'Loading the skill tests…'}</p>;

	return (
		<div className={styles.skillWrap}>
			<p className={styles.muted}>
				Each skill is tried on cases drawn from{' '}
				{data.organisation ? `${data.organisation}'s` : 'your organisation’s'} own
				dashboards, on its own data, with your current skill text. A case passes when{' '}
				{data.pass_rule}. The judge is Claude Opus 5.5.
			</p>
			{error && <p className={styles.skillError}>{error}</p>}
			{Object.entries(data.skills).map(([skill, s]) => {
				const run = s.run;
				const busy = run?.status === 'running';
				return (
					<section
						key={skill}
						className={styles.skillCard}
						aria-label={`${NAME[skill]} tests`}
					>
						<header className={styles.skillHead}>
							<div>
								<h3 className={styles.skillTitle}>{NAME[skill]}</h3>
								<p className={styles.skillMeta}>
									{run
										? `${busy ? 'Running' : 'Last run'} ${new Date(run.started_at).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}`
										: 'Not run yet'}
									{' · '}
									{s.cases.length} {s.cases.length === 1 ? 'case' : 'cases'}
								</p>
							</div>
							{run && !busy && run.status === 'done' && (
								<span
									className={
										run.passed === run.total ? styles.sPass : styles.sFail
									}
								>
									{run.passed} of {run.total} passed
								</span>
							)}
							{busy && (
								<span className={styles.sRun}>
									{s.results.length} of {run.total} done
								</span>
							)}
							{run?.status === 'error' && <span className={styles.sErr}>Error</span>}
							<button
								type="button"
								className={styles.primary}
								disabled={busy || s.cases.length === 0}
								onClick={() => start(skill)}
							>
								{busy ? 'Running…' : run ? 'Run again' : 'Run tests'}
							</button>
						</header>
						{run?.error && <p className={styles.skillError}>{run.error}</p>}
						<ul className={styles.checks}>
							{s.cases.map((c) => {
								const r = s.results.find((x) => x.case_id === c.id);
								const key = `${skill}:${c.id}`;
								const failedChecks = r?.checks.filter((x) => !x.pass) ?? [];
								const low = r?.judge?.scores?.length
									? [...r.judge.scores].sort((a, b) => a.score - b.score)[0]
									: null;
								return (
									<li
										key={c.id}
										className={
											!r ? undefined : r.passed ? styles.ok : styles.ko
										}
									>
										<span className={styles.mark}>
											{!r ? (busy ? '…' : '–') : r.passed ? '✓' : '✕'}
										</span>
										<div>
											<b>{c.label}</b>
											{r && (
												<p>
													{r.passed
														? `All checks pass; judge mean ${r.judge?.mean ?? '–'} of 5.`
														: failedChecks.length
															? `Failed: ${failedChecks.map((x) => `${x.name} (${x.detail})`).join('; ')}`
															: r.judge?.error
																? r.judge.error
																: low
																	? `Judge: ${DIM(low.dimension)} ${low.score} of 5 — ${low.reason}`
																	: 'The judge did not score every dimension.'}
												</p>
											)}
											{r && (
												<button
													type="button"
													className={styles.skillMore}
													aria-expanded={open === key}
													onClick={() =>
														setOpen(open === key ? null : key)
													}
												>
													{open === key ? 'Hide details' : 'Show details'}
												</button>
											)}
											{r && open === key && (
												<div className={styles.skillDetail}>
													<ul className={styles.skillList}>
														{r.checks.map((x) => (
															<li key={x.name}>
																{x.pass ? '✓' : '✕'} {x.name}:{' '}
																<span>{x.detail}</span>
															</li>
														))}
													</ul>
													{r.judge?.scores?.length ? (
														<ul className={styles.skillList}>
															{r.judge.scores.map((x) => (
																<li key={x.dimension}>
																	<b>
																		{DIM(x.dimension)} {x.score}
																		/5
																	</b>{' '}
																	<span>{x.reason}</span>
																</li>
															))}
														</ul>
													) : null}
													{r.output?.text && (
														<pre className={styles.skillOut}>
															{r.output.text}
														</pre>
													)}
												</div>
											)}
										</div>
									</li>
								);
							})}
						</ul>
						<details className={styles.skillRubric}>
							<summary>What the judge scores</summary>
							<ul>
								{s.rubric.map((d) => (
									<li key={d.dimension}>
										<b>{DIM(d.dimension)}</b> — {d.text}
									</li>
								))}
							</ul>
						</details>
					</section>
				);
			})}
		</div>
	);
}
