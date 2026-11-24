import { redirect } from 'next/navigation';
import { requireUser } from '@/auth/auth-guards';

// The Cockpit is a pop-up over Work (components/work/Cockpit.tsx); this address opens it there.
export default async function CockpitPage({
	searchParams,
}: {
	searchParams: Promise<{ item?: string; scope?: string; ai?: string }>;
}) {
	await requireUser();
	const { item, scope, ai } = await searchParams;
	const p = new URLSearchParams({ cockpit: item || '1' });
	if (scope) p.set('scope', scope);
	if (ai) p.set('ai', ai);
	redirect(`/work?${p}`);
}
