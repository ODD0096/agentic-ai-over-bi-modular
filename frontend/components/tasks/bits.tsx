'use client';

/* Small pieces shared by the overview and the task: the assignee's avatar and the agent's run state. */

import { AgentAvatar } from '@/components/personal/agents';
import { useEffect, useState } from 'react';
import type { Expected, Task, TaskList } from './types';
import styles from './tasks.module.css';

export function initials(name: string): string {
	return (
		name
			.split(/[\s@._-]+/)
			.filter(Boolean)
			.slice(0, 2)
			.map((p) => p[0]!.toUpperCase())
			.join('') || '?'
	);
}

export function Assignee({ task, data, size = 22 }: { task: Task; data: Pick<TaskList, 'agent' | 'people'>; size?: number }) {
	if (task.assignee === 'agent')
		return (
			<span className={styles.assignee} title={data.agent.name}>
				<AgentAvatar look={data.agent.look} size={size} />
			</span>
		);
	const p = data.people.find((x) => x.id === task.assignee);
	return (
		<span className={styles.initials} style={{ width: size, height: size }} title={p?.name ?? 'Someone'} data-no-translate>
			{initials(p?.name ?? p?.email ?? '?')}
		</span>
	);
}

export function RunBadge({ task }: { task: Task }) {
	if (task.run_state === 'queued') return <span className={styles.runQueued}>Queued</span>;
	if (task.run_state === 'running')
		return (
			<span className={styles.runLive}>
				<i aria-hidden /> Working
			</span>
		);
	if (task.run_state === 'stopping') return <span className={styles.runQueued}>Stopping</span>;
	if (task.run_state === 'failed') return <span className={styles.runFailed}>Failed</span>;
	return null;
}


const mmss = (s: number) => (s < 60 ? `${s} s` : `${Math.floor(s / 60)} min${s % 60 ? ` ${s % 60} s` : ''}`);

/** While the agent runs a task: how long it has been working, and how long a run usually takes. */
export function RunTime({ task, expected }: { task: Task; expected?: Expected }) {
	const [now, setNow] = useState(() => Date.now());
	useEffect(() => {
		const t = setInterval(() => setNow(Date.now()), 1000);
		return () => clearInterval(t);
	}, []);
	if (task.run_state !== 'running' || !task.started_at) return null;
	const elapsed = Math.max(0, Math.floor((now - new Date(task.started_at).getTime()) / 1000));
	const pct = expected ? Math.min(95, Math.round((elapsed / expected.seconds) * 100)) : null;
	return (
		<div className={styles.runTime} role="status">
			<p>
				<b>Working for {mmss(elapsed)}</b>
				{expected ? (
					<span>
						{' '}
						· usually about {mmss(expected.seconds)}{' '}
						<small>
							(median of {expected.runs} finished {expected.runs === 1 ? 'run' : 'runs'})
						</small>
					</span>
				) : (
					<span> · the first run sets the expected time</span>
				)}
			</p>
			{pct !== null && (
				<div className={styles.runBar} aria-hidden>
					<span style={{ width: `${pct}%` }} />
				</div>
			)}
		</div>
	);
}
