/* The PowerPoint report, built from the report content (lib/report/types.ts) with pptxgenjs.

   House style: violet #5e6ad2, lime #4cb782, ink #0B0B0F on white, in Arial (a font a .pptx cannot carry
   falls back to a serif on machines without it; Arial is everywhere and writes Arabic). Arabic decks run right
   to left, with the layout mirrored and figures written as the app writes them.
   Charts are native PowerPoint charts (editable, with their data). Every word comes from the content's
   labels and every figure from its values: nothing here is typed in. Each slide carries its source and
   the as-of date; the evidence and the calculations behind it are in the speaker notes. */

import PptxGenJS from 'pptxgenjs';
import { arabicFigures } from './arabic';
import type { ReportContent, ReportNote, ReportSection, SectionKey } from './types';

const VIOLET = '5A00DB';
const VIOLET_SOFT = 'C9B8F5';
const VIOLET_TINT = 'E6DCFB';
const LIME = 'B6F23A';
const INK = '0B0B0F';
const MUTED = '6C6C76';
const CARD = 'F4F4F5';
const LINE = 'E3E3E8';
const WHITE = 'FFFFFF';
// dark enough for white percentage labels, light to dark by severity or size
const RAMP = ['3D0099', '5A00DB', '7A3DE3', '9A66EA', INK, MUTED, '2E0070', '8A4DE8', '4B4B55'];
const STAGE_RAMP = ['9A66EA', '5A00DB', '3D0099'];

const FIGURE = /^[−+-]?\$?\d[\d,.]*(?:[KMB%]| ?pp)?$/;
const W = 13.333; // LAYOUT_WIDE
const H = 7.5;
const M = 0.55;

type Box = { x: number; y: number; w: number; h: number };
type Slide = ReturnType<PptxGenJS['addSlide']>;

/** The largest font size (points) at which a text fits its box, from `base` down to `min` (slidepoise's rule:
    fit text to explicit boxes rather than letting it overflow). Arial averages about half an em per character;
    Arabic is a little narrower. */
export function fitSize(text: string, w: number, h: number, base: number, min: number, arabic = false): number {
	const perChar = arabic ? 0.47 : 0.52;
	for (let size = base; size > min; size -= 0.5) {
		const charsPerLine = Math.max(1, Math.floor((w * 72) / (size * perChar)));
		const lines = text.split('\n').reduce((n, part) => n + Math.max(1, Math.ceil(part.length / charsPerLine)), 0);
		if (lines * size * 1.22 <= h * 72) return size;
	}
	return min;
}

/** A chart is drawn only from sound data: every series as long as the categories, every value a finite number. */
export function chartProblem(ch: { categories: string[]; series: { values: unknown[] }[] }): string | null {
	if (!ch.categories.length) return 'no categories';
	if (!ch.series.length) return 'no series';
	for (const s of ch.series) {
		if (s.values.length !== ch.categories.length) return 'a series does not match its categories';
		if (s.values.some((v) => typeof v !== 'number' || !Number.isFinite(v))) return 'a value is not a number';
	}
	return null;
}

