import { notFound } from 'next/navigation';
import { GovernanceFrame } from '@/components/admin/governance/GovernanceFrame';
import { GOV_SECTIONS, govSection } from '@/components/admin/governance/sections';

// Admin → Governance → one of the five destinations after the overview; the sub-sections are page-level tabs (?tab=).
export function generateStaticParams() {
	return GOV_SECTIONS.map((s) => ({ section: s.slug }));
}

export default async function GovernanceSectionPage({
	params,
	searchParams,
}: {
	params: Promise<{ section: string }>;
	searchParams: Promise<{ [key: string]: string | string[] | undefined }>;
}) {
	const { section: slug } = await params;
	const section = govSection(slug);
	if (!section) notFound();
	const asked = (await searchParams).tab;
	const tab = section.tabs.find((t) => t.key === asked) ?? section.tabs[0];
	return <GovernanceFrame section={section} tab={tab} />;
}
