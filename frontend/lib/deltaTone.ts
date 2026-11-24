/* Differences read in colour (green, red or black) by what they mean, everywhere in ECL Narrator.

   A difference is a change, movement, delta or variance. Its colour follows its meaning:
   - risk measures (ECL, allowance, loss, impairment, Stage 2/3, PD, LGD, days past due, coverage,
     defaults, migrations): up is unfavourable (red), down is favourable (green);
   - every other measure (exposure, outstanding, cure rate, accounts): up is green, down is red;
   - exactly zero is black.
   A difference always shows its sign: +$1.12M, −0.4%. */

export const TONE = { good: '#2F8A00', bad: '#C4113A', flat: '#0B0B0F' } as const;
export type Tone = keyof typeof TONE;
/** The same tones on the dark screens (documents and decks keep TONE). */
export const SCREEN_TONE = { good: 'var(--ff-ok-text)', bad: 'var(--ff-bad-text)', flat: 'var(--ff-fg)' } as const;

const CHANGE = /\b(change|changes|changed|movement|moved|delta|diff|difference|variance|increase|decrease|growth|grew|shift)\b|Δ|تغير|تغيّر|حركة|فرق|زيادة|انخفاض|نمو/i;
const RISK = /\b(ecl|allowance|provision|provisions|loss|losses|impair\w*|stage[\s_]*[23]|s[23]|pd|lgd|dpd|past[\s_]due|coverage|default\w*|npl|write[\s_-]?offs?|migration\w*|risk)\b|الخسائر|المرحلة|مخصص/i;
const GOOD_UP = /\b(cure|cures|cured|recover\w*|stage[\s_]*1)\b/i;

/** Does this label (or column name, or question) speak of a difference? */
export const isChange = (label: string | undefined | null) => !!label && CHANGE.test(label.replace(/_/g, ' '));

/** The tone of a difference of `value` on the measure named by `label`. */
export function deltaTone(value: number, label: string): Tone {
	if (!Number.isFinite(value) || Math.abs(value) < 1e-9) return 'flat';
	const text = label.replace(/_/g, ' ');
	const upIsBad = RISK.test(text) && !GOOD_UP.test(text);
	return (value > 0) !== upIsBad ? 'good' : 'bad';
}

export const deltaColor = (value: number, label: string) => SCREEN_TONE[deltaTone(value, label)];

/** "+$1.12M" — a formatted figure with its sign (the formatter writes the absolute value). */
export function signed(value: number, fmt: (abs: number) => string): string {
	if (!Number.isFinite(value) || Math.abs(value) < 1e-9) return fmt(0);
	return `${value > 0 ? '+' : '−'}${fmt(Math.abs(value))}`;
}
