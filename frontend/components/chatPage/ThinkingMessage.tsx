// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useEffect, useState } from 'react';
import type { GraphStep } from '@/types/chat';
import { Icon, IconName } from '@/common/icons';
import { SqlBlock } from '@/common/SqlBlock';
import { SidekickStepsCard } from './SidekickSteps';

type ThinkingMessageProps = {
	steps: GraphStep[];
	/**
	 * The validated query the agent is running, shown while it executes.
	 * Replaced in place if execution fails and the query is rebuilt, so a run
	 * that retries doesn't stack up discarded attempts.
	 */
	liveSql?: string | null;
	/** the answer is in and its chart or table is still being made */
	awaitingChart?: boolean;
};

/* While the agent works: one quiet line, as in ChatGPT, with the step it is on, how long it has been
   working and how many steps are done. Open it to read every step and the query it is running. Once the
   answer is in and only its chart is still being made, a chart-shaped placeholder takes its place. */

const useElapsed = () => {
	const [start] = useState(() => Date.now());
	const [now, setNow] = useState(start);
	useEffect(() => {
		const t = setInterval(() => setNow(Date.now()), 1000);
		return () => clearInterval(t);
	}, []);
	return Math.floor((now - start) / 1000);
};

const ChartSkeleton = () => (
	<div className="flex justify-start" role="status" aria-label="Making the chart">
		<div className="ff-agent-card w-full">
			<div className="ff-chart-skel" aria-hidden>
				{[52, 74, 38, 90, 61, 46, 80].map((h, i) => (
					<span key={i} style={{ height: `${h}%`, animationDelay: `${i * 0.08}s` }} />
				))}
			</div>
			<p className="mt-2 text-xs text-secondary">Making the chart…</p>
		</div>
	</div>
);

export const ThinkingMessage = ({ steps, liveSql, awaitingChart = false }: ThinkingMessageProps) => {
	const seconds = useElapsed();
	const [open, setOpen] = useState(false);
	if (awaitingChart) return <ChartSkeleton />;

	// The Sidekick (ADR-21): every tool call is its own line with an icon, shown as it happens.
	const toolSteps = steps.flatMap((s) => (s.tool ? [s.tool] : []));
	if (toolSteps.length > 0) {
		return (
			<div className="flex justify-start">
				<div className="w-full max-w-[88%]">
					<SidekickStepsCard steps={toolSteps} title={`Working · ${seconds}s`} live />
				</div>
			</div>
		);
	}

	const activeStep = [...steps].reverse().find((s) => s.status === 'active');
	const completedSteps = steps.filter((s) => s.status === 'completed');
	const label = activeStep?.label ?? 'Starting';

	return (
		<div className="flex justify-start">
			<div className="ff-agent-card ff-working w-full max-w-[88%]">
				<button
					type="button"
					className="ff-working-line"
					aria-expanded={open}
					onClick={() => setOpen(!open)}
					aria-label={`Working: ${label}, ${seconds} seconds. ${open ? 'Hide' : 'Show'} the steps`}
				>
					<span className="ff-working-pulse" aria-hidden />
					<span className="ff-working-label" aria-live="polite">
						{label}
					</span>
					<span className="ff-working-meta">
						{seconds}s{completedSteps.length > 0 && ` · ${completedSteps.length} ${completedSteps.length === 1 ? 'step' : 'steps'} done`}
					</span>
					<span className={`ff-nav-chevron ${open ? 'ff-nav-chevron-open' : ''}`} aria-hidden>
						›
					</span>
				</button>

				{open && (
					<div className="ff-working-steps">
						{completedSteps.length > 0 && (
							<ul className="space-y-1">
								{completedSteps.map((step, i) => (
									<li key={`${step.node}-${i}`} className="flex items-start gap-2 text-xs text-secondary">
										<Icon name={IconName.Check} className="mt-0.5 h-3 w-3 shrink-0 text-[var(--ff-accent-text)]" />
										<span>
											<span>{step.label}</span>
											{step.thought && <span className="block text-secondary">{step.thought}</span>}
										</span>
									</li>
								))}
							</ul>
						)}
						{activeStep?.thought && <p className="mt-1 text-xs text-secondary">{activeStep.thought}</p>}
					</div>
				)}

				{/* The query is cleared to run by the step on show, so it sits below that step. */}
				{liveSql && (
					<details className="ff-sql mt-2 w-full">
						<summary>Running query · show SQL</summary>
						<SqlBlock
							sql={liveSql}
							label={liveSql.trim().toUpperCase().startsWith('PREDICT') ? 'PQL' : 'SQL'}
							className="mt-2 w-full"
						/>
					</details>
				)}
			</div>
		</div>
	);
};
