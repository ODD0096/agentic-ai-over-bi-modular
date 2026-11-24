'use client';

/* Dashboard 01 — Planning (spec v2.0 D2): exactly five tabs, Budget · Forecast · Scenarios · Workforce · Drivers.
   The tab lives in the URL (?tab=), so a deep link opens it and Back works. Driver Library and Driver Impact are
   one Drivers tab (D05); the Forecast widget's own Drivers sub-tab explains a predictive model, not these. */

import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { DashboardFrame } from '@components/fpa/DashboardFrame';
import { PageShell } from '@components/fpa/embed';
import s from '../fpa.module.css';
import type { Context } from '@components/fpa/types';
import { Loading, Problem, useFpa } from '@components/fpa/ui';
import { BudgetTab } from './BudgetTab';
import { DriversTab } from './DriversTab';
import { ForecastTab } from './ForecastTab';
import { ScenariosTab } from './ScenariosTab';
import { WorkforceTab } from './WorkforceTab';

export const TABS = ['budget', 'forecast', 'scenarios', 'workforce', 'drivers'] as const;
export type TabId = (typeof TABS)[number];
const LABEL: Record<TabId, string> = {
	budget: 'Budget',
	forecast: 'Forecast',
	scenarios: 'Scenarios',
	workforce: 'Workforce',
	drivers: 'Drivers',
};

export function PlanningDashboard() {
	const ctx = useFpa<Context>('/fpa/context');
	const sp = useSearchParams();
	const router = useRouter();
	const path = usePathname();
	const tab = (TABS as readonly string[]).includes(sp.get('tab') ?? '')
		? (sp.get('tab') as TabId)
		: 'budget';
	if (ctx.error)
		return (
			<PageShell>
				<Problem error={ctx.error} />
			</PageShell>
		);
	if (!ctx.data)
		return (
			<PageShell>
				<Loading />
			</PageShell>
		);
	const money = { currency: ctx.data.currency, scale: ctx.data.scale };
	const setTab = (t: TabId) => {
		const q = new URLSearchParams(sp.toString());
		q.set('tab', t);
		router.push(`${path}?${q.toString()}`);
	};
	return (
		<DashboardFrame
			ctx={ctx.data}
			current="planning"
			question="Where will the year land against budget, and what moves it?"
		>
			<div className={s.tabs} role="tablist" aria-label="Planning">
				{TABS.map((t) => (
					<button
						key={t}
						type="button"
						role="tab"
						aria-selected={t === tab}
						className={`${s.tab} ${t === tab ? s.tabOn : ''}`}
						onClick={() => setTab(t)}
					>
						{LABEL[t]}
					</button>
				))}
			</div>
			<div role="tabpanel" aria-label={LABEL[tab]}>
				{tab === 'budget' ? <BudgetTab ctx={ctx.data} money={money} /> : null}
				{tab === 'forecast' ? (
					<ForecastTab
						ctx={ctx.data}
						money={money}
						onScenarios={() => setTab('scenarios')}
					/>
				) : null}
				{tab === 'scenarios' ? <ScenariosTab ctx={ctx.data} money={money} /> : null}
				{tab === 'workforce' ? <WorkforceTab ctx={ctx.data} money={money} /> : null}
				{tab === 'drivers' ? <DriversTab ctx={ctx.data} money={money} /> : null}
			</div>
		</DashboardFrame>
	);
}
