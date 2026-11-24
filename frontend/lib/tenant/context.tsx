'use client';

// The signed-in person's organisation for client components: app name, wording, persona and dashboard home.
import { createContext, useContext, type ReactNode } from 'react';
import type { Tenant } from './types';

const TenantContext = createContext<Tenant | null>(null);

export function TenantProvider({
	tenant,
	children,
}: {
	tenant: Tenant | null;
	children: ReactNode;
}) {
	return <TenantContext.Provider value={tenant}>{children}</TenantContext.Provider>;
}

/** The organisation, or null (no organisation assigned: no data). */
export const useTenant = (): Tenant | null => useContext(TenantContext);

/** The app's name for this organisation (a neutral name before one is known). */
export const useAppName = (): string => useContext(TenantContext)?.app_name ?? 'AI Finance Cockpit';

/** The agent's name for this organisation. */
export const usePersonaName = (): string => useContext(TenantContext)?.persona_name ?? 'Agent';

/** Where this organisation's dashboards live. */
export const useDashboardHome = (): string => '/dashboards';
