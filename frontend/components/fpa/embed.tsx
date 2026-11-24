'use client';

/* Whether an FP&A screen is drawn under a dashboard's tiles (the platform dashboard page) rather than as a page of
   its own. Embedded, a screen leaves out what the tiles above already show (its header, KPI strip and charts) and
   keeps its tools: tables, builders, dialogs. */

import { createContext, useContext, type ReactNode } from 'react';
import w from '@/components/work/work.module.css';

export const Embedded = createContext(false);

export function useEmbedded(): boolean {
	return useContext(Embedded);
}

/** The page wrapper of a stand-alone FP&A screen; nothing extra when embedded under a dashboard's tiles. */
export function PageShell({ children }: { children: ReactNode }) {
	const embedded = useEmbedded();
	if (embedded) return <>{children}</>;
	return (
		<div className={w.page}>
			<div className={w.inner}>{children}</div>
		</div>
	);
}
