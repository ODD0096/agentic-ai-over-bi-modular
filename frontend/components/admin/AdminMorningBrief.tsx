'use client';

/* Admin → Morning brief: the organisation's default prompt for the Morning brief agent, with its versions (owner,
   12 Nov 2026: "admin can make a default version"). People without a prompt of their own use it; a person's own
   version wins. Each new version needs a reason and is audited; the API checks that the caller administers this
   organisation. */

import { PageHeader } from '@/components/work/ui';
import { MorningBriefPrompt } from '@/components/work/MorningBriefPrompt';
import styles from './admin.module.css';

export function AdminMorningBrief() {
	return (
		<div className={styles.page}>
			<PageHeader
				title="Morning brief"
				sub="The default prompt of the Morning brief agent, which writes each person's brief on the AI Cockpit. A person's own prompt (Personalization) wins over this default."
			/>
			<section className={styles.panel} aria-label="Default prompt">
				<MorningBriefPrompt mode="org" />
			</section>
		</div>
	);
}
