'use client';

/* A process as a line of stages (the Projects cards) or as a segmented bar (Home): done, current, blocked with its
   reason, or still to come, each with who does it. Read from the process's own step rows. */

import type { Stage } from './types';
import styles from './stages.module.css';

const DOT: Record<Stage['state'], string> = {
	done: styles.dotDone,
	current: styles.dotCurrent,
	blocked: styles.dotBlocked,
	todo: styles.dotTodo,
};
const STATE_WORD: Record<Stage['state'], string> = {
	done: 'done',
	current: 'current step',
	blocked: 'blocked',
	todo: 'to come',
};

export function StageLine({ stages }: { stages: Stage[] }) {
	if (!stages.length) return null;
	return (
		<ol className={styles.line} aria-label="Stages">
			{stages.map((s, i) => (
				<li
					key={s.key}
					className={styles.stage}
					aria-label={`${s.title}, ${STATE_WORD[s.state]}${s.note ? `. ${s.note}` : ''}`}
					title={s.note ?? undefined}
				>
					<span className={styles.track}>
						<span className={`${styles.dot} ${DOT[s.state]}`} aria-hidden>
							{s.state === 'blocked' ? '−' : ''}
						</span>
						{i < stages.length - 1 && (
							<span
								className={`${styles.bar} ${s.state === 'done' ? styles.barDone : ''}`}
								aria-hidden
							/>
						)}
					</span>
					<span
						className={`${styles.title} ${s.state === 'current' ? styles.titleCurrent : ''} ${s.state === 'blocked' ? styles.titleBlocked : ''}`}
					>
						{s.title}
						{s.gate ? <GateMark gate={s.gate} /> : null}
					</span>
					{s.who && <span className={styles.who}>{s.who}</span>}
					{s.state === 'blocked' && s.reason && (
						<span className={styles.reason} data-no-translate>
							{s.reason}
						</span>
					)}
				</li>
			))}
		</ol>
	);
}

const MARK: Record<string, { sign: string; cls: string; word: string }> = {
	passed: { sign: '✓', cls: styles.markPass, word: 'final agent review passed' },
	accepted: { sign: '✓', cls: styles.markWarn, word: 'advisory accepted by the FP&A Head' },
	advisory: { sign: '!', cls: styles.markWarn, word: 'final agent review: advisory finding' },
	blocked: { sign: '✕', cls: styles.markBad, word: 'final agent review: blocking finding' },
	running: { sign: '…', cls: styles.markRun, word: 'final agent review running' },
	unavailable: {
		sign: '?',
		cls: styles.markBad,
		word: 'final agent review unavailable, retrying',
	},
	stale: { sign: '↺', cls: styles.markWarn, word: 'decided version changed: decide again' },
	pending: { sign: '◇', cls: styles.markRun, word: 'awaiting the gate decision' },
};

/** A gate's small mark on the stage line: its id and the state of its final agent review. */
function GateMark({ gate }: { gate: NonNullable<Stage['gate']> }) {
	const m = gate.review ? MARK[gate.review] : null;
	return (
		<span
			className={styles.gate}
			title={`${gate.id}${gate.name ? ` · ${gate.name}` : ''}${m ? ` — ${m.word}` : ''}`}
		>
			{gate.id}
			{m ? (
				<span className={`${styles.mark} ${m.cls}`} aria-label={m.word}>
					{m.sign}
				</span>
			) : null}
		</span>
	);
}

/** The compact form for Home: one segment per stage, and where the process is. */
export function StageBar({ stages }: { stages: Stage[] }) {
	if (!stages.length) return null;
	const at = stages.findIndex((s) => s.state === 'current' || s.state === 'blocked');
	const cur = at >= 0 ? stages[at] : null;
	return (
		<span className={styles.barWrap}>
			<span className={styles.segments} aria-hidden>
				{stages.map((s) => (
					<span key={s.key} className={`${styles.segment} ${styles[`seg_${s.state}`]}`} />
				))}
			</span>
			<span className={cur?.state === 'blocked' ? styles.barTextBlocked : styles.barText}>
				{cur
					? `Step ${at + 1} of ${stages.length} · ${cur.title}${cur.who ? ` · ${cur.who}` : ''}${cur.state === 'blocked' && cur.reason ? ` · ${cur.reason}` : ''}`
					: stages.every((s) => s.state === 'done')
						? 'All stages done'
						: `Not started · ${stages.length} stages`}
			</span>
		</span>
	);
}
