/* The two simulated walkthroughs of the Data Operations Full-screen Studio package (SAP S/4HANA Cloud, Databricks
   SQL Warehouse), as the package defines them, with neutral example names. Owner, 20 Nov 2026 ("both"): shown next to
   the real Treasury tutorial and marked simulated everywhere — no endpoint here exists (.invalid hosts), no secret is
   real, nothing is connected, run or published. */

export type DemoProfile = {
	id: string;
	title: string;
	unit: string;
	source: string;
	product: string;
	pipeline: string;
	object: string;
	productDesc: string;
	endpoint: string;
	auth: string;
	secret: string;
	client?: string;
	companyCodes?: string;
	api?: string;
	warehouseId?: string;
	catalog?: string;
	schema?: string;
	data: string[][];
	cols: string[];
	map: string[][];
	counts: { raw: number; valid: number; issues: number };
	checks: string[];
};

export const DEMO: Record<'sap' | 'databricks', DemoProfile> = {
	sap: {
		id: 'sap-cloud',
		title: 'SAP S/4HANA Cloud',
		unit: 'USD',
		source: 'Example SAP finance system',
		product: 'finance.actuals',
		pipeline: 'sap_journal_to_finance_actuals',
		object: 'A_JournalEntryItemBasic',
		productDesc: 'Posted GL actuals with company code, cost center and account lineage',
		endpoint: 'https://sap-demo.example.invalid',
		client: '100',
		auth: 'Communication arrangement / OAuth 2.0',
		companyCodes: 'EX01, EX02, EX03',
		api: '/sap/opu/odata/sap/API_JOURNALENTRYITEMBASIC_SRV',
		secret: 'vault://demo/sap/oauth',
		data: [
			['2026-10-31', 'EX01', '400100', 'Sales revenue', '950000.00', 'USD'],
			['2026-10-31', 'EX01', '110100', 'Trade receivables', '-950000.00', 'USD'],
			['2026-10-31', 'EX02', '600100', 'Utilities expense', '-180000.00', 'USD'],
			['2026-10-31', 'EX02', '210100', 'Accrued expenses', '180000.00', 'USD'],
		],
		cols: [
			'Posting Date',
			'Company Code',
			'G/L Account',
			'Account Label',
			'P&L signed amount*',
			'Currency',
		],
		map: [
			['CompanyCode', 'legal_entity_id'],
			['GLAccount', 'account_id'],
			['PostingDate', 'fiscal_period'],
			['AmountInCompanyCodeCurrency', 'amount_source'],
			['DebitCreditCode', 'posting_sign'],
		],
		counts: {
			raw: 4,
			valid: 4,
			issues: 0,
		},
		checks: [
			'Document balances by journal',
			'Source row key uniqueness',
			'Company code mapping',
			'Currency and debit/credit sign',
			'Finance reconciliation to source totals',
		],
	},
	databricks: {
		id: 'databricks',
		title: 'Databricks SQL Warehouse',
		unit: 'kbbl/d',
		source: 'Example Databricks lakehouse',
		product: 'operations.refinery_daily',
		pipeline: 'databricks_refinery_to_operations',
		object: 'main.finance_demo.refinery_daily',
		productDesc: 'Validated daily refinery throughput and plan for diagnostics',
		endpoint: 'https://dbc-demo.example.invalid',
		warehouseId: 'demo-sql-warehouse-001',
		catalog: 'main',
		schema: 'finance_demo',
		auth: 'OAuth M2M service principal',
		secret: 'vault://demo/databricks/oauth',
		data: [
			['2026-10-28', 'EX-R01', '234.8', '245.0', '18.8', 'USD/bbl'],
			['2026-10-29', 'EX-R01', '235.7', '245.0', '18.5', 'USD/bbl'],
			['2026-10-30', 'EX-R01', '236.3', '245.0', '19.0', 'USD/bbl'],
			['2026-10-31', 'EX-R01', '235.4', '245.0', '18.7', 'USD/bbl'],
		],
		cols: [
			'Business Date',
			'Refinery',
			'Throughput kbbl/d',
			'Plan kbbl/d',
			'Crack spread',
			'Unit',
		],
		map: [
			['business_date', 'business_date'],
			['refinery_id', 'refinery_id'],
			['throughput_kbbl_d', 'actual_throughput'],
			['planned_kbbl_d', 'planned_throughput'],
			['crack_spread_usd_bbl', 'market_crack_spread'],
		],
		counts: {
			raw: 4,
			valid: 4,
			issues: 0,
		},
		checks: [
			'Unique refinery and business date',
			'Non-null throughput measurements',
			'Actual throughput within engineering range',
			'Plan version and time grain',
			'Data completeness and freshness',
		],
	},
};
