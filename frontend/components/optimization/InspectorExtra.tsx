'use client';

/* What a widget's centered glass pop-up shows under its result: the Scenario Inspector for the simulation widgets
   (with "Optimize" on Scenario Comparison and Driver Library, spec 02 §9.1: the optimizer opens from them, it is not
   a dashboard of its own), the Optimization Inspector for the OPT widgets and the Baseline Inspector for BASE-01…03. */

import { useState } from 'react';
import E from '@/components/eclRiskPage/eclRisk.module.css';
import { LatestBaselineInspector } from '@/components/baseline/BaselinePanel';
import { LatestTargetInspector } from '@/components/targets/TargetPanel';
import { LatestBudgetInspector } from '@/components/budget/BudgetPanel';
import { SimulationPanel, simulationKind } from '@/components/simulation/SimulationPanel';
import { OptimizationPanel, isOptimizationInspector } from './OptimizationPanel';

export function InspectorExtra({ inspectorId }: { inspectorId: string }) {
	const [optimize, setOptimize] = useState(false);
	if (isOptimizationInspector(inspectorId)) return <OptimizationPanel />;
	if (inspectorId === BASELINE_INSPECTOR) return <LatestBaselineInspector />;
	if (inspectorId === TARGET_INSPECTOR) return <LatestTargetInspector />;
	if (inspectorId === ALLOCATION_INSPECTOR) return <LatestTargetInspector tab="allocation" />;
	if (inspectorId === BUDGET_INSPECTOR) return <LatestBudgetInspector />;
	const sim = simulationKind(inspectorId);
	if (!sim) return null;
	return (
		<>
			<SimulationPanel kind={sim} />
			{sim === 'scenario' || sim === 'driver' ? (
				<div className="mt-3">
					<button
						type="button"
						className={E.ghostBtn}
						aria-expanded={optimize}
						onClick={() => setOptimize((o) => !o)}
					>
						{optimize ? 'Hide optimization' : 'Optimize'}
					</button>
					{optimize ? <OptimizationPanel /> : null}
				</div>
			) : null}
		</>
	);
}

const BASELINE_INSPECTOR = 'baseline_inspector';
const TARGET_INSPECTOR = 'target_inspector';
const ALLOCATION_INSPECTOR = 'allocation_inspector';
const BUDGET_INSPECTOR = 'budget_inspector';

export const hasInspectorExtra = (inspectorId: string): boolean =>
	inspectorId === BASELINE_INSPECTOR ||
	inspectorId === TARGET_INSPECTOR ||
	inspectorId === ALLOCATION_INSPECTOR ||
	inspectorId === BUDGET_INSPECTOR ||
	isOptimizationInspector(inspectorId) ||
	simulationKind(inspectorId) !== null;
