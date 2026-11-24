/* What `POST /api/canvas/pages/{id}/synthesis` returns (auto_ontology/server/ecl_dashboard/synth.py):
   everything a Word report, a PowerPoint or an Excel workbook of a canvas page shows. */

export type SynthFormat = 'docx' | 'pptx' | 'xlsx';
export type ColumnKind = 'text' | 'date' | 'amount' | 'pct' | 'pct100' | 'count' | 'number';

export type SynthColumn = { key: string; label: string; kind: ColumnKind };

export type SynthChart = {
	type: 'bar' | 'line' | 'doughnut' | 'none';
	categories: string[];
	series: { name: string; values: number[] }[];
	/** "AED M", "USD M", "%" or "" */
	unit: string;
	category_label: string;
	applied_preference: string | null;
};

export type SynthAnswer = {
	question: string;
	text: string;
	sql: string;
	saved_by: string;
	saved_at: string;
	saved_at_label: string;
	renderer: string;
	columns: SynthColumn[];
	/** the cells as the answer shows them (amounts already in the display currency) */
	rows: string[][];
	/** the cells as values for the workbook: amounts in the display currency, ratios as fractions */
	values: (string | number | null)[][];
	row_count: number;
	chart: SynthChart | null;
};

export type SynthSection = { heading: string; answers: number[]; paragraphs: string[]; takeaway: string };
export type SynthRec = { action: string; owner: string; why: string };

export type Synthesis = {
	title: string;
	headline: string;
	bullets: string[];
	sections: SynthSection[];
	recommendations: SynthRec[];
	open_questions: string[];
	grounding: { grounded: boolean; ungrounded_numbers: string[]; attempts: number };
	model: string;
	stored: boolean;
};

export type SynthContent = {
	format: SynthFormat;
	lang: 'en' | 'ar';
	page: { id: number; title: string; space_name: string; updated_at: string };
	money: { currency: string; rate: number; symbol: string; source: string; note: string };
	meta: { bank: string; generated_at: string; generated_label: string; answers: number; skill_custom: boolean; applied_preference: string | null };
	labels: Record<string, string>;
	answers: SynthAnswer[];
	notes: string;
	synthesis: Synthesis | null;
};
