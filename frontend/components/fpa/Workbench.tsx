'use client';

/* The Budgeting & FP&A tools under a dashboard's tiles: the same dashboard page as every other organisation's
   (switcher, KPI strip, interactive charts, ✦ Analyse), with the module's own work below it — the Planning tabs
   (budget lines, forecast statements, scenarios, workforce, drivers), budget transfers, variance explanations and
   peer review. */

import { ActualsVarianceDashboard } from './ActualsVariance';
import { BudgetControlDashboard } from './BudgetControl';
import { Embedded } from './embed';
import s from './fpa.module.css';
import { PeerBenchmarkingDashboard } from './PeerBenchmarking';
import { PlanningDashboard } from './planning/PlanningDashboard';

const TOOLS: Record<string, { title: string; body: () => React.ReactNode }> = {
	planning: { title: 'Plan', body: () => <PlanningDashboard /> },
	'budget-control': {
		title: 'Budget codes and transfers',
		body: () => <BudgetControlDashboard />,
	},
	'actuals-variance': {
		title: 'Explain the variances',
		body: () => <ActualsVarianceDashboard />,
	},
	'peer-benchmarking': { title: 'Peers and reviews', body: () => <PeerBenchmarkingDashboard /> },
};

export function FpaWorkbench({ dashId }: { dashId: string }) {
	const tool = TOOLS[dashId];
	if (!tool) return null;
	return (
		<Embedded.Provider value>
			<section className={s.workbench} aria-label={tool.title}>
				<h2 className={s.workbenchTitle}>{tool.title}</h2>
				{tool.body()}
			</section>
		</Embedded.Provider>
	);
}
