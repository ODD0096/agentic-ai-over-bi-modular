/** What POST /api/ecl-dashboard/report/content returns (auto_ontology/server/ecl_dashboard/report.py). */

export type SectionKey = 'stages' | 'countries' | 'products' | 'sectors' | 'trend';

export type ReportNote = { title: string; text: string; calc: string; source: string };

export type ReportChart = {
	/** 'table' when the reader prefers tables to charts */
	type: 'bar' | 'doughnut' | 'line' | 'table';
	/** usd_m: values are USD millions; count: plain counts */
	unit: 'usd_m' | 'count';
	categories: string[];
	/** name is a key into labels */
	series: { name: string; values: number[] }[];
};

export type ReportSection = {
	title: SectionKey;
	chart: ReportChart;
	/** columns are keys into labels; rows are display strings */
	table: { columns: string[]; rows: string[][] };
	source: string;
	takeaway: string;
	notes: ReportNote[];
};

export type ReportKpi = {
	key: string;
	/** a key into labels */
	label: string;
	display: string;
	delta_display: string;
	base_display: string;
	source: string;
	calc: string;
};

export type ReportContent = {
	meta: {
		bank: string;
		lang: 'en' | 'ar';
		as_of: string;
		base_date: string;
		as_of_label: string;
		base_label: string;
		period: 'mom' | '3m' | 'qtd' | 'ytd';
		period_label: string;
		region: string;
		product: string;
		database: string;
		snapshots: { first: string; last: string; count: number };
		data_version: string;
		generated_at: string;
		skill: { custom: boolean; hash: string };
		stored: boolean;
	};
	labels: Record<string, string>;
	kpis: ReportKpi[];
	sections: Record<SectionKey, ReportSection>;
	summary: { headline: string; bullets: string[]; notes: ReportNote[] };
	recommendations: { action: string; owner: string; why: string }[];
	grounding: { grounded: boolean; ungrounded_numbers: string[]; attempts: number };
	model: string;
	narrative_fallback: boolean;
	applied_preference: { preference: string; sections: SectionKey[]; note: string } | null;
	sources: { table: string; columns: string; use: string }[];
	method: { figure: string; how: string }[];
	/** the reader's display currency (Personalization); amounts in the content are USD */
	money?: { currency: string; rate: number; symbol: string; source: string };
};
