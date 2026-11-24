'use client';

/* The frame every FP&A dashboard shares (spec v2.0 C3, D1): breadcrumbs, the ← → arrows and the tab strip
   (All dashboards | Planning | Budget Control | Actuals & Variance | Peer Benchmarking), and the context chips
   (company, actuals to, version, currency and scale). The arrows move one place, never round the end: on the
   Overview ← is off and → opens the first dashboard; on the last dashboard → is off. ArrowLeft/ArrowRight move only
   while the arrows or the tab strip have focus, never while a slider, chart, table or input does. Only the
   dashboards this person may see (from the API) are in the strip and the arrows. */

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useRef, type ReactNode } from 'react';
import w from '@/components/work/work.module.css';
import { useEmbedded } from './embed';
import s from './fpa.module.css';
import { month, scaleLabel } from './format';
import type { Context, DashboardId } from './types';

export const META: Record<DashboardId, { title: string; route: string }> = {
	planning: { title: 'Planning', route: '/dashboards/planning' },
	budget_control: { title: 'Budget Control', route: '/dashboards/budget-control' },
	actuals_variance: { title: 'Actuals & Variance', route: '/dashboards/actuals-variance' },
	peer_benchmarking: { title: 'Peer Benchmarking', route: '/dashboards/peer-benchmarking' },
};

export function DashboardFrame({
	ctx,
	current,
	question,
	actions,
	children,
}: {
	ctx: Context;
	current: DashboardId | 'overview';
	question?: string | null;
	actions?: ReactNode;
	children: ReactNode;
}) {
	const router = useRouter();
	const nav = useRef<HTMLDivElement>(null);
	const order: ('overview' | DashboardId)[] = ['overview', ...ctx.dashboards];
	const at = Math.max(0, order.indexOf(current));
	const href = (d: 'overview' | DashboardId) =>
		d === 'overview' ? '/dashboards' : META[d].route;
	const prev = at > 0 ? order[at - 1] : null;
	const next = at < order.length - 1 ? order[at + 1] : null;
	const go = (d: 'overview' | DashboardId | null) => d && router.push(href(d));
	const onKey = (e: React.KeyboardEvent) => {
		// only when focus is on the arrows or the strip (not a slider, table or input inside the page)
		if (!nav.current?.contains(e.target as Node)) return;
		if (e.key === 'ArrowLeft') {
			e.preventDefault();
			go(prev);
		}
		if (e.key === 'ArrowRight') {
			e.preventDefault();
			go(next);
		}
	};
	const embedded = useEmbedded();
	const title = current === 'overview' ? 'Dashboards' : META[current].title;
	// under a dashboard's tiles the page header, switcher and context are the dashboard page's own
	if (embedded)
		return (
			<div className={s.embedded}>
				{actions ? <div className={s.embedActions}>{actions}</div> : null}
				{children}
			</div>
		);
	return (
		<div className={w.page}>
			<div className={w.inner}>
				<div className={s.frame}>
					{ctx.banner ? <p className={s.banner}>{ctx.banner}</p> : null}
					<div className={s.headRow}>
						<div>
							<p className={s.crumbs}>
								{current === 'overview' ? (
									'Dashboards'
								) : (
									<>
										<Link href="/dashboards">Dashboards</Link> / {title}
									</>
								)}
							</p>
							<h1 className={s.title}>{title}</h1>
							{question ? <p className={s.question}>{question}</p> : null}
						</div>
						<div
							className={s.nav}
							ref={nav}
							onKeyDown={onKey}
							role="group"
							aria-label="Dashboard navigation"
						>
							<button
								type="button"
								className={s.arrow}
								onClick={() => go(prev)}
								disabled={!prev}
								aria-label={
									prev
										? `Previous: ${prev === 'overview' ? 'All dashboards' : META[prev].title}`
										: 'No previous dashboard'
								}
							>
								←
							</button>
							<span className={s.pos} aria-live="polite">
								View {at + 1} / {order.length}
							</span>
							<button
								type="button"
								className={s.arrow}
								onClick={() => go(next)}
								disabled={!next}
								aria-label={
									next
										? `Next: ${META[next as DashboardId].title}`
										: 'No next dashboard'
								}
							>
								→
							</button>
						</div>
					</div>
					<nav className={s.tabs} aria-label="Dashboards" onKeyDown={onKey}>
						{order.map((d) => (
							<Link
								key={d}
								href={href(d)}
								className={`${s.tab} ${d === current ? s.tabOn : ''}`}
								aria-current={d === current ? 'page' : undefined}
							>
								{d === 'overview' ? 'All dashboards' : META[d].title}
							</Link>
						))}
					</nav>
					<div className={s.headRow}>
						<div className={s.context}>
							<span className={s.chip}>{ctx.organisation}</span>
							{ctx.cutoff ? (
								<span className={s.chip}>Actuals to {month(ctx.cutoff)}</span>
							) : null}
							{ctx.forecast_version ? (
								<span className={s.chip}>
									Forecast: {ctx.forecast_version.name} ·{' '}
									{ctx.forecast_version.status}
								</span>
							) : null}
							<span className={s.chip}>
								Reporting currency:{' '}
								{scaleLabel({ currency: ctx.currency, scale: ctx.scale })}
							</span>
							<span className={s.chip}>
								Scope:{' '}
								{ctx.scope.all
									? 'Group'
									: [...ctx.scope.entities, ...ctx.scope.business_units].join(
											', ',
										) || 'none'}
							</span>
						</div>
						{actions}
					</div>
					{children}
				</div>
			</div>
		</div>
	);
}
