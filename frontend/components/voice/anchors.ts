/* Where each figure's eyes and mouth are, in the 512 × 512 full-figure image (public/agents/<id>.webp),
   measured from the renders, and the skin tones around them (for the eyelids and the patch the
   talking mouth is drawn on). Men's mouths sit under the moustache/beard; the patch stays under it. */

export type Anchor = {
	eyes: [number, number][];
	/** eye size (px in the 512 image) */
	ew: number;
	eh: number;
	/** mouth centre and the resting smile's size */
	mouth: [number, number];
	mw: number;
	mh: number;
	/** skin left of / right of / under the mouth */
	skin: [string, string, string];
};

export const ANCHORS: Record<string, Anchor> = {
	khalid: {
		eyes: [
			[221, 165],
			[300, 165],
		],
		ew: 22,
		eh: 28,
		mouth: [259.5, 221],
		mw: 57,
		mh: 20,
		skin: ['#f2b27c', '#f9b885', '#ebac79'],
	},
	rashid: {
		eyes: [
			[222, 163.5],
			[301, 164],
		],
		ew: 22,
		eh: 29,
		mouth: [261, 221],
		mw: 48,
		mh: 16,
		skin: ['#ebab70', '#f0b179', '#eba76f'],
	},
	faisal: {
		eyes: [
			[222, 170],
			[301, 170],
		],
		ew: 22,
		eh: 28,
		mouth: [261, 226],
		mw: 56,
		mh: 20,
		skin: ['#eea66a', '#f6b073', '#e5a063'],
	},
	youssef: {
		eyes: [
			[221.5, 172.5],
			[292.5, 172.5],
		],
		ew: 19,
		eh: 25,
		mouth: [257, 223.5],
		mw: 48,
		mh: 17,
		skin: ['#e7a26e', '#f2ad77', '#e6a16c'],
	},
	omar: {
		eyes: [
			[220.5, 140.5],
			[297.5, 140.5],
		],
		ew: 21,
		eh: 27,
		mouth: [260, 198.5],
		mw: 50,
		mh: 17,
		skin: ['#efad76', '#f1b179', '#f0ae77'],
	},
	noura: {
		eyes: [
			[228, 140],
			[306.5, 140],
		],
		ew: 34,
		eh: 30,
		mouth: [268, 177],
		mw: 44,
		mh: 18,
		skin: ['#fba76c', '#fbab75', '#f2a46a'],
	},
	mariam: {
		eyes: [
			[238, 140],
			[313, 140.5],
		],
		ew: 32,
		eh: 30,
		mouth: [276, 177],
		mw: 42,
		mh: 18,
		skin: ['#fcb075', '#feb27c', '#f0a269'],
	},
	aisha: {
		eyes: [
			[227, 134],
			[305, 134.5],
		],
		ew: 34,
		eh: 30,
		mouth: [266.5, 171],
		mw: 45,
		mh: 18,
		skin: ['#f9a86e', '#fdaf78', '#f09f66'],
	},
	nour: {
		eyes: [
			[220.5, 138],
			[298, 138.5],
		],
		ew: 33,
		eh: 30,
		mouth: [259, 175.5],
		mw: 44,
		mh: 17,
		skin: ['#fcba79', '#ffc587', '#f7b779'],
	},
	salma: {
		eyes: [
			[211, 129],
			[280, 129],
		],
		ew: 20,
		eh: 22,
		mouth: [245, 167],
		mw: 44,
		mh: 16,
		skin: ['#f7b07a', '#feb77f', '#f4ab74'],
	},
};

/** Mix two #rrggbb colours (t = 0 → a, 1 → b), and lighten by `l` (0–1). */
export function mix(a: string, b: string, t = 0.5, l = 0): string {
	const p = (h: string) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
	const [x, y] = [p(a), p(b)];
	const c = x
		.map((v, i) => Math.round(v + (y[i] - v) * t))
		.map((v) => Math.round(v + (255 - v) * l));
	return `#${c.map((v) => v.toString(16).padStart(2, '0')).join('')}`;
}
