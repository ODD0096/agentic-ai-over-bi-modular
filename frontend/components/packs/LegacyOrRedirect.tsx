'use client';

// A retired Budgeting & FP&A screen that has a successor (error round, 20 Nov 2026): while the legacy experience is
// off, the old route goes straight to the screen that replaced it instead of showing a "retired" notice.
import { useRouter } from 'next/navigation';
import { useEffect, type ReactNode } from 'react';
import { useTenant } from '@/lib/tenant/context';
import { legacyFpaOn } from '@/lib/tenant/types';

export function LegacyOrRedirect({ to, children }: { to: string; children: ReactNode }) {
	const tenant = useTenant();
	const router = useRouter();
	const legacy = !!tenant && legacyFpaOn(tenant);
	useEffect(() => {
		if (tenant && !legacy) router.replace(to);
	}, [tenant, legacy, router, to]);
	return legacy ? <>{children}</> : null;
}
