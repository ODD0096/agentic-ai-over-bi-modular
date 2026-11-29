-- FF-V-00: the warehouse tables the Budgeting & FP&A cockpit binding reads (modules/budgeting_fpa/data/bindings/
-- corvane_energy_group.yaml), structure only, from pg_dump -s of the fictional Corvane demo warehouse (regenerated
-- 22 Nov 2026 after main's binding added budget_code.budget_owner). No rows: the FF-V-00 seed loads the Halvard fixture.
CREATE SCHEMA IF NOT EXISTS capex;
CREATE SCHEMA IF NOT EXISTS erp_fin;
CREATE SCHEMA IF NOT EXISTS fpa_series;
CREATE SCHEMA IF NOT EXISTS fpa_store;
CREATE SCHEMA IF NOT EXISTS hr;
CREATE SCHEMA IF NOT EXISTS mkt;
CREATE SCHEMA IF NOT EXISTS ops;
CREATE SCHEMA IF NOT EXISTS peers;
CREATE SCHEMA IF NOT EXISTS predictive;
CREATE SCHEMA IF NOT EXISTS proc;

CREATE TABLE capex.afe (
    afe_id text NOT NULL,
    afe_name text,
    entity_id text,
    region_id text,
    project_phase text,
    approved_budget_usd_m bigint,
    physical_progress_pct bigint,
    planned_start date,
    planned_end date
);

CREATE TABLE capex.afe_cost_monthly (
    afe_id text NOT NULL,
    fiscal_period date NOT NULL,
    actual_usd_m numeric(18,4),
    actual_to_date_usd_m numeric(18,4),
    committed_usd_m numeric(18,3),
    planned_to_date_usd_m numeric(18,3)
);

CREATE TABLE capex.capex_monthly (
    entity_id text NOT NULL,
    fiscal_period date NOT NULL,
    budget_usd_m numeric(18,4),
    actual_usd_m numeric(18,4),
    latest_estimate_usd_m numeric(18,4)
);

CREATE TABLE capex.cost_move (
    release_order_no text,
    from_afe_id text,
    to_afe_id text,
    amount_usd_m numeric(18,3),
    match_basis text,
    match_confidence numeric(5,2),
    entity_id text,
    moved_on date
);

CREATE TABLE erp_fin.below_ebitda (
    entity_id text NOT NULL,
    fiscal_period date NOT NULL,
    pl_line text NOT NULL,
    amount_usd_m numeric(18,4)
);

CREATE TABLE erp_fin.budget_code (
    budget_code text NOT NULL,
    budget_code_name text,
    entity_id text,
    region_id text,
    spend_type text,
    fiscal_year bigint,
    approved_budget_usd_m bigint,
    budget_owner text
);

CREATE TABLE erp_fin.cost_centre (
    cost_centre_id text NOT NULL,
    cost_centre_name text,
    entity_id text,
    region_id text,
    budget_code text,
    asset_id text
);

CREATE TABLE erp_fin.gl_account (
    account_id text NOT NULL,
    account_name text,
    account_class text,
    pl_sign bigint,
    is_controllable boolean
);

CREATE TABLE erp_fin.gl_line (
    document_id text NOT NULL,
    posting_date date,
    fiscal_period date,
    account_id text,
    cost_centre_id text,
    amount_usd_m numeric(18,4),
    line_text text,
    pl_line text,
    pl_amount_usd_m numeric(18,4)
);

CREATE TABLE erp_fin.legal_entity (
    entity_id text NOT NULL,
    entity_name text,
    entity_short_name text,
    segment text
);

CREATE TABLE erp_fin.plan_line (
    version_id text NOT NULL,
    fiscal_period date NOT NULL,
    account_id text NOT NULL,
    cost_centre_id text NOT NULL,
    amount_usd_m numeric(18,4),
    version_type text,
    version_status text,
    pl_line text,
    pl_amount_usd_m numeric(18,4)
);

CREATE TABLE erp_fin.plan_version (
    version_id text NOT NULL,
    version_name text,
    version_type text,
    fiscal_year bigint,
    status text,
    status_date date
);

CREATE TABLE erp_fin.region (
    region_id text NOT NULL,
    region_name text
);

CREATE TABLE fpa_series.ebitda_dn_monthly (
    period_month date NOT NULL,
    ebitda_usd_m numeric(18,4)
);

CREATE TABLE fpa_series.ebitda_mc_monthly (
    period_month date NOT NULL,
    ebitda_usd_m numeric(18,4)
);

CREATE TABLE fpa_series.ebitda_up_monthly (
    period_month date NOT NULL,
    ebitda_usd_m numeric(18,4)
);

CREATE TABLE fpa_series.group_ebitda_monthly (
    period_month date NOT NULL,
    ebitda_usd_m numeric(18,4)
);

CREATE TABLE fpa_series.group_opex_monthly (
    period_month date NOT NULL,
    opex_usd_m numeric(18,4)
);

CREATE TABLE fpa_series.group_revenue_monthly (
    period_month date NOT NULL,
    revenue_usd_m numeric(18,4)
);

CREATE TABLE fpa_series.market_driver_monthly (
    period_month date NOT NULL,
    brent_usd_bbl numeric(18,4),
    crack_321_usd_bbl numeric(18,4),
    gas_price_usd_mmbtu numeric(18,4),
    cost_inflation_index numeric(18,4),
    rig_services_index numeric(18,4),
    steel_index numeric(18,4)
);

CREATE TABLE fpa_series.midstream_throughput_monthly (
    period_month date NOT NULL,
    throughput_mmscf_d numeric(18,4)
);

CREATE TABLE fpa_series.operating_cash_flow_monthly (
    period_month date NOT NULL,
    ocf_usd_m numeric(18,4)
);

CREATE TABLE fpa_series.refinery_throughput_monthly (
    period_month date NOT NULL,
    throughput_kbbl_d numeric(18,4)
);

CREATE TABLE fpa_series.upstream_production_monthly (
    period_month date NOT NULL,
    production_kboe_d numeric(18,4)
);

CREATE TABLE fpa_series.usd_eur_monthly (
    period_month date NOT NULL,
    usd_eur numeric(18,4)
);

CREATE TABLE fpa_store.budget_change_request (
    request_id text NOT NULL,
    request_type text,
    entity_id text,
    amount_usd_m numeric(18,3),
    from_line text,
    to_line text,
    approval_route text,
    request_status text,
    submitted_on date
);

CREATE TABLE fpa_store.contingency_pool (
    entity_id text NOT NULL,
    approved_usd_m numeric(18,3),
    used_usd_m numeric(18,3),
    pending_usd_m numeric(18,3),
    minimum_reserve_usd_m numeric(18,3)
);

CREATE TABLE fpa_store.data_load (
    load_id text NOT NULL,
    source_system text,
    started_at timestamp with time zone,
    load_status text,
    records_loaded bigint,
    error_message text
);

CREATE TABLE fpa_store.doa_rule (
    rule_id text NOT NULL,
    change_type text,
    band text,
    min_usd_m numeric(10,1),
    max_usd_m numeric(10,1),
    approver_role text
);

CREATE TABLE fpa_store.flagged_posting (
    flag_id text NOT NULL,
    entity_id text,
    flag_description text,
    amount_usd_m numeric(18,3),
    risk_score numeric(4,2),
    suggested_action text,
    flag_status text,
    resolution text,
    resolved_by text,
    resolution_reason text,
    resolved_on date
);

CREATE TABLE fpa_store.forecast_driver (
    prediction text NOT NULL,
    driver_label text NOT NULL,
    driver_table text,
    date_column text,
    value_column text,
    aggregation text
);

CREATE TABLE fpa_store.forecast_series (
    prediction text NOT NULL,
    entity_id text,
    measure text,
    series_table text,
    value_column text,
    unit text,
    date_column text
);

CREATE TABLE fpa_store.mapping_rule (
    rule_id text NOT NULL,
    source_system text,
    rule_name text,
    mapped_records bigint,
    unmapped_records bigint,
    rule_status text
);

CREATE TABLE fpa_store.process_task (
    project_id text NOT NULL,
    workflow_id text,
    project_name text,
    step_id text NOT NULL,
    owner_role text,
    task_status text,
    started_on date,
    completed_on date,
    due_on date,
    blocker text
);

CREATE TABLE fpa_store.scenario_preset (
    preset_id text NOT NULL,
    driver_label text NOT NULL,
    preset_name text NOT NULL,
    description text,
    change_pct numeric(8,2) NOT NULL,
    sort_order integer NOT NULL,
    owner_name text
);

CREATE TABLE fpa_store.variance_commentary (
    variance_no bigint NOT NULL,
    entity_id text,
    variance_line text,
    pl_line text,
    amount_usd_m numeric(18,3),
    risk_score numeric(4,2),
    owner_name text,
    commentary_status text,
    commentary_text text,
    fiscal_period date
);

CREATE TABLE hr.headcount_monthly (
    cost_centre_id text NOT NULL,
    headcount_month date NOT NULL,
    fte numeric(10,3),
    payroll_usd_m numeric(18,4)
);

CREATE TABLE mkt.cost_index_monthly (
    index_month date NOT NULL,
    cost_inflation_index numeric(10,3),
    plan_cost_inflation_index numeric(10,3),
    rig_services_index numeric(10,3),
    steel_index numeric(10,3)
);

CREATE TABLE mkt.fx_rate_monthly (
    rate_month date NOT NULL,
    currency_pair text NOT NULL,
    budget_rate numeric(10,4),
    actual_average_rate numeric(10,4)
);

CREATE TABLE mkt.market_price_monthly (
    price_month date NOT NULL,
    brent_usd_bbl numeric(10,3),
    price_deck_brent_usd_bbl numeric(10,3),
    crack_321_usd_bbl numeric(10,3),
    plan_crack_321_usd_bbl numeric(10,3),
    gas_price_usd_mmbtu numeric(10,3),
    plan_gas_price_usd_mmbtu numeric(10,3)
);

CREATE TABLE ops.asset (
    asset_id text NOT NULL,
    asset_name text,
    entity_id text,
    region_id text,
    volume_unit text,
    asset_type text
);

CREATE TABLE ops.operating_event (
    event_id text NOT NULL,
    asset_id text,
    started_at timestamp without time zone,
    ended_at timestamp without time zone,
    event_description text,
    lost_volume numeric(18,3),
    event_tone text
);

CREATE TABLE ops.production_monthly (
    asset_id text NOT NULL,
    fiscal_period date NOT NULL,
    plan_volume numeric(18,3),
    actual_volume numeric(18,3)
);

CREATE TABLE peers.industry_benchmark (
    fiscal_quarter text NOT NULL,
    metric text NOT NULL,
    unit text,
    p10 numeric,
    p25 numeric,
    median numeric,
    p75 numeric,
    p90 numeric,
    document_id text,
    page text,
    line_text text
);

CREATE TABLE peers.peer_company (
    company_id text NOT NULL,
    company_name text,
    profile text,
    document_prefix text
);

CREATE TABLE peers.peer_statement_line (
    company_id text NOT NULL,
    fiscal_quarter text NOT NULL,
    statement text NOT NULL,
    line text NOT NULL,
    amount_usd_m numeric(18,1),
    document_id text,
    page text,
    line_text text
);

CREATE TABLE predictive.approved_forecast (
    forecast_run_id bigint NOT NULL,
    prediction text,
    model_version text,
    model_name text,
    prediction_as_of date,
    target_date date NOT NULL,
    scenario text,
    predicted_value double precision,
    lower_80 double precision,
    upper_80 double precision,
    lower_95 double precision,
    upper_95 double precision,
    unit text,
    authorized_by text,
    published_at timestamp with time zone
);

CREATE TABLE predictive.backtest_origin (
    prediction text NOT NULL,
    engine text NOT NULL,
    promoted boolean NOT NULL,
    origin_month date NOT NULL,
    wape_pct double precision
);

CREATE TABLE predictive.driver_sensitivity (
    prediction text NOT NULL,
    driver_label text NOT NULL,
    unit text,
    sd double precision,
    latest double precision,
    effect_plus_1sd double precision,
    effect_minus_1sd double precision
);

CREATE TABLE predictive.model_candidate (
    prediction text NOT NULL,
    engine text NOT NULL,
    model_version text NOT NULL,
    promoted boolean NOT NULL,
    accuracy_pct double precision,
    rmse_pct double precision,
    wape_pct double precision,
    n_origins integer,
    run_at timestamp with time zone NOT NULL
);

CREATE TABLE predictive.price_case (
    case_label text NOT NULL,
    brent_usd_bbl double precision,
    ebitda_fy_usd_m double precision,
    vs_base_usd_m double precision
);

CREATE TABLE proc.commitment_document (
    document_no text NOT NULL,
    document_prefix text,
    document_type text,
    budget_code text,
    vendor_id text,
    document_date date,
    document_value_usd_m numeric(18,3),
    open_value_usd_m numeric(18,3),
    document_status text,
    is_duplicate boolean
);

CREATE TABLE proc.vendor (
    vendor_id text NOT NULL,
    vendor_name text,
    region_id text
);

ALTER TABLE ONLY capex.afe_cost_monthly
    ADD CONSTRAINT afe_cost_monthly_pkey PRIMARY KEY (afe_id, fiscal_period);

ALTER TABLE ONLY capex.afe
    ADD CONSTRAINT afe_pkey PRIMARY KEY (afe_id);

ALTER TABLE ONLY capex.capex_monthly
    ADD CONSTRAINT capex_monthly_pkey PRIMARY KEY (entity_id, fiscal_period);

ALTER TABLE ONLY erp_fin.below_ebitda
    ADD CONSTRAINT below_ebitda_pkey PRIMARY KEY (entity_id, fiscal_period, pl_line);

ALTER TABLE ONLY erp_fin.budget_code
    ADD CONSTRAINT budget_code_pkey PRIMARY KEY (budget_code);

ALTER TABLE ONLY erp_fin.cost_centre
    ADD CONSTRAINT cost_centre_pkey PRIMARY KEY (cost_centre_id);

ALTER TABLE ONLY erp_fin.gl_account
    ADD CONSTRAINT gl_account_pkey PRIMARY KEY (account_id);

ALTER TABLE ONLY erp_fin.gl_line
    ADD CONSTRAINT gl_line_pkey PRIMARY KEY (document_id);

ALTER TABLE ONLY erp_fin.legal_entity
    ADD CONSTRAINT legal_entity_pkey PRIMARY KEY (entity_id);

ALTER TABLE ONLY erp_fin.plan_line
    ADD CONSTRAINT plan_line_pkey PRIMARY KEY (version_id, fiscal_period, account_id, cost_centre_id);

ALTER TABLE ONLY erp_fin.plan_version
    ADD CONSTRAINT plan_version_pkey PRIMARY KEY (version_id);

ALTER TABLE ONLY erp_fin.region
    ADD CONSTRAINT region_pkey PRIMARY KEY (region_id);

ALTER TABLE ONLY fpa_series.ebitda_dn_monthly
    ADD CONSTRAINT ebitda_dn_monthly_pkey PRIMARY KEY (period_month);

ALTER TABLE ONLY fpa_series.ebitda_mc_monthly
    ADD CONSTRAINT ebitda_mc_monthly_pkey PRIMARY KEY (period_month);

ALTER TABLE ONLY fpa_series.ebitda_up_monthly
    ADD CONSTRAINT ebitda_up_monthly_pkey PRIMARY KEY (period_month);

ALTER TABLE ONLY fpa_series.group_ebitda_monthly
    ADD CONSTRAINT group_ebitda_monthly_pkey PRIMARY KEY (period_month);

ALTER TABLE ONLY fpa_series.group_opex_monthly
    ADD CONSTRAINT group_opex_monthly_pkey PRIMARY KEY (period_month);

ALTER TABLE ONLY fpa_series.group_revenue_monthly
    ADD CONSTRAINT group_revenue_monthly_pkey PRIMARY KEY (period_month);

ALTER TABLE ONLY fpa_series.market_driver_monthly
    ADD CONSTRAINT market_driver_monthly_pkey PRIMARY KEY (period_month);

ALTER TABLE ONLY fpa_series.midstream_throughput_monthly
    ADD CONSTRAINT midstream_throughput_monthly_pkey PRIMARY KEY (period_month);

ALTER TABLE ONLY fpa_series.operating_cash_flow_monthly
    ADD CONSTRAINT operating_cash_flow_monthly_pkey PRIMARY KEY (period_month);

ALTER TABLE ONLY fpa_series.refinery_throughput_monthly
    ADD CONSTRAINT refinery_throughput_monthly_pkey PRIMARY KEY (period_month);

ALTER TABLE ONLY fpa_series.upstream_production_monthly
    ADD CONSTRAINT upstream_production_monthly_pkey PRIMARY KEY (period_month);

ALTER TABLE ONLY fpa_series.usd_eur_monthly
    ADD CONSTRAINT usd_eur_monthly_pkey PRIMARY KEY (period_month);

ALTER TABLE ONLY fpa_store.budget_change_request
    ADD CONSTRAINT budget_change_request_pkey PRIMARY KEY (request_id);

ALTER TABLE ONLY fpa_store.contingency_pool
    ADD CONSTRAINT contingency_pool_pkey PRIMARY KEY (entity_id);

ALTER TABLE ONLY fpa_store.data_load
    ADD CONSTRAINT data_load_pkey PRIMARY KEY (load_id);

ALTER TABLE ONLY fpa_store.doa_rule
    ADD CONSTRAINT doa_rule_pkey PRIMARY KEY (rule_id);

ALTER TABLE ONLY fpa_store.flagged_posting
    ADD CONSTRAINT flagged_posting_pkey PRIMARY KEY (flag_id);

ALTER TABLE ONLY fpa_store.forecast_driver
    ADD CONSTRAINT forecast_driver_pkey PRIMARY KEY (prediction, driver_label);

ALTER TABLE ONLY fpa_store.forecast_series
    ADD CONSTRAINT forecast_series_pkey PRIMARY KEY (prediction);

ALTER TABLE ONLY fpa_store.mapping_rule
    ADD CONSTRAINT mapping_rule_pkey PRIMARY KEY (rule_id);

ALTER TABLE ONLY fpa_store.process_task
    ADD CONSTRAINT process_task_pkey PRIMARY KEY (project_id, step_id);

ALTER TABLE ONLY fpa_store.scenario_preset
    ADD CONSTRAINT scenario_preset_pkey PRIMARY KEY (preset_id, driver_label);

ALTER TABLE ONLY fpa_store.variance_commentary
    ADD CONSTRAINT variance_commentary_pkey PRIMARY KEY (variance_no);

ALTER TABLE ONLY hr.headcount_monthly
    ADD CONSTRAINT headcount_monthly_pkey PRIMARY KEY (cost_centre_id, headcount_month);

ALTER TABLE ONLY mkt.cost_index_monthly
    ADD CONSTRAINT cost_index_monthly_pkey PRIMARY KEY (index_month);

ALTER TABLE ONLY mkt.fx_rate_monthly
    ADD CONSTRAINT fx_rate_monthly_pkey PRIMARY KEY (rate_month, currency_pair);

ALTER TABLE ONLY mkt.market_price_monthly
    ADD CONSTRAINT market_price_monthly_pkey PRIMARY KEY (price_month);

ALTER TABLE ONLY ops.asset
    ADD CONSTRAINT asset_pkey PRIMARY KEY (asset_id);

ALTER TABLE ONLY ops.operating_event
    ADD CONSTRAINT operating_event_pkey PRIMARY KEY (event_id);

ALTER TABLE ONLY ops.production_monthly
    ADD CONSTRAINT production_monthly_pkey PRIMARY KEY (asset_id, fiscal_period);

ALTER TABLE ONLY peers.industry_benchmark
    ADD CONSTRAINT industry_benchmark_pkey PRIMARY KEY (fiscal_quarter, metric);

ALTER TABLE ONLY peers.peer_company
    ADD CONSTRAINT peer_company_pkey PRIMARY KEY (company_id);

ALTER TABLE ONLY peers.peer_statement_line
    ADD CONSTRAINT peer_statement_line_pkey PRIMARY KEY (company_id, fiscal_quarter, statement, line);

ALTER TABLE ONLY predictive.approved_forecast
    ADD CONSTRAINT approved_forecast_pkey PRIMARY KEY (forecast_run_id, target_date);

ALTER TABLE ONLY predictive.backtest_origin
    ADD CONSTRAINT backtest_origin_pkey PRIMARY KEY (prediction, engine, origin_month);

ALTER TABLE ONLY predictive.driver_sensitivity
    ADD CONSTRAINT driver_sensitivity_pkey PRIMARY KEY (prediction, driver_label);

ALTER TABLE ONLY predictive.model_candidate
    ADD CONSTRAINT model_candidate_pkey PRIMARY KEY (prediction, engine, run_at);

ALTER TABLE ONLY predictive.price_case
    ADD CONSTRAINT price_case_pkey PRIMARY KEY (case_label);

ALTER TABLE ONLY proc.commitment_document
    ADD CONSTRAINT commitment_document_pkey PRIMARY KEY (document_no);

ALTER TABLE ONLY proc.vendor
    ADD CONSTRAINT vendor_pkey PRIMARY KEY (vendor_id);

ALTER TABLE ONLY capex.afe
    ADD CONSTRAINT afe_afe_id_fkey FOREIGN KEY (afe_id) REFERENCES erp_fin.budget_code(budget_code);

ALTER TABLE ONLY capex.afe_cost_monthly
    ADD CONSTRAINT afe_cost_monthly_afe_id_fkey FOREIGN KEY (afe_id) REFERENCES capex.afe(afe_id);

ALTER TABLE ONLY capex.afe
    ADD CONSTRAINT afe_entity_id_fkey FOREIGN KEY (entity_id) REFERENCES erp_fin.legal_entity(entity_id);

ALTER TABLE ONLY capex.afe
    ADD CONSTRAINT afe_region_id_fkey FOREIGN KEY (region_id) REFERENCES erp_fin.region(region_id);

ALTER TABLE ONLY capex.capex_monthly
    ADD CONSTRAINT capex_monthly_entity_id_fkey FOREIGN KEY (entity_id) REFERENCES erp_fin.legal_entity(entity_id);

ALTER TABLE ONLY capex.cost_move
    ADD CONSTRAINT cost_move_entity_id_fkey FOREIGN KEY (entity_id) REFERENCES erp_fin.legal_entity(entity_id);

ALTER TABLE ONLY capex.cost_move
    ADD CONSTRAINT cost_move_from_afe_id_fkey FOREIGN KEY (from_afe_id) REFERENCES capex.afe(afe_id);

ALTER TABLE ONLY capex.cost_move
    ADD CONSTRAINT cost_move_to_afe_id_fkey FOREIGN KEY (to_afe_id) REFERENCES capex.afe(afe_id);

ALTER TABLE ONLY erp_fin.below_ebitda
    ADD CONSTRAINT below_ebitda_entity_id_fkey FOREIGN KEY (entity_id) REFERENCES erp_fin.legal_entity(entity_id);

ALTER TABLE ONLY erp_fin.budget_code
    ADD CONSTRAINT budget_code_entity_id_fkey FOREIGN KEY (entity_id) REFERENCES erp_fin.legal_entity(entity_id);

ALTER TABLE ONLY erp_fin.budget_code
    ADD CONSTRAINT budget_code_region_id_fkey FOREIGN KEY (region_id) REFERENCES erp_fin.region(region_id);

ALTER TABLE ONLY erp_fin.cost_centre
    ADD CONSTRAINT cost_centre_asset_id_fkey FOREIGN KEY (asset_id) REFERENCES ops.asset(asset_id);

ALTER TABLE ONLY erp_fin.cost_centre
    ADD CONSTRAINT cost_centre_budget_code_fkey FOREIGN KEY (budget_code) REFERENCES erp_fin.budget_code(budget_code);

ALTER TABLE ONLY erp_fin.cost_centre
    ADD CONSTRAINT cost_centre_entity_id_fkey FOREIGN KEY (entity_id) REFERENCES erp_fin.legal_entity(entity_id);

ALTER TABLE ONLY erp_fin.cost_centre
    ADD CONSTRAINT cost_centre_region_id_fkey FOREIGN KEY (region_id) REFERENCES erp_fin.region(region_id);

ALTER TABLE ONLY erp_fin.gl_line
    ADD CONSTRAINT gl_line_account_id_fkey FOREIGN KEY (account_id) REFERENCES erp_fin.gl_account(account_id);

ALTER TABLE ONLY erp_fin.gl_line
    ADD CONSTRAINT gl_line_cost_centre_id_fkey FOREIGN KEY (cost_centre_id) REFERENCES erp_fin.cost_centre(cost_centre_id);

ALTER TABLE ONLY erp_fin.plan_line
    ADD CONSTRAINT plan_line_account_id_fkey FOREIGN KEY (account_id) REFERENCES erp_fin.gl_account(account_id);

ALTER TABLE ONLY erp_fin.plan_line
    ADD CONSTRAINT plan_line_cost_centre_id_fkey FOREIGN KEY (cost_centre_id) REFERENCES erp_fin.cost_centre(cost_centre_id);

ALTER TABLE ONLY erp_fin.plan_line
    ADD CONSTRAINT plan_line_version_id_fkey FOREIGN KEY (version_id) REFERENCES erp_fin.plan_version(version_id);

ALTER TABLE ONLY fpa_store.budget_change_request
    ADD CONSTRAINT budget_change_request_entity_id_fkey FOREIGN KEY (entity_id) REFERENCES erp_fin.legal_entity(entity_id);

ALTER TABLE ONLY fpa_store.contingency_pool
    ADD CONSTRAINT contingency_pool_entity_id_fkey FOREIGN KEY (entity_id) REFERENCES erp_fin.legal_entity(entity_id);

ALTER TABLE ONLY fpa_store.flagged_posting
    ADD CONSTRAINT flagged_posting_entity_id_fkey FOREIGN KEY (entity_id) REFERENCES erp_fin.legal_entity(entity_id);

ALTER TABLE ONLY fpa_store.forecast_driver
    ADD CONSTRAINT forecast_driver_prediction_fkey FOREIGN KEY (prediction) REFERENCES fpa_store.forecast_series(prediction);

ALTER TABLE ONLY fpa_store.forecast_series
    ADD CONSTRAINT forecast_series_entity_id_fkey FOREIGN KEY (entity_id) REFERENCES erp_fin.legal_entity(entity_id);

ALTER TABLE ONLY fpa_store.variance_commentary
    ADD CONSTRAINT variance_commentary_entity_id_fkey FOREIGN KEY (entity_id) REFERENCES erp_fin.legal_entity(entity_id);

ALTER TABLE ONLY hr.headcount_monthly
    ADD CONSTRAINT headcount_monthly_cost_centre_id_fkey FOREIGN KEY (cost_centre_id) REFERENCES erp_fin.cost_centre(cost_centre_id);

ALTER TABLE ONLY ops.asset
    ADD CONSTRAINT asset_entity_id_fkey FOREIGN KEY (entity_id) REFERENCES erp_fin.legal_entity(entity_id);

ALTER TABLE ONLY ops.asset
    ADD CONSTRAINT asset_region_id_fkey FOREIGN KEY (region_id) REFERENCES erp_fin.region(region_id);

ALTER TABLE ONLY ops.operating_event
    ADD CONSTRAINT operating_event_asset_id_fkey FOREIGN KEY (asset_id) REFERENCES ops.asset(asset_id);

ALTER TABLE ONLY ops.production_monthly
    ADD CONSTRAINT production_monthly_asset_id_fkey FOREIGN KEY (asset_id) REFERENCES ops.asset(asset_id);

ALTER TABLE ONLY peers.peer_statement_line
    ADD CONSTRAINT peer_statement_line_company_id_fkey FOREIGN KEY (company_id) REFERENCES peers.peer_company(company_id);

ALTER TABLE ONLY predictive.approved_forecast
    ADD CONSTRAINT approved_forecast_prediction_fkey FOREIGN KEY (prediction) REFERENCES fpa_store.forecast_series(prediction);

ALTER TABLE ONLY proc.commitment_document
    ADD CONSTRAINT commitment_document_budget_code_fkey FOREIGN KEY (budget_code) REFERENCES erp_fin.budget_code(budget_code);

ALTER TABLE ONLY proc.commitment_document
    ADD CONSTRAINT commitment_document_vendor_id_fkey FOREIGN KEY (vendor_id) REFERENCES proc.vendor(vendor_id);

ALTER TABLE ONLY proc.vendor
    ADD CONSTRAINT vendor_region_id_fkey FOREIGN KEY (region_id) REFERENCES erp_fin.region(region_id);


-- the FP&A contract's ledger part (FF-FF-11: Corvane's binding reads it; gen_corvane_ledger.py fills it), empty here
CREATE SCHEMA IF NOT EXISTS ledger;
CREATE TABLE ledger.company (company_id text, company_name text, reporting_currency text, amount_scale text, fiscal_year_start_month int, sector text, entity_type text);
CREATE TABLE ledger.legal_entity (entity_id text, entity_code text, entity_name text, functional_currency text, parent_entity_id text, segment text);
CREATE TABLE ledger.business_unit (bu_id text, entity_id text, bu_code text, bu_name text, owner_email text);
CREATE TABLE ledger.cost_center (cost_center_id text, bu_id text, cc_code text, cc_name text);
CREATE TABLE ledger.gl_account (account_id text, account_code text, account_name text, statement text, line text, normal_sign text);
CREATE TABLE ledger.fiscal_period (period text, period_start date, period_end date, fiscal_year int, status text, closed_at timestamptz);
CREATE TABLE ledger.pl_actual (period text, entity_id text, bu_id text, cost_center_id text, account_id text, line text, amount numeric(18,2), source_system text, source_record_id text, period_start date, currency text);
CREATE TABLE ledger.bs_balance (period text, entity_id text, account_id text, line text, balance numeric(18,2), source_system text, source_record_id text, period_start date, currency text);
CREATE TABLE ledger.headcount_monthly (period text, entity_id text, bu_id text, department text, opening_fte numeric, hires numeric, exits numeric, transfers_in numeric, transfers_out numeric, closing_fte numeric, payroll_cost numeric(18,2), benefits_cost numeric(18,2), bonus_accrual numeric(18,2), bonus_paid numeric(18,2), period_start date);
CREATE TABLE ledger.debt_facility (facility_id text, entity_id text, facility_kind text, limit_amount numeric(18,2), drawn_amount numeric(18,2), rate_pct numeric, maturity_date date, monthly_repayment numeric(18,2));
CREATE TABLE ledger.fx_rate (rate_date date, from_currency text, to_currency text, rate numeric, source text);
CREATE TABLE ledger.driver_actual (period text, entity_id text, driver_code text, value numeric, unit text, source_system text);
CREATE TABLE ledger.pr_line (pr_id text, pr_line_no int, entity_id text, cost_center_id text, budget_code text, amount numeric(18,2), status text, created_on date, requester_email text);
CREATE TABLE ledger.po_line (po_id text, po_line_no int, pr_id text, pr_line_no int, supplier_name text, budget_code text, amount numeric(18,2), status text, created_on date);
CREATE TABLE ledger.goods_receipt (gr_id text, po_id text, po_line_no int, amount numeric(18,2), received_on date, reversal_of_gr_id text);
CREATE TABLE ledger.ap_invoice (invoice_id text, po_id text, po_line_no int, amount numeric(18,2), invoice_date date, gl_journal_id text, status text);
CREATE TABLE ledger.position (position_id text, entity_id text, bu_id text, department text, job_title text, grade text, fte numeric, status text, annual_cost numeric(18,2), start_date date);
CREATE TABLE ledger.external_series (series_id text, series_name text, unit text, period text, value numeric, published_on date, source text);
