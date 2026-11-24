/* How a work item's title reads on Home: the API sends "title · subject · process" (or, for a gate step,
   "G2 · Model policy · process"). A card shows the title and the subject, so three "Decide the remediation route"
   cards can be told apart, and a gate code is spelled out as the action ("Decide gate 2 — Model policy"), never bare. */

const GATE = /^G(\d+[a-z]?)$/i;

export function itemTitle(raw: string): { title: string; subject: string | null } {
	const parts = raw
		.split(' · ')
		.map((x) => x.trim())
		.filter(Boolean);
	if (!parts.length) return { title: raw, subject: null };
	const gate = parts[0]!.match(GATE);
	if (gate) {
		const name = parts[1];
		return {
			title: name ? `Decide gate ${gate[1]} — ${name}` : `Decide gate ${gate[1]}`,
			subject: parts.slice(2).join(' · ') || null,
		};
	}
	return { title: parts[0]!, subject: parts[1] ?? null };
}

/** "Decide the remediation route · Stage 3 movement in GCC corporate term loans" (title · subject). */
export const itemLine = (raw: string) => {
	const t = itemTitle(raw);
	return t.subject ? `${t.title} · ${t.subject}` : t.title;
};

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** A date or month as people read it, unambiguous: "31 Oct 2026" ("2026-10" → its last day). */
export function asOfDay(v: string | null | undefined): string | null {
	if (!v) return null;
	const m = String(v).match(/^(\d{4})-(\d{2})(?:-(\d{2}))?/);
	if (!m) return null;
	const y = Number(m[1]);
	const mo = Number(m[2]);
	if (mo < 1 || mo > 12) return null;
	const d = m[3] ? Number(m[3]) : new Date(Date.UTC(y, mo, 0)).getUTCDate();
	return `${d} ${MONTHS[mo - 1]} ${y}`;
}

/** Raw long figures in a sentence ("123,664,233.73") in the short form the cards use ("123.7M"); a currency sign in
    front stays where it is. Smaller figures, years and percentages are left as written. */
export function compactFigures(text: string): string {
	return text.replace(
		/(?<![\d.,])(\d{1,3}(?:,\d{3}){2,})(\.\d+)?(?![\d,]|\.\d)/g,
		(all, int: string) => {
			const v = Number(int.replace(/,/g, ''));
			if (!Number.isFinite(v)) return all;
			const [div, suf] = v >= 1e9 ? [1e9, 'B'] : [1e6, 'M'];
			return `${(v / div).toFixed(1)}${suf}`;
		},
	);
}

/** The title's parts with a gate code spelled out: ["Decide gate 2 — Model policy", "Forecast cycle", …]. */
export function titleParts(raw: string): string[] {
	const parts = raw.split(' · ');
	const gate = parts[0]?.trim().match(GATE);
	if (!gate) return parts;
	return [
		parts[1] ? `Decide gate ${gate[1]} — ${parts[1]}` : `Decide gate ${gate[1]}`,
		...parts.slice(2),
	];
}
