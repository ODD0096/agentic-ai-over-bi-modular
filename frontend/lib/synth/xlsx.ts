/* The Excel workbook of a canvas page: a Summary sheet (the page, when, the questions, the written synthesis when there
   is one), one sheet per saved answer with all its rows as values (amounts in the display currency, ratios as
   percentages, dates as dates) and a Sources sheet (question, SQL, who saved it and when). Arabic workbooks read
   right to left. Every value comes from the synthesis content. */

import ExcelJS from 'exceljs';
import { deltaTone, isChange } from '@/lib/deltaTone';
import { C, FONT, words } from './style';
import type { SynthAnswer, SynthColumn, SynthContent } from './types';

const argb = (hex: string) => `FF${hex}`;

function numFmt(col: SynthColumn, symbol: string): string | undefined {
	const signed = isChange(col.key);
	const cur = symbol.trim() === '$' ? '"$"' : symbol.trim() === '€' ? '"€"' : `"${symbol.trim()} "`;
	switch (col.kind) {
		case 'amount':
			return signed ? `+${cur}#,##0.00;-${cur}#,##0.00;${cur}0.00` : `${cur}#,##0.00`;
		case 'pct':
			return signed ? '+0.0%;-0.0%;0.0%' : '0.0%';
		case 'pct100':
			return signed ? '+0.0"%";-0.0"%";0.0"%"' : '0.0"%"';
		case 'count':
			return '#,##0';
		case 'number':
			return signed ? '+#,##0.00;-#,##0.00;0.00' : '#,##0.00';
		case 'date':
			return 'd mmm yyyy';
		default:
			return undefined;
	}
}

/** Excel sheet names: at most 31 characters, none of : \ / ? * [ ], and unique. */
function sheetName(base: string, used: Set<string>): string {
	let name = base.replace(/[:\\/?*[\]]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 28).trim() || 'Sheet';
	let n = 2;
	while (used.has(name.toLowerCase())) name = `${name.slice(0, 26).trim()} ${n++}`;
	used.add(name.toLowerCase());
	return name;
}