export async function buildDeck(c: ReportContent): Promise<Uint8Array> {
	const ar = c.meta.lang === 'ar';
	const loc = (s: string) => (ar ? arabicFigures(s) : s);
	const L = (key: string) => loc(c.labels[key] ?? key);
	// Inter Tight cannot be embedded in a .pptx and is missing on most machines, where PowerPoint and Keynote fall
	// back to a serif; Arial (Arabic-capable too) keeps every heading readable everywhere.
	const head = 'Arial';
	const body = 'Arial';
	const start = ar ? ('right' as const) : ('left' as const);
	const end = ar ? ('left' as const) : ('right' as const);
	// mirror the layout in Arabic: a box placed from the left in English is placed from the right
	const X = (x: number, w: number) => (ar ? W - x - w : x);
	const text = { fontFace: body, color: INK, rtlMode: ar, lang: ar ? 'ar-SA' : 'en-US', align: start, margin: 0 };

	const pptx = new PptxGenJS();
	pptx.layout = 'LAYOUT_WIDE';
	pptx.rtlMode = ar;
	pptx.theme = { headFontFace: head, bodyFontFace: body };
	pptx.author = 'Frontier Finance';
	pptx.company = c.meta.bank;
	pptx.title = `${c.labels.report_title} · ${c.meta.bank} · ${c.meta.as_of_label}`;

	const tables = c.sources.map((s) => s.table).join(', ');
	const dateLine = loc(`${c.meta.bank} · ${L('as_of')} ${c.meta.as_of_label} · ${L('compared_with')} ${c.meta.base_label}`);

	const notesOf = (notes: ReportNote[]) =>
		loc(
			notes
				.map(
					(n) =>
						`${n.title}\n${n.text}` +
						(n.calc ? `\n${c.labels.calculation}: ${n.calc}` : '') +
						(n.source ? `\n${c.labels.source}: ${n.source}` : ''),
				)
				.join('\n\n'),
		);

	/** Title bar, source line and as-of date: the frame of every content slide. */
	const frame = (title: string, source: string): Slide => {
		const s = pptx.addSlide();
		s.background = { color: WHITE };
		s.addShape(pptx.ShapeType.rect, { x: X(M, 0.1), y: 0.47, w: 0.1, h: 0.52, fill: { color: VIOLET }, line: { color: VIOLET } });
		s.addText(title, {
			...text, x: X(M + 0.28, W - 2 * M - 0.28), y: 0.38, w: W - 2 * M - 0.28, h: 0.7, fontFace: head,
			fontSize: fitSize(title, W - 2 * M - 0.28, 0.7, 28, 18, ar), bold: true, valign: 'middle',
		});
		// the folio: one style role on every content slide
		s.slideNumber = { x: X(W - M - 0.5, 0.5), y: 0.12, w: 0.5, h: 0.25, fontFace: body, fontSize: 9, color: MUTED, align: end };
		s.addShape(pptx.ShapeType.line, { x: M, y: H - 0.58, w: W - 2 * M, h: 0, line: { color: LINE, width: 0.75 } });
		s.addText(loc(`${c.labels.source}: ${source}`), { ...text, x: X(M, 7.4), y: H - 0.5, w: 7.4, h: 0.3, fontSize: 9, color: MUTED, valign: 'middle' });
		s.addText(dateLine, { ...text, x: X(W - M - 4.9, 4.9), y: H - 0.5, w: 4.9, h: 0.3, fontSize: 9, color: MUTED, align: end, valign: 'middle' });
		return s;
	};

	const takeaway = (s: Slide, line: string, y = 1.28) => {
		if (!line) return;
		s.addShape(pptx.ShapeType.rect, { x: X(M, 0.07), y, w: 0.07, h: 0.62, fill: { color: LIME }, line: { color: LIME } });
		const said = loc(line);
		s.addText(said, { ...text, x: X(M + 0.25, W - 2 * M - 0.25), y, w: W - 2 * M - 0.25, h: 0.62, fontSize: fitSize(said, W - 2 * M - 0.25, 0.62, 15, 10.5, ar), valign: 'middle' });
	};

	const chart = (s: Slide, sec: ReportSection, box: Box) => {
		const ch = sec.chart;
		const problem = chartProblem(ch);
		if (problem) {
			// never a broken or misleading chart: say why it is not drawn
			s.addText(ar ? 'تعذّر رسم هذا الرسم البياني لأن بياناته غير مكتملة.' : `The chart could not be drawn: ${problem}.`, {
				...text, x: X(box.x, box.w), y: box.y + box.h / 2 - 0.3, w: box.w, h: 0.6, fontSize: 12, color: MUTED, align: 'center', valign: 'middle',
			});
			return;
		}
		const cats = ch.categories.map(loc);
		const fmt = ch.unit === 'usd_m' ? '#,##0.0' : '#,##0';
		const axisTitle = ch.unit === 'usd_m' ? L('usd_m') : '';
		const common = {
			x: X(box.x, box.w),
			y: box.y,
			w: box.w,
			h: box.h,
			legendFontFace: body,
			legendFontSize: 11,
			legendColor: INK,
			dataLabelFontFace: body,
			dataLabelFontSize: 10,
			catAxisLabelFontFace: body,
			catAxisLabelFontSize: 11,
			catAxisLabelColor: INK,
			valAxisLabelFontFace: body,
			valAxisLabelFontSize: 10,
			valAxisLabelColor: MUTED,
			valGridLine: { color: LINE, size: 0.5 },
			catGridLine: { style: 'none' as const },
		};
		if (ch.type === 'doughnut') {
			const ser = ch.series[0];
			s.addChart(pptx.ChartType.doughnut, [{ name: L(ser.name), labels: cats, values: ser.values }], {
				...common,
				holeSize: 58,
				showPercent: true,
				showValue: false,
				dataLabelColor: WHITE,
				showLegend: true,
				legendPos: ar ? 'l' : 'r',
				chartColors: sec.title === 'stages' ? STAGE_RAMP : RAMP.slice(0, cats.length),
			});
			return;
		}
		if (ch.type === 'line') {
			s.addChart(
				pptx.ChartType.line,
				ch.series.map((ser) => ({ name: L(ser.name), labels: cats, values: ser.values })),
				{
					...common,
					chartColors: [VIOLET, 'A3A3AD'],
					lineSize: 2.5,
					lineDataSymbol: 'none',
					showLegend: true,
					legendPos: 'b',
					valAxisLabelFormatCode: fmt,
					showValAxisTitle: !!axisTitle,
					valAxisTitle: axisTitle,
					valAxisTitleFontSize: 10,
					valAxisTitleColor: MUTED,
				},
			);
			return;
		}
		// horizontal bars, the largest on top (a bar chart draws its first category at the bottom)
		const order = cats.map((_, i) => i).reverse();
		s.addChart(
			pptx.ChartType.bar,
			ch.series.map((ser) => ({ name: L(ser.name), labels: order.map((i) => cats[i]), values: order.map((i) => ser.values[i]) })),
			{
				...common,
				barDir: 'bar',
				barGrouping: 'clustered',
				barGapWidthPct: 55,
				chartColors: ch.series.length > 1 ? [VIOLET, VIOLET_SOFT] : [VIOLET],
				showLegend: ch.series.length > 1,
				legendPos: 'b',
				showValue: true,
				dataLabelFormatCode: fmt,
				dataLabelPosition: 'outEnd',
				dataLabelColor: INK,
				valAxisLabelFormatCode: fmt,
				showValAxisTitle: !!axisTitle,
				valAxisTitle: axisTitle,
				valAxisTitleFontSize: 10,
				valAxisTitleColor: MUTED,
			},
		);
	};

	const table = (s: Slide, columns: string[], rows: string[][], box: Omit<Box, 'h'>, fontSize = 11) => {
		const cols = ar ? [...columns].reverse() : columns;
		const head = cols.map((k) => ({
			text: L(k),
			options: { bold: true, color: MUTED, fill: { color: CARD }, fontSize: fontSize - 1, align: start },
		}));
		const body = rows.map((r) => {
			// figures line up at the end of their column, words at the start
			const cells = r.map((v, i) => ({ text: loc(v), options: { align: i > 0 && FIGURE.test(v) ? end : start, bold: i === 0 } }));
			return ar ? cells.reverse() : cells;
		});
		s.addTable([head, ...body], {
			x: X(box.x, box.w),
			y: box.y,
			w: box.w,
			fontFace: text.fontFace,
			fontSize,
			color: INK,
			valign: 'middle',
			border: { type: 'solid', pt: 0.5, color: LINE },
			rowH: 0.3,
			margin: 0.05,
		});
	};

	// ---------------------------------------------------------------- 1. title
	{
		const s = pptx.addSlide();
		s.background = { color: VIOLET };
		s.addText('✦', { ...text, x: X(M, 0.7), y: 0.6, w: 0.7, h: 0.7, fontSize: 30, color: LIME, align: 'center' });
		s.addText(L('report_title'), { ...text, x: X(M, W - 2 * M), y: 2.0, w: W - 2 * M, h: 1.2, fontFace: head, fontSize: 54, bold: true, color: WHITE });
		s.addText(loc(c.meta.bank), { ...text, x: X(M, W - 2 * M), y: 3.25, w: W - 2 * M, h: 0.6, fontFace: head, fontSize: 26, bold: true, color: LIME });
		s.addText(loc(`${c.meta.region} · ${c.meta.product} · ${c.meta.period_label}`), {
			...text, x: X(M, W - 2 * M), y: 4.05, w: W - 2 * M, h: 0.5, fontSize: 18, color: WHITE,
		});
		s.addText(loc(`${c.labels.as_of} ${c.meta.as_of_label} · ${c.labels.compared_with} ${c.meta.base_label}`), {
			...text, x: X(M, W - 2 * M), y: 4.55, w: W - 2 * M, h: 0.45, fontSize: 16, color: VIOLET_TINT,
		});
		s.addText(loc(`${c.labels.prepared_by}${c.model ? ` · ${c.model}` : ''} · ${c.labels.figures_usd}`), {
			...text, x: X(M, W - 2 * M), y: H - 1.0, w: W - 2 * M, h: 0.4, fontSize: 12, color: VIOLET_TINT,
		});
		s.addNotes(notesOf(c.summary.notes.slice(0, 1)));
	}

	// ---------------------------------------------------------------- 2. executive summary
	{
		const s = frame(L('executive_summary'), tables);
		const headline = loc(c.summary.headline);
		s.addText(headline, { ...text, x: X(M, W - 2 * M), y: 1.25, w: W - 2 * M, h: 0.95, fontFace: head, fontSize: fitSize(headline, W - 2 * M, 0.95, 21, 14, ar), bold: true, valign: 'top' });
		s.addText(
			c.summary.bullets.map((b) => ({ text: loc(b), options: { bullet: { indent: 18 }, paraSpaceAfter: 12, breakLine: true } })),
			{ ...text, x: X(M, 6.3), y: 2.35, w: 6.3, h: 4.3, fontSize: 15, valign: 'top' },
		);
		const gx = 7.25;
		const cw = (W - M - gx - 0.15) / 2;
		const chh = 1.02;
		c.kpis.slice(0, 8).forEach((k, i) => {
			const col = i % 2;
			const row = Math.floor(i / 2);
			const x = gx + col * (cw + 0.15);
			const y = 2.35 + row * (chh + 0.12);
			s.addShape(pptx.ShapeType.roundRect, { x: X(x, cw), y, w: cw, h: chh, rectRadius: 0.1, fill: { color: CARD }, line: { color: CARD } });
			s.addText(L(k.label), { ...text, x: X(x + 0.15, cw - 0.3), y: y + 0.07, w: cw - 0.3, h: 0.26, fontSize: 10, color: MUTED, valign: 'middle' });
			s.addText(loc(k.display), { ...text, x: X(x + 0.15, cw - 0.3), y: y + 0.33, w: cw - 0.3, h: 0.36, fontFace: head, fontSize: 19, bold: true, valign: 'middle' });
			if (k.delta_display)
				s.addText(loc(`${k.delta_display} ${c.labels.vs} ${k.base_display}`), {
					...text, x: X(x + 0.15, cw - 0.3), y: y + 0.69, w: cw - 0.3, h: 0.28, fontSize: 10, color: MUTED, valign: 'middle',
				});
		});
		s.addNotes(
			notesOf([
				...c.summary.notes,
				...c.kpis.map((k) => ({ title: c.labels[k.label] ?? k.label, text: k.display, calc: k.calc, source: k.source })),
			]),
		);
	}

	// ---------------------------------------------------------------- 3-7. one slide per section
	const order: SectionKey[] = ['stages', 'countries', 'products', 'sectors', 'trend'];
	for (const key of order) {
		const sec = c.sections[key];
		const s = frame(L(key), sec.source);
		takeaway(s, sec.takeaway);
		const top = 2.15;
		const height = H - 0.75 - top - 0.3;
		if (key === 'trend') {
			chart(s, sec, { x: M, y: top, w: W - 2 * M, h: height });
		} else if (sec.chart.type === 'table') {
			table(s, sec.table.columns, sec.table.rows, { x: M, y: top, w: W - 2 * M }, 12);
		} else {
			chart(s, sec, { x: M, y: top, w: 6.9, h: height });
			table(s, sec.table.columns, sec.table.rows, { x: 7.65, y: top + 0.1, w: W - M - 7.65 }, sec.table.columns.length > 4 ? 10 : 11);
		}
		if (c.applied_preference?.sections.includes(key))
			s.addText(L(c.applied_preference.note), { ...text, x: X(M, 6.9), y: H - 0.95, w: 6.9, h: 0.3, fontSize: 10, italic: true, color: MUTED });
		s.addNotes(notesOf(sec.notes));
	}

	// ---------------------------------------------------------------- 8. recommendations
	{
		const s = frame(L('recommendations'), tables);
		const recs = c.recommendations.slice(0, 5);
		const rowH = Math.min(1.05, (H - 0.75 - 1.3) / Math.max(recs.length, 1));
		recs.forEach((r, i) => {
			const y = 1.3 + i * rowH;
			s.addShape(pptx.ShapeType.rect, { x: X(M, 0.07), y: y + 0.08, w: 0.07, h: rowH - 0.25, fill: { color: LIME }, line: { color: LIME } });
			const act = loc(r.action);
			s.addText(act, { ...text, x: X(M + 0.25, 9.2), y: y + 0.04, w: 9.2, h: 0.52, fontSize: fitSize(act, 9.2, 0.52, 14, 10, ar), bold: true, valign: 'top' });
			if (r.why) s.addText(loc(r.why), { ...text, x: X(M + 0.25, 9.2), y: y + 0.58, w: 9.2, h: 0.32, fontSize: 11.5, color: MUTED, valign: 'top' });
			s.addShape(pptx.ShapeType.roundRect, { x: X(W - M - 2.6, 2.6), y: y + 0.1, w: 2.6, h: 0.38, rectRadius: 0.19, fill: { color: VIOLET_TINT }, line: { color: VIOLET_TINT } });
			s.addText(loc(r.owner), { ...text, x: X(W - M - 2.6, 2.6), y: y + 0.1, w: 2.6, h: 0.38, fontSize: 11, bold: true, color: VIOLET, align: 'center', valign: 'middle' });
		});
		s.addNotes(notesOf(c.summary.notes));
	}

	// ---------------------------------------------------------------- 9. sources and method
	{
		const s = frame(L('sources_method'), c.meta.database);
		table(s, ['table', 'columns', 'used_for'], c.sources.map((r) => [r.table, r.columns, r.use]), { x: M, y: 1.3, w: W - 2 * M }, 10);
		table(s, ['figure', 'how'], c.method.map((m) => [m.figure, m.how]), { x: M, y: 3.75, w: 8.3 }, 10);
		const lines = [
			`${c.labels.database}: ${c.meta.database}`,
			`${c.labels.snapshots}: ${c.meta.snapshots.first} – ${c.meta.snapshots.last} (${c.meta.snapshots.count})`,
			`${c.labels.model}: ${c.narrative_fallback ? c.labels.fallback : c.model}`,
			`${c.labels.skill}: ${c.meta.skill.custom ? c.labels.skill_custom : c.labels.skill_default}`,
			c.grounding.grounded ? c.labels.grounded : `${c.labels.not_grounded}: ${c.grounding.ungrounded_numbers.join(', ')}`,
		];
		s.addText(
			lines.map((t) => ({ text: loc(t), options: { paraSpaceAfter: 8, breakLine: true } })),
			{ ...text, x: X(9.2, W - M - 9.2), y: 3.75, w: W - M - 9.2, h: 2.9, fontSize: 11, color: INK, valign: 'top' },
		);
		s.addNotes(notesOf(c.kpis.map((k) => ({ title: c.labels[k.label] ?? k.label, text: k.display, calc: k.calc, source: k.source }))));
	}

	const out = await pptx.write({ outputType: 'nodebuffer' });
	return out instanceof Uint8Array ? out : new Uint8Array(out as ArrayBuffer);
}
