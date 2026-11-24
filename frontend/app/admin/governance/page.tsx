import Link from 'next/link';
import { PageHeader } from '@/components/work/ui';
import { GovernanceCrumb, NotBuilt } from '@/components/admin/governance/GovernanceFrame';
import { GOV_SECTIONS } from '@/components/admin/governance/sections';
import styles from '@/components/admin/admin.module.css';

// Admin → Governance → Governance Overview. The control centre of PROMPT 02 (counts and attention items from read-only
// aggregators) is not built: this page names the five areas and what each covers, and shows no figure.
export default function GovernanceOverviewPage() {
	return (
		<div className={styles.page}>
			<div className="flex flex-col gap-3">
				<GovernanceCrumb />
				<PageHeader
					title="Governance Overview"
					sub="Oversight of what the AI may do, which models run, what was tested, what ran and who changed what. Configuration stays in AI Studio, Predictions, Work, Data and People & Identity."
				/>
			</div>
			<NotBuilt>
				The control centre (counts of agents, models, tests and open exceptions, each with
				its measurement window and last verified time) is not built yet. Until it reads real
				receipts, no governance figure is shown.
			</NotBuilt>
			<ul className="m-0 grid list-none grid-cols-1 gap-2.5 p-0 md:grid-cols-2">
				{GOV_SECTIONS.map((s) => (
					<li key={s.slug} className={styles.panel}>
						<h2>
							<Link
								href={`/admin/governance/${s.slug}`}
								className="text-inherit underline-offset-2 hover:underline"
							>
								{s.title} →
							</Link>
						</h2>
						<p className="m-0 leading-normal text-[var(--a-muted)]">{s.sub}</p>
						<p className="m-0 text-[12px] text-[var(--a-text-2)]">
							{s.tabs.map((t) => t.label).join(' · ')}
						</p>
					</li>
				))}
			</ul>
		</div>
	);
}