export async function buildXlsx(c: SynthContent): Promise<Uint8Array> {
	const { ar, L, loc } = words(c);
	const s = c.synthesis;
	const wb = new ExcelJS.Workbook();
	wb.creator = 'Frontier Finance';
	wb.title = s?.title || c.page.title;
	wb.created = new Date(c.meta.generated_at);
	const used = new Set<string>();
	const view = { rightToLeft: ar, showGridLines: false } as const;
	const head = { font: { name: FONT, bold: true, color: { argb: argb(C.muted) }, size: 10 }, fill: { type: 'pattern' as const, pattern: 'solid' as const, fgColor: { argb: argb(C.card) } } };
	const titleFont = { name: FONT, bold: true, size: 16, color: { argb: argb(C.ink) } };
	const mutedFont = { name: FONT, size: 10, color: { argb: argb(C.muted) } };
	const bodyFont = { name: FONT, size: 11, color: { argb: argb(C.ink) } };

	// ---------------------------------------------------------------- Summary
	const sum = wb.addWorksheet(sheetName(L('summary'), used), { views: [view] });
	sum.getColumn(1).width = 4;
	sum.getColumn(2).width = 110;
	let r = 1;
	const line = (text: string, font: Partial<ExcelJS.Font> = bodyFont, wrap = true) => {
		const cell = sum.getCell(r++, 2);
		cell.value = loc(text);
		cell.font = font;
		cell.alignment = { wrapText: wrap, vertical: 'top', readingOrder: ar ? 'rtl' : 'ltr', horizontal: ar ? 'right' : 'left' };
	};
	line(L('synthesis').toUpperCase(), { name: FONT, bold: true, size: 9, color: { argb: argb(C.violet) } });
	line(s?.title || c.page.title, titleFont);
	line([c.meta.bank, c.page.space_name && `${L('space')}: ${c.page.space_name}`, `${L('page')}: ${c.page.title}`, `${L('generated')}: ${c.meta.generated_label}`].filter(Boolean).join(' · '), mutedFont);
	if (c.money.note) line(c.money.note, mutedFont);
	r++;
	if (s) {
		line(L('executive_summary'), { name: FONT, bold: true, size: 12, color: { argb: argb(C.violet) } });
		line(s.headline, { ...bodyFont, bold: true });
		s.bullets.forEach((b) => line(`• ${b}`));
		r++;
		if (s.recommendations.length) {
			line(L('recommendations'), { name: FONT, bold: true, size: 12, color: { argb: argb(C.violet) } });
			s.recommendations.forEach((x) => line(`• ${x.action} (${L('owner')}: ${x.owner})${x.why ? ` — ${x.why}` : ''}`));
			r++;
		}
	} else {
		line(L('no_synthesis'), mutedFont);
		r++;
	}
	line(L('saved_answers'), { name: FONT, bold: true, size: 12, color: { argb: argb(C.violet) } });
	const sheetOf: string[] = [];
	c.answers.forEach((a, i) => {
		const name = sheetName(`${i + 1} ${a.question}`, used);
		sheetOf.push(name);
		const cell = sum.getCell(r++, 2);
		cell.value = { text: loc(`${i + 1}. ${a.question}`), hyperlink: `#'${name.replace(/'/g, "''")}'!A1` };
		cell.font = { ...bodyFont, color: { argb: argb(C.violet) }, underline: true };
		cell.alignment = { wrapText: true, readingOrder: ar ? 'rtl' : 'ltr', horizontal: ar ? 'right' : 'left' };
	});

	// ---------------------------------------------------------------- one sheet per saved answer
	c.answers.forEach((a: SynthAnswer, i) => {
		const ws = wb.addWorksheet(sheetOf[i], { views: [{ ...view, state: 'frozen', ySplit: 4 }] });
		ws.mergeCells(1, 1, 1, Math.max(a.columns.length, 1));
		const t = ws.getCell(1, 1);
		t.value = loc(`${i + 1}. ${a.question}`);
		t.font = { ...titleFont, size: 13 };
		t.alignment = { wrapText: true, vertical: 'top', readingOrder: ar ? 'rtl' : 'ltr', horizontal: ar ? 'right' : 'left' };
		ws.getRow(1).height = 36;
		ws.mergeCells(2, 1, 2, Math.max(a.columns.length, 1));
		const m = ws.getCell(2, 1);
		m.value = loc([`${L('saved_by')}: ${a.saved_by || '—'}`, `${L('saved_at')}: ${a.saved_at_label || '—'}`, c.money.note].filter(Boolean).join(' · '));
		m.font = mutedFont;
		const header = ws.getRow(4);
		a.columns.forEach((col, ci) => {
			const cell = header.getCell(ci + 1);
			cell.value = col.label;
			cell.font = head.font;
			cell.fill = head.fill;
			cell.border = { bottom: { style: 'thin', color: { argb: argb(C.line) } } };
			cell.alignment = { horizontal: col.kind === 'text' || col.kind === 'date' ? (ar ? 'right' : 'left') : ar ? 'left' : 'right', wrapText: true, vertical: 'middle' };
		});
		header.height = 30;
		a.values.forEach((vals, ri) => {
			const row = ws.getRow(5 + ri);
			a.columns.forEach((col, ci) => {
				const cell = row.getCell(ci + 1);
				let v = vals[ci];
				if (col.kind === 'date' && typeof v === 'string' && /^\d{4}-\d{2}-\d{2}/.test(v)) {
					const d = new Date(`${v.slice(0, 10)}T00:00:00Z`);
					cell.value = Number.isNaN(d.getTime()) ? v : d;
				} else if (col.kind === 'text') {
					// a stage number reads as the answer shows it ("Stage 2"), other words as they are
					cell.value = a.rows[ri]?.[ci] ?? (v == null ? null : String(v));
				} else {
					if (typeof v === 'string' && /^-?\d+(\.\d+)?$/.test(v)) v = Number(v);
					cell.value = v as ExcelJS.CellValue;
				}
				const fmt = numFmt(col, c.money.symbol);
				if (fmt) cell.numFmt = fmt;
				cell.font = bodyFont;
				if (typeof cell.value === 'number' && isChange(col.key)) {
					const tone = deltaTone(cell.value, `${col.key} ${col.label}`);
					cell.font = { ...bodyFont, bold: true, color: { argb: argb(tone === 'good' ? C.good : tone === 'bad' ? C.bad : C.ink) } };
				}
				cell.border = { bottom: { style: 'hair', color: { argb: argb(C.line) } } };
			});
		});
		a.columns.forEach((col, ci) => {
			const longest = Math.max(col.label.length, ...a.rows.slice(0, 50).map((row) => (row[ci] ?? '').length));
			ws.getColumn(ci + 1).width = Math.min(48, Math.max(col.kind === 'text' ? 16 : 14, longest + 4));
		});
		if (a.values.length) ws.autoFilter = { from: { row: 4, column: 1 }, to: { row: 4 + a.values.length, column: a.columns.length } };
	});

	// ---------------------------------------------------------------- Sources
	const src = wb.addWorksheet(sheetName(L('sources'), used), { views: [view] });
	src.columns = [
		{ header: '#', width: 5 },
		{ header: L('question'), width: 60 },
		{ header: L('sql'), width: 90 },
		{ header: L('saved_by'), width: 22 },
		{ header: L('saved_at'), width: 16 },
	];
	src.getRow(1).eachCell((cell) => {
		cell.font = head.font;
		cell.fill = head.fill;
	});
	c.answers.forEach((a, i) => {
		const row = src.addRow([i + 1, loc(a.question), a.sql || '—', a.saved_by || '—', loc(a.saved_at_label || '—')]);
		row.alignment = { wrapText: true, vertical: 'top', readingOrder: ar ? 'rtl' : 'ltr' };
		row.font = bodyFont;
		row.getCell(3).font = { name: 'Courier New', size: 9, color: { argb: 'FF3D0099' } };
	});
	src.addRow([]);
	const meth = src.addRow(['', L('method_text')]);
	meth.font = mutedFont;
	meth.alignment = { wrapText: true, readingOrder: ar ? 'rtl' : 'ltr' };
	if (c.money.note) src.addRow(['', loc(c.money.note)]).font = mutedFont;

	const buf = await wb.xlsx.writeBuffer();
	return new Uint8Array(buf as ArrayBuffer);
}
