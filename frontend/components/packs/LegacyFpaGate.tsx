'use client';

// The deprecated Budgeting & FP&A screens (owner decision, 12 Nov 2026): shown only while the legacy experience is
// switched on (FF_LEGACY_FPA_UI); otherwise one plain notice with where the work lives now. Plans, decisions and audit
// are kept and stay reachable through Projects.
import Link from 'next/link';
import type { ReactNode } from 'react';
import { useTenant } from '@/lib/tenant/context';
import { legacyFpaOn } from '@/lib/tenant/types';
import styles from './packs.module.css';

export function LegacyFpaGate({ title, children }: { title: string; children: ReactNode }) {
	const tenant = useTenant();
	if (!tenant) return null;
	if (legacyFpaOn(tenant)) return <>{children}</>;
	return (
		<div className={styles.retired} role="status">
			<p className={styles.retiredEyebrow}>Retired screen</p>
			<h1 className={styles.retiredTitle}>{title} has been retired</h1>
			<p className={styles.retiredText}>
				The old Budgeting &amp; FP&amp;A screens are switched off while Planning &amp;
				Performance is rebuilt around one process at a time. Plans, budgets, decisions and
				their audit trail are kept.
			</p>
			<div className={styles.retiredActions}>
				<Link href="/projects">Open Projects</Link>
				<Link href="/dashboards">All dashboards</Link>
			</div>
		</div>
	);
}
