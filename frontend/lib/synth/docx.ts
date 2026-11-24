/* The Word report of a canvas page: the synthesis (executive summary, sections with their charts and tables,
   recommendations, open questions), the notes on the page, every saved answer with its data and SQL, and how the
   figures were checked. Charts are native Word charts (editable, with their data). Every word and figure comes from
   the synthesis content (lib/synth/types.ts); Arabic files run right to left with Arabic figures. */

import {
	AlignmentType,
	BorderStyle,
	Document,
	Footer,
	HeadingLevel,
	Packer,
	PageNumber,
	Paragraph,
	ShadingType,
	Table,
	TableCell,
	TableRow,
	TextRun,
	WidthType,
	type IRunOptions,
	type ParagraphChild,
} from 'docx';
import { ChartRun, type ChartRunOptions } from 'docx/charts';
import { deltaTone, isChange } from '@/lib/deltaTone';
import { C, FONT, words } from './style';
import type { SynthAnswer, SynthChart, SynthContent } from './types';

const TABLE_ROWS = 25;
const RAMP = ['9A66EA', C.violet, '3D0099', C.ink, C.muted, '7A3DE3', '2E0070', '8A4DE8', '4B4B55', 'A3A3AD', 'C9B8F5', '1F1F27'];
const font = { ascii: FONT, hAnsi: FONT, cs: FONT, eastAsia: FONT };
const FIGURE = /^[+−-]?(?:[A-Z]{3} |[$€])?\d[\d,.]*(?:[KMB%])?$/;

