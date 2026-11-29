/* Whether a figure on this screen is the Company Brain's certified fact (M7 B-05): the same value at the same version,
   or an honest state — not current, certification pending, a conflict, not approved, or not confirmed. Only a
   certified figure is called certified; a stale or conflicting one never reads as the approved figure. */

import styles from './work.module.css';

export type BrainCertified = {
	state:
		| 'CERTIFIED'
		| 'STALE'
		| 'PROJECTION_PENDING'
		| 'CONFLICT'
		| 'NOT_APPROVED'
		| 'UNAVAILABLE';
	message: string;
	business_object_id: string | null;
	certified_value: number | null;
	last_certified_value: number | null;
	shown_value: number | null;
	source_version: string | null;
	shown_version: string | null;
	approved_by_name: string | null;
};

const LABEL: Record<BrainCertified['state'], string> = {
	CERTIFIED: 'Certified',
	STALE: 'Not current',
	PROJECTION_PENDING: 'Certification pending',
	CONFLICT: 'Conflict',
	NOT_APPROVED: 'Not approved',
	UNAVAILABLE: 'Not confirmed',
};
const TONE: Record<BrainCertified['state'], string> = {
	CERTIFIED: styles.badgeOk,
	STALE: styles.badgeWarn,
	PROJECTION_PENDING: styles.badgeInfo,
	CONFLICT: styles.badgeBad,
	NOT_APPROVED: styles.badge,
	UNAVAILABLE: styles.badge,
};

const num = (v: number | null) =>
	v === null
		? 'n/a'
		: v.toLocaleString('en', { minimumFractionDigits: 1, maximumFractionDigits: 1 });

/** The state as a badge (its explanation on hover), for a table row. */
export function BrainBadge({ b }: { b: BrainCertified | null | undefined }) {
	if (!b) return null;
	return (
		<span className={TONE[b.state]} title={b.message}>
			{LABEL[b.state]}
		</span>
	);
}

/** The state with what it rests on: version and approver when certified, both figures when they disagree. */
export function BrainState({
	b,
	scale = 1,
	what,
}: {
	b: BrainCertified | null | undefined;
	/** the figure it is about, e.g. "EBITDA, horizon" */
	what?: string;
	/** what the figures are divided by on this screen (e.g. 1e6 for USD m) */
	scale?: number;
}) {
	if (!b) return null;
	const v = (x: number | null) => num(x === null ? null : x / scale);
	const detail =
		b.state === 'CERTIFIED'
			? ` Version ${b.source_version?.slice(0, 12)}${b.approved_by_name ? ` · approved by ${b.approved_by_name}` : ''}.`
			: b.state === 'CONFLICT'
				? ` The Company Brain holds ${v(b.last_certified_value)}; this screen computes ${v(b.shown_value)}.`
				: b.state === 'STALE' && b.last_certified_value !== null
					? ` Last certified ${v(b.last_certified_value)} (version ${b.source_version?.slice(0, 12)}).`
					: '';
	return (
		<p className={styles.small} aria-label="Company Brain certification">
			{what ? `${what}: ` : null}
			<span className={TONE[b.state]}>{LABEL[b.state]}</span> {b.message}
			{detail}
		</p>
	);
}
