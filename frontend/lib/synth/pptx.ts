/* The PowerPoint of a canvas page, in the look of the dashboard report (lib/report/deck.ts): title, executive
   summary, one slide per section of the synthesis with the chart of the answer it rests on, recommendations,
   open questions, one slide per saved answer, and sources and method. Charts are native PowerPoint charts; each slide
   carries its source and date, and the speaker notes carry the questions, the agent's notes and the SQL.
   Every word and figure comes from the synthesis content; Arabic decks run right to left, mirrored. */

import PptxGenJS from 'pptxgenjs';
import { deltaTone, isChange } from '@/lib/deltaTone';
import { C, FONT, words } from './style';
import type { SynthAnswer, SynthChart, SynthContent } from './types';

const W = 13.333;
const H = 7.5;
const M = 0.55;
const RAMP = ['9A66EA', C.violet, '3D0099', C.ink, C.muted, '7A3DE3', '2E0070', '8A4DE8'];
const FIGURE = /^[+−-]?(?:[A-Z]{3} |[$€])?\d[\d,.]*(?:[KMB%])?$/;

type Box = { x: number; y: number; w: number; h: number };
type Slide = ReturnType<PptxGenJS['addSlide']>;

export async function buildPptx(c: SynthContent): Promise<Uint8Array> {
	const { ar, loc, L } = words(c);
	const s = c.synthesis;
	const title = s?.title || c.page.title;
	const start = ar ? ('right' as const) : ('left' as const);
	const end = ar ? ('left' as const) : ('right' as const);
	const X = (x: number, w: number) => (ar ? W - x - w : x);
	const text = { fontFace: FONT, color: C.ink, rtlMode: ar, lang: ar ? 'ar-SA' : 'en-US', align: start, margin: 0 };

	const pptx = new PptxGenJS();
	pptx.layout = 'LAYOUT_WIDE';
	pptx.rtlMode = ar;
	pptx.theme = { headFontFace: FONT, bodyFontFace: FONT };
	pptx.author = 'Frontier Finance';
	pptx.company = c.meta.bank;
	pptx.title = loc(`${title} · ${c.meta.bank}`);

	const dateLine = loc([c.meta.bank, c.page.space_name, c.meta.generated_label].filter(Boolean).join(' · '));
	const sourceOf = (nums: number[]) =>
		nums.length ? `${L('source')}: ${L('saved_answers')} ${nums.join(', ')} · ${c.page.title}` : `${L('source')}: ${c.page.title}`;
	const notesOf = (nums: number[]) =>
		loc(
			nums
				.map((n) => c.answers[n - 1])
				.filter((a): a is SynthAnswer => !!a)
				.map((a, i) => [`${nums[i]}. ${a.question}`, a.text && `${L('answer_note')}: ${a.text}`, a.sql && `${L('sql')}: ${a.sql}`].filter(Boolean).join('\n'))
				.join('\n\n') + (c.money.note ? `\n\n${c.money.note}` : ''),
		);

	const frame = (heading: string, source: string): Slide => {
		const sl = pptx.addSlide();
		sl.background = { color: C.white };
		sl.addShape(pptx.ShapeType.rect, { x: X(M, 0.1), y: 0.47, w: 0.1, h: 0.52, fill: { color: C.violet }, line: { color: C.violet } });
		sl.addText(loc(heading), { ...text, x: X(M + 0.28, W - 2 * M - 0.28), y: 0.38, w: W - 2 * M - 0.28, h: 0.7, fontSize: 26, bold: true, valign: 'middle', fit: 'shrink' });
		sl.addShape(pptx.ShapeType.line, { x: M, y: H - 0.58, w: W - 2 * M, h: 0, line: { color: C.line, width: 0.75 } });
		sl.addText(loc(source), { ...text, x: X(M, 7.6), y: H - 0.5, w: 7.6, h: 0.3, fontSize: 9, color: C.muted, valign: 'middle', fit: 'shrink' });
		sl.addText(dateLine, { ...text, x: X(W - M - 4.7, 4.7), y: H - 0.5, w: 4.7, h: 0.3, fontSize: 9, color: C.muted, align: end, valign: 'middle' });
		return sl;
	};

	const takeaway = (sl: Slide, line: string, y = 1.28) => {
		if (!line) return;
		sl.addShape(pptx.ShapeType.rect, { x: X(M, 0.07), y, w: 0.07, h: 0.62, fill: { color: C.lime }, line: { color: C.lime } });
		sl.addText(loc(line), { ...text, x: X(M + 0.25, W - 2 * M - 0.25), y, w: W - 2 * M - 0.25, h: 0.62, fontSize: 15, valign: 'middle', fit: 'shrink' });
	};

	const chart = (sl: Slide, ch: SynthChart, box: Box, heading: string) => {
		const cats = ch.categories.map(loc);
		const fmt = ch.unit === '%' ? '0.0"%"' : /[KMB]$/.test(ch.unit) ? '#,##0.0' : '#,##0';
		const axisTitle = ch.unit ? loc(ch.unit) : '';
		const common = {
			x: X(box.x, box.w),
			y: box.y,
			w: box.w,
			h: box.h,
			legendFontFace: FONT,
			legendFontSize: 11,
			legendColor: C.ink,
			dataLabelFontFace: FONT,
			dataLabelFontSize: 10,
			catAxisLabelFontFace: FONT,
			catAxisLabelFontSize: 11,
			catAxisLabelColor: C.ink,
			valAxisLabelFontFace: FONT,
			valAxisLabelFontSize: 10,
			valAxisLabelColor: C.muted,
			valGridLine: { color: C.line, size: 0.5 },
			catGridLine: { style: 'none' as const },
		};
		if (ch.type === 'doughnut') {
			const ser = ch.series[0];
			sl.addChart(pptx.ChartType.doughnut, [{ name: loc(ser.name), labels: cats, values: ser.values }], {
				...common,
				holeSize: 58,
				showPercent: false,
				showValue: true,
				dataLabelFormatCode: fmt,
				dataLabelColor: C.white,
				showLegend: true,
				legendPos: ar ? 'l' : 'r',
				chartColors: RAMP.slice(0, cats.length),
			});
			return;
		}
		if (ch.type === 'line') {
			sl.addChart(
				pptx.ChartType.line,
				ch.series.map((ser) => ({ name: loc(ser.name), labels: cats, values: ser.values })),
				{
					...common,
					chartColors: [C.violet, 'A3A3AD', C.violetSoft],
					lineSize: 2.5,
					lineDataSymbol: 'none',
					showLegend: ch.series.length > 1,
					legendPos: 'b',
					valAxisLabelFormatCode: fmt,
					showValAxisTitle: !!axisTitle,
					valAxisTitle: axisTitle,
					valAxisTitleFontSize: 10,
					valAxisTitleColor: C.muted,
				},
			);
			return;
		}
		// horizontal bars, the first category on top; one difference series reads green, red or black per bar
		const order = cats.map((_, i) => i).reverse();
		const single = ch.series.length === 1 && isChange(ch.series[0].name);
		const colors = single
			? order.map((i) => {
					const t = deltaTone(ch.series[0].values[i] ?? 0, `${ch.series[0].name} ${heading}`);
					return t === 'good' ? C.good : t === 'bad' ? C.bad : C.ink;
				})
			: ch.series.length > 1
				? [C.violet, C.violetSoft, '3D0099']
				: [C.violet];
		sl.addChart(
			pptx.ChartType.bar,
			ch.series.map((ser) => ({ name: loc(ser.name), labels: order.map((i) => cats[i]), values: order.map((i) => ser.values[i]) })),
			{
				...common,
				barDir: 'bar',
				barGrouping: 'clustered',
				barGapWidthPct: 55,
				chartColors: colors,
				showLegend: ch.series.length > 1,
				legendPos: 'b',
				showValue: true,
				dataLabelFormatCode: fmt,
				dataLabelPosition: 'outEnd',
				dataLabelColor: C.ink,
				valAxisLabelFormatCode: fmt,
				showValAxisTitle: !!axisTitle,
				valAxisTitle: axisTitle,
				valAxisTitleFontSize: 10,
				valAxisTitleColor: C.muted,
			},
		);
	};

	const table = (sl: Slide, a: SynthAnswer, box: Omit<Box, 'h'>, maxRows: number, fontSize = 11) => {
		const cols = a.columns.map((col) => col.label);
		const order = ar ? cols.map((_, i) => cols.length - 1 - i) : cols.map((_, i) => i);
		const head = order.map((i) => ({ text: loc(cols[i]), options: { bold: true, color: C.muted, fill: { color: C.card }, fontSize: fontSize - 1, align: start } }));
		const body = a.rows.slice(0, maxRows).map((r, ri) =>
			order.map((i) => {
				const v = r[i] ?? '';
				const n = a.values[ri]?.[i];
				const col = a.columns[i];
				const tone = typeof n === 'number' && col && isChange(col.key) ? deltaTone(n, `${col.key} ${col.label}`) : null;
				return {
					text: loc(v),
					options: {
						align: i > 0 && FIGURE.test(v) ? end : start,
						bold: i === 0,
						color: tone === 'good' ? C.good : tone === 'bad' ? C.bad : C.ink,
					},
				};
			}),
		);
		sl.addTable([head, ...body], {
			x: X(box.x, box.w),
			y: box.y,
			w: box.w,
			fontFace: FONT,
			fontSize,
			color: C.ink,
			valign: 'middle',
			border: { type: 'solid', pt: 0.5, color: C.line },
			rowH: 0.3,
			margin: 0.05,
			autoPage: false,
		});
		if (a.row_count > maxRows)
			sl.addText(L('rows_note', maxRows), { ...text, x: X(box.x, box.w), y: H - 0.95, w: box.w, h: 0.28, fontSize: 9, italic: true, color: C.muted });
	};

	// ---------------------------------------------------------------- 1. title
	{
		const sl = pptx.addSlide();
		sl.background = { color: C.violet };
		sl.addText('✦', { ...text, x: X(M, 0.7), y: 0.6, w: 0.7, h: 0.7, fontSize: 30, color: C.lime, align: 'center' });
		sl.addText(L('synthesis').toUpperCase(), { ...text, x: X(M, W - 2 * M), y: 1.75, w: W - 2 * M, h: 0.4, fontSize: 14, bold: true, color: C.lime, charSpacing: ar ? 0 : 2 });
		sl.addText(loc(title), { ...text, x: X(M, W - 2 * M), y: 2.15, w: W - 2 * M, h: 1.5, fontSize: 44, bold: true, color: C.white, valign: 'top', fit: 'shrink' });
		sl.addText(loc([c.meta.bank, c.page.space_name].filter(Boolean).join(' · ')), {
			...text, x: X(M, W - 2 * M), y: 3.85, w: W - 2 * M, h: 0.55, fontSize: 22, bold: true, color: C.lime,
		});
		sl.addText(loc(`${L('page')}: ${c.page.title} · ${L('generated')}: ${c.meta.generated_label}`), {
			...text, x: X(M, W - 2 * M), y: 4.45, w: W - 2 * M, h: 0.45, fontSize: 15, color: C.violetTint,
		});
		if (c.money.note)
			sl.addText(loc(c.money.note), { ...text, x: X(M, W - 2 * M), y: H - 1.0, w: W - 2 * M, h: 0.4, fontSize: 12, color: C.violetTint });
	}

	const all = c.answers.map((_, i) => i + 1);
	if (s) {
		// ---------------------------------------------------------------- 2. executive summary
		{
			const sl = frame(L('executive_summary'), sourceOf(all));
			sl.addText(loc(s.headline), { ...text, x: X(M, W - 2 * M), y: 1.25, w: W - 2 * M, h: 0.95, fontSize: 21, bold: true, valign: 'top', fit: 'shrink' });
			sl.addText(
				s.bullets.map((b) => ({ text: loc(b), options: { bullet: { indent: 18 }, paraSpaceAfter: 12, breakLine: true } })),
				{ ...text, x: X(M, 7.0), y: 2.35, w: 7.0, h: 4.3, fontSize: 15, valign: 'top', fit: 'shrink' },
			);
			const gx = 7.95;
			const gw = W - M - gx;
			sl.addShape(pptx.ShapeType.roundRect, { x: X(gx, gw), y: 2.35, w: gw, h: 4.25, rectRadius: 0.12, fill: { color: C.card }, line: { color: C.card } });
			sl.addText(L('saved_answers'), { ...text, x: X(gx + 0.25, gw - 0.5), y: 2.5, w: gw - 0.5, h: 0.35, fontSize: 11, bold: true, color: C.muted });
			sl.addText(
				c.answers.slice(0, 10).map((a, i) => ({ text: loc(`${i + 1}. ${a.question}`), options: { paraSpaceAfter: 6, breakLine: true } })),
				{ ...text, x: X(gx + 0.25, gw - 0.5), y: 2.9, w: gw - 0.5, h: 3.55, fontSize: 11.5, valign: 'top', fit: 'shrink' },
			);
			sl.addNotes(notesOf(all));
		}

		// ---------------------------------------------------------------- one slide per section
		for (const sec of s.sections) {
			const sl = frame(sec.heading, sourceOf(sec.answers));
			takeaway(sl, sec.takeaway);
			const top = 2.15;
			const height = H - 0.75 - top - 0.3;
			const withChart = sec.answers.map((i) => c.answers[i - 1]).find((a) => a?.chart && a.chart.type !== 'none');
			const first = sec.answers.map((i) => c.answers[i - 1]).find(Boolean);
			const textW = withChart || first ? 5.4 : W - 2 * M;
			sl.addText(
				sec.paragraphs.map((p) => ({ text: loc(p), options: { paraSpaceAfter: 10, breakLine: true } })),
				{ ...text, x: X(M, textW), y: top, w: textW, h: height, fontSize: 14, valign: 'top', fit: 'shrink' },
			);
			const bx = M + textW + 0.4;
			const bw = W - M - bx;
			if (withChart?.chart) chart(sl, withChart.chart, { x: bx, y: top, w: bw, h: height }, withChart.question);
			else if (first) table(sl, first, { x: bx, y: top + 0.05, w: bw }, 12, first.columns.length > 4 ? 10 : 11);
			sl.addNotes(notesOf(sec.answers));
		}

		// ---------------------------------------------------------------- recommendations
		if (s.recommendations.length) {
			const sl = frame(L('recommendations'), sourceOf(all));
			const recs = s.recommendations.slice(0, 5);
			const rowH = Math.min(1.05, (H - 0.75 - 1.3) / Math.max(recs.length, 1));
			recs.forEach((r, i) => {
				const y = 1.3 + i * rowH;
				sl.addShape(pptx.ShapeType.rect, { x: X(M, 0.07), y: y + 0.08, w: 0.07, h: rowH - 0.25, fill: { color: C.lime }, line: { color: C.lime } });
				sl.addText(loc(r.action), { ...text, x: X(M + 0.25, 9.2), y: y + 0.04, w: 9.2, h: 0.52, fontSize: 14, bold: true, valign: 'top', fit: 'shrink' });
				if (r.why) sl.addText(loc(r.why), { ...text, x: X(M + 0.25, 9.2), y: y + 0.58, w: 9.2, h: 0.32, fontSize: 11.5, color: C.muted, valign: 'top', fit: 'shrink' });
				sl.addShape(pptx.ShapeType.roundRect, { x: X(W - M - 2.6, 2.6), y: y + 0.1, w: 2.6, h: 0.38, rectRadius: 0.19, fill: { color: C.violetTint }, line: { color: C.violetTint } });
				sl.addText(loc(r.owner), { ...text, x: X(W - M - 2.6, 2.6), y: y + 0.1, w: 2.6, h: 0.38, fontSize: 11, bold: true, color: C.violet, align: 'center', valign: 'middle' });
			});
			sl.addNotes(notesOf(all));
		}

		// ---------------------------------------------------------------- open questions
		if (s.open_questions.length) {
			const sl = frame(L('open_questions'), sourceOf(all));
			sl.addText(
				s.open_questions.map((q) => ({ text: loc(q), options: { bullet: { indent: 18 }, paraSpaceAfter: 14, breakLine: true } })),
				{ ...text, x: X(M, W - 2 * M), y: 1.35, w: W - 2 * M, h: H - 2.3, fontSize: 17, valign: 'top', fit: 'shrink' },
			);
		}
	}

	// ---------------------------------------------------------------- one slide per saved answer
	c.answers.forEach((a, i) => {
		const sl = frame(`${i + 1}. ${a.question}`, sourceOf([i + 1]));
		const top = 1.35;
		const height = H - 0.75 - top - 0.3;
		if (a.chart && a.chart.type !== 'none') {
			chart(sl, a.chart, { x: M, y: top, w: 6.4, h: height }, a.question);
			table(sl, a, { x: 7.25, y: top + 0.05, w: W - M - 7.25 }, 13, a.columns.length > 3 ? 9.5 : 10.5);
		} else {
			table(sl, a, { x: M, y: top + 0.05, w: W - 2 * M }, 14, a.columns.length > 5 ? 10 : 11);
		}
		sl.addNotes(notesOf([i + 1]));
	});

	// ---------------------------------------------------------------- sources and method
	{
		const sl = frame(`${L('sources')} · ${L('method')}`, c.page.title);
		const rows = c.answers.map((a, i) => [
			{ text: loc(`${i + 1}. ${a.question}`), options: { bold: true } },
			{ text: loc(a.saved_by || '—') },
			{ text: loc(a.saved_at_label || '—') },
		]);
		const head = [L('question'), L('saved_by'), L('saved_at')].map((t) => ({ text: t, options: { bold: true, color: C.muted, fill: { color: C.card } } }));
		sl.addTable([ar ? [...head].reverse() : head, ...rows.map((r) => (ar ? [...r].reverse() : r))], {
			x: M, y: 1.3, w: W - 2 * M, fontFace: FONT, fontSize: 10.5, color: C.ink, valign: 'middle',
			border: { type: 'solid', pt: 0.5, color: C.line }, rowH: 0.3, margin: 0.05, colW: [8.2, 2.2, W - 2 * M - 10.4], autoPage: false,
		});
		const lines = [L('method_text'), c.money.note, s ? [s.model, s.grounding.grounded ? '✓' : `✗ ${s.grounding.ungrounded_numbers.join(', ')}`].filter(Boolean).join(' · ') : L('no_synthesis')]
			.filter(Boolean)
			.map((t) => ({ text: loc(t), options: { paraSpaceAfter: 8, breakLine: true } }));
		sl.addText(lines, { ...text, x: X(M, W - 2 * M), y: Math.min(1.3 + 0.32 * (rows.length + 1) + 0.35, H - 2.1), w: W - 2 * M, h: 1.4, fontSize: 11, valign: 'top', fit: 'shrink' });
		sl.addNotes(notesOf(all));
	}

	const out = await pptx.write({ outputType: 'nodebuffer' });
	return out instanceof Uint8Array ? out : new Uint8Array(out as ArrayBuffer);
}