export async function buildDocx(c: SynthContent): Promise<Uint8Array> {
	const { ar, loc, L } = words(c);
	const s = c.synthesis;
	const align = ar ? AlignmentType.END : AlignmentType.START;
	// right-to-left markers only in an Arabic file (an explicit "false" reads as RTL in some viewers)
	const rtl = ar || undefined;

	const run = (text: string, o: Omit<IRunOptions, 'text'> = {}) => new TextRun({ text: loc(text), font, rightToLeft: rtl, ...o });
	const para = (children: ParagraphChild[] | string, o: Record<string, unknown> = {}) =>
		new Paragraph({
			bidirectional: rtl,
			alignment: AlignmentType.START,
			spacing: { after: 120, line: 300 },
			children: typeof children === 'string' ? [run(children)] : children,
			...o,
		});
	const heading = (text: string, level: (typeof HeadingLevel)[keyof typeof HeadingLevel]) =>
		new Paragraph({ bidirectional: rtl, heading: level, children: [run(text)], spacing: { before: 280, after: 120 }, keepNext: true });
	const bullet = (text: string) => para([run(text)], { bullet: { level: 0 }, spacing: { after: 80, line: 290 } });
	const muted = (text: string, size = 18) => para([run(text, { color: C.muted, size, sizeComplexScript: size })], { spacing: { after: 100 } });
	const takeaway = (text: string) =>
		para([run(text, { bold: true })], {
			shading: { type: ShadingType.CLEAR, color: 'auto', fill: 'F6F2FF' },
			border: ar ? { right: { style: BorderStyle.SINGLE, size: 24, color: C.lime, space: 8 } } : { left: { style: BorderStyle.SINGLE, size: 24, color: C.lime, space: 8 } },
			indent: ar ? { right: 120 } : { left: 120 },
			spacing: { before: 120, after: 200 },
		});

	const cell = (text: string, o: { head?: boolean; figure?: boolean; color?: string; width?: number } = {}) =>
		new TableCell({
			width: o.width ? { size: o.width, type: WidthType.PERCENTAGE } : undefined,
			shading: o.head ? { type: ShadingType.CLEAR, color: 'auto', fill: C.card } : undefined,
			margins: { top: 60, bottom: 60, left: 90, right: 90 },
			children: [
				new Paragraph({
					bidirectional: rtl,
					alignment: o.figure ? align : AlignmentType.START,
					children: [run(text, { bold: !!o.head, color: o.head ? C.muted : o.color, size: o.head ? 17 : 18, sizeComplexScript: o.head ? 17 : 18 })],
				}),
			],
		});
	const borders = {
		top: { style: BorderStyle.SINGLE, size: 4, color: C.line },
		bottom: { style: BorderStyle.SINGLE, size: 4, color: C.line },
		left: { style: BorderStyle.NONE, size: 0, color: 'FFFFFF' },
		right: { style: BorderStyle.NONE, size: 0, color: 'FFFFFF' },
		insideHorizontal: { style: BorderStyle.SINGLE, size: 4, color: C.line },
		insideVertical: { style: BorderStyle.NONE, size: 0, color: 'FFFFFF' },
	};
	const table = (head: string[], rows: string[][], widths?: number[], colorOf?: (row: number, col: number, v: string) => string | undefined) =>
		new Table({
			width: { size: 100, type: WidthType.PERCENTAGE },
			visuallyRightToLeft: rtl,
			borders,
			rows: [
				new TableRow({ tableHeader: true, children: head.map((h, i) => cell(h, { head: true, width: widths?.[i] })) }),
				...rows.map(
					(r, ri) =>
						new TableRow({
							cantSplit: true,
							children: r.map((v, i) => cell(v, { figure: i > 0 && FIGURE.test(v), color: colorOf?.(ri, i, v), width: widths?.[i] })),
						}),
				),
			],
		});

	/** A difference reads green, red or black by what it measures (lib/deltaTone.ts). */
	const answerColor = (a: SynthAnswer) => (ri: number, ci: number, v: string) => {
		const col = a.columns[ci];
		if (!col || !isChange(col.key)) return undefined;
		const n = a.values[ri]?.[ci];
		if (typeof n !== 'number' || !v) return undefined;
		const tone = deltaTone(n, `${col.key} ${col.label}`);
		return tone === 'good' ? C.good : tone === 'bad' ? C.bad : C.ink;
	};

	const chart = (ch: SynthChart, title: string): Paragraph | null => {
		if (!ch || ch.type === 'none' || !ch.series.length || ch.categories.length < 2) return null;
		const cats = ch.categories.map(loc);
		const fmt = ch.unit === '%' ? '0.0"%"' : ch.unit.endsWith('M') || ch.unit.endsWith('B') || ch.unit.endsWith('K') ? '#,##0.0' : '#,##0';
		const axisTitle = ch.unit ? loc(ch.unit) : undefined;
		const base = {
			transformation: { width: 600, height: ch.type === 'doughnut' ? 300 : Math.min(360, 90 + cats.length * 28) },
			font: { name: FONT },
			title: { text: loc(title), font: { name: FONT, size: 11, bold: true, color: C.ink } },
			chartArea: { border: 'none' as const },
		};
		let opts: ChartRunOptions;
		if (ch.type === 'doughnut') {
			opts = {
				...base,
				type: 'doughnut',
				categories: cats,
				holeSize: 58,
				series: [{ name: loc(ch.series[0].name), values: ch.series[0].values, colors: RAMP.slice(0, cats.length) }],
				legend: { position: ar ? 'left' : 'right', font: { name: FONT, size: 10 } },
				dataLabels: { value: true, numberFormat: fmt, font: { name: FONT, size: 9, color: C.white } },
			};
		} else if (ch.type === 'line') {
			opts = {
				...base,
				type: 'line',
				categories: cats,
				series: ch.series.map((sr, i) => ({ name: loc(sr.name), values: sr.values, line: { color: i ? 'A3A3AD' : C.violet, width: 2.25 } })),
				markers: false,
				legend: ch.series.length > 1 ? { position: 'bottom', font: { name: FONT, size: 10 } } : false,
				valueAxis: { numberFormat: fmt, title: axisTitle, gridlines: true, font: { name: FONT, size: 9, color: C.muted } },
				categoryAxis: { font: { name: FONT, size: 9 } },
			};
		} else {
			// horizontal bars with the first category on top; a single difference series reads green, red or black
			const order = cats.map((_, i) => i).reverse();
			opts = {
				...base,
				type: 'bar',
				categories: order.map((i) => cats[i]),
				series: ch.series.map((sr, si) => {
					const values = order.map((i) => sr.values[i]);
					const change = isChange(sr.name) || isChange(ch.series[si]?.name);
					return {
						name: loc(sr.name),
						values,
						color: si ? C.violetSoft : C.violet,
						colors: change
							? values.map((v) => {
									const t = deltaTone(v ?? 0, `${sr.name} ${title}`);
									return t === 'good' ? C.good : t === 'bad' ? C.bad : C.ink;
								})
							: undefined,
					};
				}),
				gapWidth: 60,
				legend: ch.series.length > 1 ? { position: 'bottom', font: { name: FONT, size: 10 } } : false,
				dataLabels: { value: true, numberFormat: fmt, position: 'outsideEnd', font: { name: FONT, size: 9, color: C.ink } },
				valueAxis: { numberFormat: fmt, title: axisTitle, gridlines: true, font: { name: FONT, size: 9, color: C.muted } },
				categoryAxis: { font: { name: FONT, size: 9 } },
			};
		}
		return new Paragraph({ bidirectional: rtl, alignment: AlignmentType.CENTER, keepNext: true, children: [new ChartRun(opts)], spacing: { before: 80, after: 80 } });
	};

	const answerBlock = (a: SynthAnswer, n: number, withText: boolean) => {
		const out: (Paragraph | Table)[] = [];
		const ch = a.chart ? chart(a.chart, a.question) : null;
		if (ch) out.push(ch);
		out.push(table(a.columns.map((col) => col.label), a.rows.slice(0, TABLE_ROWS), undefined, answerColor(a)));
		if (a.row_count > TABLE_ROWS) out.push(muted(L('rows_note', TABLE_ROWS)));
		out.push(muted(`${L('source')}: ${L('saved_answer')} ${n} · ${a.question}`));
		if (withText && a.text) out.push(para([run(`${L('answer_note')}: `, { bold: true }), run(a.text)]));
		return out;
	};

	const body: (Paragraph | Table)[] = [];
	const title = s?.title || c.page.title;
	// ---------------------------------------------------------------- title block
	body.push(
		new Paragraph({ bidirectional: rtl, children: [run(L('synthesis').toUpperCase(), { color: C.violet, bold: true, size: 18, sizeComplexScript: 18, characterSpacing: 40 })], spacing: { after: 60 } }),
		new Paragraph({ bidirectional: rtl, heading: HeadingLevel.TITLE, children: [run(title, { size: 48, sizeComplexScript: 48, bold: true, color: C.ink })], spacing: { after: 120 } }),
		muted(
			[c.meta.bank, c.page.space_name && `${L('space')}: ${c.page.space_name}`, `${L('page')}: ${c.page.title}`, `${L('generated')}: ${c.meta.generated_label}`]
				.filter(Boolean)
				.join(' · '),
			19,
		),
	);
	if (c.money.note) body.push(muted(c.money.note));

	if (s) {
		// ---------------------------------------------------------------- executive summary
		body.push(heading(L('executive_summary'), HeadingLevel.HEADING_1));
		body.push(para([run(s.headline, { bold: true, size: 26, sizeComplexScript: 26 })], { spacing: { after: 160, line: 320 } }));
		s.bullets.forEach((b) => body.push(bullet(b)));
		// ---------------------------------------------------------------- sections
		s.sections.forEach((sec) => {
			body.push(heading(sec.heading, HeadingLevel.HEADING_1));
			sec.paragraphs.forEach((p) => body.push(para(p)));
			if (sec.takeaway) body.push(takeaway(sec.takeaway));
			if (sec.answers.length)
				body.push(muted(`${L('answers_used')}: ${sec.answers.map((i) => `${i}. ${c.answers[i - 1]?.question ?? ''}`).join(' · ')}`));
			sec.answers.forEach((i) => {
				const a = c.answers[i - 1];
				if (a) body.push(...answerBlock(a, i, false));
			});
		});
		// ---------------------------------------------------------------- recommendations
		if (s.recommendations.length) {
			body.push(heading(L('recommendations'), HeadingLevel.HEADING_1));
			body.push(table([L('action'), L('owner'), L('why')], s.recommendations.map((r) => [r.action, r.owner, r.why]), [46, 16, 38]));
		}
		if (s.open_questions.length) {
			body.push(heading(L('open_questions'), HeadingLevel.HEADING_1));
			s.open_questions.forEach((q) => body.push(bullet(q)));
		}
	} else {
		body.push(muted(L('no_synthesis')));
	}

	if (c.notes.trim()) {
		body.push(heading(L('your_notes'), HeadingLevel.HEADING_1));
		c.notes
			.split(/\n+/)
			.filter((t) => t.trim())
			.forEach((t) => body.push(para(t)));
	}

	// ---------------------------------------------------------------- appendix: every saved answer
	body.push(heading(L('saved_answers'), HeadingLevel.HEADING_1));
	c.answers.forEach((a, i) => {
		body.push(heading(`${i + 1}. ${a.question}`, HeadingLevel.HEADING_2));
		body.push(muted(`${L('saved_by')}: ${a.saved_by || '—'} · ${L('saved_at')}: ${a.saved_at_label || '—'}`));
		if (!s) body.push(...answerBlock(a, i + 1, true));
		else {
			if (a.text) body.push(para([run(`${L('answer_note')}: `, { bold: true }), run(a.text)]));
			body.push(table(a.columns.map((col) => col.label), a.rows.slice(0, TABLE_ROWS), undefined, answerColor(a)));
			if (a.row_count > TABLE_ROWS) body.push(muted(L('rows_note', TABLE_ROWS)));
		}
		if (a.sql)
			body.push(
				new Paragraph({
					children: [new TextRun({ text: a.sql, font: { ascii: 'Courier New', hAnsi: 'Courier New', cs: 'Courier New' }, size: 16, color: '3D0099' })],
					shading: { type: ShadingType.CLEAR, color: 'auto', fill: 'F6F2FF' },
					spacing: { before: 80, after: 160 },
				}),
			);
	});

	// ---------------------------------------------------------------- method
	body.push(heading(L('method'), HeadingLevel.HEADING_1));
	body.push(para(L('method_text')));
	if (c.money.note) body.push(para(c.money.note));
	if (s)
		body.push(
			muted(
				[s.model, s.grounding.grounded ? '✓' : `✗ ${s.grounding.ungrounded_numbers.join(', ')}`].filter(Boolean).join(' · '),
			),
		);

	const doc = new Document({
		creator: 'Frontier Finance',
		title: loc(title),
		description: loc(`${L('synthesis')} · ${c.page.title}`),
		styles: {
			default: { document: { run: { font, size: 21, sizeComplexScript: 21, color: C.ink, rightToLeft: rtl } } },
			paragraphStyles: [
				{ id: 'Heading1', name: 'Heading 1', basedOn: 'Normal', next: 'Normal', quickFormat: true, run: { font, size: 30, sizeComplexScript: 30, bold: true, color: C.ink }, paragraph: { spacing: { before: 320, after: 120 } } },
				{ id: 'Heading2', name: 'Heading 2', basedOn: 'Normal', next: 'Normal', quickFormat: true, run: { font, size: 24, sizeComplexScript: 24, bold: true, color: C.violet }, paragraph: { spacing: { before: 240, after: 80 } } },
				{ id: 'Title', name: 'Title', basedOn: 'Normal', next: 'Normal', run: { font, size: 48, sizeComplexScript: 48, bold: true } },
			],
		},
		sections: [
			{
				properties: { page: { margin: { top: 1134, bottom: 1134, left: 1134, right: 1134 } } },
				footers: {
					default: new Footer({
						children: [
							new Paragraph({
								bidirectional: rtl,
								alignment: align,
								children: [
									run(`${c.meta.bank} · ${title} · `, { color: C.muted, size: 16, sizeComplexScript: 16 }),
									new TextRun({ children: [PageNumber.CURRENT], font, color: C.muted, size: 16 }),
								],
							}),
						],
					}),
				},
				children: body,
			},
		],
	});
	return new Uint8Array(await Packer.toBuffer(doc));
}
