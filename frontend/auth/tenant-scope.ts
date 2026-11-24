// The caller's organisation, for the frontend's own tables (roadmap spec 0.3). The backend decides it (tenancy):
// the frontend asks with the signed identity and never takes an organisation from the browser.
import { NextResponse } from 'next/server';
import { getTenant } from '@/lib/tenant/server';

export async function callerTenantId(userId: string): Promise<string | null> {
	return (await getTenant(userId))?.tenant_id ?? null;
}

export const noOrganisation = () =>
	NextResponse.json(
		{ error: 'Your account is not assigned to an organisation yet. Ask an administrator.' },
		{ status: 403 },
	);

export const platformAdminsOnly = () =>
	NextResponse.json({ error: 'Platform administrators only.' }, { status: 403 });
