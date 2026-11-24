/** An organisation's public configuration (from GET /api/tenancy/me). */
export type Tenant = {
	tenant_id: string;
	display_name: string;
	app_name: string;
	catalog_database: string;
	dashboard_kind: 'ecl' | 'pack';
	/** the business-function modules this organisation uses, e.g. credit_risk, operations */
	modules?: string[];
	/** what kind of organisation it is (entity_type, sector, fiscal_year_start); dashboards adapt to it */
	profile?: Record<string, string | number>;
	/** the organisation's colours (Admin → Brand) */
	brand?: { palette?: string; name?: string; tokens?: Record<string, string> };
	persona_name: string;
	home_title: string;
	input_placeholder: string;
	short_label: string | null;
	data_banner: string | null;
	synthetic: boolean;
	reporting_currency: string;
	/** platform switches the browser needs; legacy_fpa_ui: the deprecated Budgeting & FP&A screens (off by default) */
	features?: { legacy_fpa_ui?: boolean };
	/** the contract parts each module's data binding provides, e.g. { budgeting_fpa: ['cockpit'] } */
	module_parts?: Record<string, string[]>;
};

/** Whether the organisation uses Budgeting & FP&A with its ledger part (general ledger, balance sheet): the planning
 *  engine, its workspaces and screens read that part; an organisation with only the FP&A cockpit's part has the
 *  module's cockpit dashboards, scenarios and forecasts (owner, 20 Nov 2026; auto_ontology/server/fpa/ledger.py). */
export function fpaLedgerOn(
	t: Pick<Tenant, 'modules' | 'module_parts'> | null | undefined,
): boolean {
	if (!t?.modules?.includes('budgeting_fpa')) return false;
	return (t.module_parts?.budgeting_fpa ?? ['ledger']).includes('ledger');
}

/** Whether the deprecated Budgeting & FP&A experience is shown for this organisation (server switch FF_LEGACY_FPA_UI). */
export function legacyFpaOn(
	t: Pick<Tenant, 'modules' | 'features' | 'module_parts'> | null | undefined,
): boolean {
	return fpaLedgerOn(t) && !!t?.features?.legacy_fpa_ui;
}
