'use client';

/* The prepared decision in focus, opened large in the shared centered pop-up (InsightModal): the decision as the
   title, the summary's first sentence as the headline, the facts as AI Insights (each with its verification), the
   options as the recommendations, and the actions. Every line is a row of the decision package. */

import { InsightModal } from '@/components/insight/InsightModal';
import type { Insight } from '@/components/work/types';
import { compactFigures, itemTitle } from './titles';

const firstSentence = (t: string) => {
	const m = t.match(/^.+?[.!?](?=\s|$)/);
	return m ? m[0] : t;
};

export function InsightPopup({ i, onClose }: { i: Insight; onClose: () => void }) {
	const verified = i.claims.filter((c) => c.verification_state === 'VERIFIED').length;
	const evidence = [...new Set(i.claims.flatMap((c) => c.evidence))];
	const opts = [...i.options].sort(
		(a, b) =>
			Number(b.route_key === i.package.recommendation) -
			Number(a.route_key === i.package.recommendation),
	);
	const t = itemTitle(i.title);
	const item = encodeURIComponent(i.item_id);
	return (
		<InsightModal
			eyebrow={t.subject ?? undefined}
			title={t.title}
			headline={compactFigures(firstSentence(i.package.summary))}
			figures={[
				{ label: 'Facts verified', value: `${verified} of ${i.claims.length}` },
				{ label: 'Evidence rows', value: evidence.length },
				{ label: 'Options', value: i.options.length },
				{ label: 'Decides', value: i.decided_by ?? 'You' },
			]}
			insights={i.claims.slice(0, 5).map((c) => ({
				text: compactFigures(c.statement),
				tag: c.verification_state === 'VERIFIED' ? 'Verified' : 'Not in its sources',
				tone: c.verification_state === 'VERIFIED' ? 'ok' : 'high',
			}))}
			actionsTitle="Options"
			actions={opts.map((o) => ({
				accent: o.route_key === i.package.recommendation,
				owner:
					o.route_key === i.package.recommendation
						? 'Recommended'
						: o.origin === 'template'
							? 'Route of the process'
							: 'Proposal',
				text: compactFigures(o.title),
			}))}
			buttons={[
				{ label: 'Ask the agent', href: `/home?cockpit=${item}&ai=1` },
				{ label: 'Open in Focus mode', href: `/home?cockpit=${item}` },
				{ label: 'View evidence', href: `/work/items/${item}?tab=evidence` },
			]}
			onClose={onClose}
		/>
	);
}
