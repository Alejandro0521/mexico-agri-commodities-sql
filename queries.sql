-- ============================================================================
-- AgroMetrics & Risk Engine MX — Institutional Quantitative SQL Query Suite
-- Author : Gabriel Alejandro Basilio Almaraz (GitHub: Alejandro0521 | edX: AlejandroBasi_1)
-- ============================================================================

PRAGMA foreign_keys = ON;

-- ============================================================================
-- Q1. EMPIRICAL MARKET RISK & HISTORICAL VaR (95% & 99%) ON 6-YEAR DAILY FUTURES
-- Computes annualized volatility and non-parametric Historical Value-at-Risk
-- across 1,500+ real trading days (2021–2026) per agricultural commodity.
-- ============================================================================
WITH "ranked_returns" AS (
    SELECT
        "commodity",
        "ticker",
        "daily_return_pct",
        "import_parity_mxn_ton",
        ROW_NUMBER() OVER (PARTITION BY "commodity" ORDER BY "daily_return_pct" ASC) AS "rn_asc",
        COUNT(*) OVER (PARTITION BY "commodity") AS "n_obs"
    FROM "v_futures_parity_benchmark"
    WHERE "daily_return_pct" IS NOT NULL
),
"moments" AS (
    SELECT
        "commodity",
        "ticker",
        COUNT(*) AS "trading_days",
        ROUND(AVG("import_parity_mxn_ton"), 2) AS "mean_parity_mxn_ton",
        ROUND(MIN("import_parity_mxn_ton"), 2) AS "min_parity_mxn_ton",
        ROUND(MAX("import_parity_mxn_ton"), 2) AS "max_parity_mxn_ton",
        -- Sample daily standard deviation * sqrt(252) = Annualized Volatility %
        ROUND(
            SQRT(AVG("daily_return_pct" * "daily_return_pct") - AVG("daily_return_pct") * AVG("daily_return_pct"))
            * SQRT(252.0),
            2
        ) AS "annualized_vol_pct"
    FROM "ranked_returns"
    GROUP BY "commodity", "ticker"
)
SELECT
    m."commodity",
    m."ticker",
    m."trading_days",
    m."mean_parity_mxn_ton",
    m."min_parity_mxn_ton",
    m."max_parity_mxn_ton",
    m."annualized_vol_pct",
    ROUND(MAX(CASE WHEN r."rn_asc" = CAST(r."n_obs" * 0.05 AS INTEGER) THEN r."daily_return_pct" END), 2) AS "hist_var_95_daily_pct",
    ROUND(MAX(CASE WHEN r."rn_asc" = CAST(r."n_obs" * 0.01 AS INTEGER) THEN r."daily_return_pct" END), 2) AS "hist_var_99_daily_pct"
FROM "moments" m
JOIN "ranked_returns" r ON m."commodity" = r."commodity"
GROUP BY m."commodity", m."ticker"
ORDER BY m."annualized_vol_pct" DESC;

-- ============================================================================
-- Q2. IMPORT PARITY ("PRECIO DE INDIFERENCIA") VS. MEXICAN REGIONAL FARM-GATE BASIS
-- Evaluates spatial market integration between international CME/ICE parity
-- (plus freight to DDR) and observed local Mexican farm-gate prices (MXN/ton).
-- ============================================================================
WITH "monthly_cbot_parity" AS (
    SELECT
        "commodity_id",
        substr("trade_date", 1, 7) AS "year_month",
        AVG("futures_usd_ton") AS "avg_futures_usd_ton",
        AVG("usd_mxn") AS "avg_usd_mxn"
    FROM "v_futures_parity_benchmark"
    GROUP BY "commodity_id", substr("trade_date", 1, 7)
)
SELECT
    c."name_es" AS "commodity",
    s."name" AS "state",
    ad."name" AS "district",
    COUNT(*) AS "months_sampled",
    ROUND(AVG((mcp."avg_futures_usd_ton" + ad."freight_usd_per_ton" + rpp."local_basis_usd_ton") * mcp."avg_usd_mxn"), 2) AS "theoretical_indifference_mxn_ton",
    ROUND(AVG(rpp."observed_farmgate_mxn_ton"), 2) AS "observed_farmgate_mxn_ton",
    ROUND(
        AVG(rpp."observed_farmgate_mxn_ton" - ((mcp."avg_futures_usd_ton" + ad."freight_usd_per_ton" + rpp."local_basis_usd_ton") * mcp."avg_usd_mxn")),
        2
    ) AS "spatial_arbitrage_spread_mxn"
FROM "regional_physical_prices" rpp
JOIN "monthly_cbot_parity" mcp
    ON rpp."commodity_id" = mcp."commodity_id"
   AND rpp."year_month" = mcp."year_month"
JOIN "commodities" c ON rpp."commodity_id" = c."id"
JOIN "agricultural_districts" ad ON rpp."district_id" = ad."id"
JOIN "states" s ON ad."state_id" = s."id"
GROUP BY c."name_es", s."name", ad."name"
ORDER BY c."name_es", ABS("spatial_arbitrage_spread_mxn") DESC
LIMIT 18;

-- ============================================================================
-- Q3. DERIVATIVES HEDGING EFFECTIVENESS: UNHEDGED VS. HEDGED FARM PROFITABILITY
-- Demonstrates downside protection of Put Options and Short Futures during
-- commodity price drawdowns across Mexican producing regions.
-- ============================================================================
SELECT
    "commodity",
    "water_regime",
    COUNT(*) AS "units",
    ROUND(AVG("hedge_coverage_pct"), 1) AS "avg_hedge_cov_pct",
    ROUND(AVG("unhedged_margin_ha_mxn"), 2) AS "avg_unhedged_margin_ha",
    ROUND(AVG("hedge_pnl_ha_mxn"), 2) AS "avg_hedge_payoff_ha",
    ROUND(AVG("hedged_margin_ha_mxn"), 2) AS "avg_hedged_margin_ha",
    SUM(CASE WHEN "unhedged_margin_ha_mxn" < 0 THEN 1 ELSE 0 END) AS "loss_units_unhedged",
    SUM(CASE WHEN "hedged_margin_ha_mxn" < 0 THEN 1 ELSE 0 END) AS "loss_units_hedged",
    ROUND(AVG("hedged_bc_ratio"), 2) AS "avg_hedged_bc_ratio"
FROM "v_unit_profitability_and_risk"
GROUP BY "commodity", "water_regime"
ORDER BY "commodity", "water_regime";

-- ============================================================================
-- Q4. NATURAL GAS & USD/MXN MACRO SHOCK STRESS TEST ON NITROGEN-INTENSIVE CROPS
-- Simulates a simultaneous +30% energy/fertilizer shock (Henry Hub -> Urea/DAP),
-- +12% USD/MXN depreciation on imported inputs, and -12% spot price shock.
-- ============================================================================
WITH "unit_shock_exposure" AS (
    SELECT
        l."unit_id",
        SUM(
            CASE
                WHEN ic."energy_linked" = 1 THEN (l."quantity_per_ha" * l."unit_cost_mxn") * 0.30
                ELSE (l."quantity_per_ha" * l."unit_cost_mxn") * (i."fx_pass_through" * 0.12)
            END
        ) AS "cost_shock_ha_mxn"
    FROM "unit_cost_ledgers" l
    JOIN "inputs" i ON l."input_id" = i."id"
    JOIN "input_categories" ic ON i."category_id" = ic."id"
    GROUP BY l."unit_id"
)
SELECT
    p."commodity",
    p."state",
    p."tech_tier",
    COUNT(*) AS "units",
    ROUND(AVG(p."unhedged_margin_ha_mxn"), 0) AS "base_unhedged_margin_ha",
    ROUND(AVG((p."spot_revenue_ha_mxn" * 0.88) - (p."total_cost_ha_mxn" + e."cost_shock_ha_mxn")), 0) AS "stressed_unhedged_margin_ha",
    ROUND(
        AVG(
            ((p."spot_revenue_ha_mxn" * 0.88) - (p."total_cost_ha_mxn" + e."cost_shock_ha_mxn"))
            + p."hedge_pnl_ha_mxn"
            + (CASE WHEN p."hedge_coverage_pct" > 0 THEN (p."spot_revenue_ha_mxn" * 0.12 * (p."hedge_coverage_pct" / 100.0)) ELSE 0 END)
        ),
        0
    ) AS "stressed_hedged_margin_ha"
FROM "v_unit_profitability_and_risk" p
JOIN "unit_shock_exposure" e ON p."unit_id" = e."unit_id"
GROUP BY p."commodity", p."state", p."tech_tier"
ORDER BY "stressed_unhedged_margin_ha" ASC
LIMIT 15;

-- ============================================================================
-- Q5. AUTOMATED SURVEILLANCE SUMMARY: TAIL VOLATILITY ALERTS CAPTURED BY TRIGGER
-- Summarizes all daily market shocks >= |4.5%| automatically logged during ingestion.
-- ============================================================================
SELECT
    c."name_es" AS "commodity",
    c."futures_ticker" AS "ticker",
    a."alert_severity",
    COUNT(*) AS "shock_days",
    ROUND(MIN(a."daily_return_pct"), 2) AS "worst_drop_pct",
    ROUND(MAX(a."daily_return_pct"), 2) AS "biggest_spike_pct"
FROM "audit_price_alerts" a
JOIN "commodities" c ON a."commodity_id" = c."id"
GROUP BY c."name_es", c."futures_ticker", a."alert_severity"
ORDER BY "shock_days" DESC;

-- ============================================================================
-- Q6. ENERGY-TO-AGRO CORRELATION PROXY: ANNUAL HENRY HUB NATGAS VS CORN & WHEAT
-- ============================================================================
SELECT
    substr("trade_date", 1, 4) AS "year",
    ROUND(AVG("usd_mxn"), 2) AS "avg_usd_mxn",
    ROUND(AVG("wti_usd_bbl"), 2) AS "avg_wti_bbl",
    ROUND(AVG("natgas_usd_mmbtu"), 2) AS "avg_natgas_mmbtu",
    ROUND(AVG(CASE WHEN "ticker" = 'ZC=F' THEN "import_parity_mxn_ton" END), 0) AS "corn_parity_mxn_ton",
    ROUND(AVG(CASE WHEN "ticker" = 'ZW=F' THEN "import_parity_mxn_ton" END), 0) AS "wheat_parity_mxn_ton",
    ROUND(AVG(CASE WHEN "ticker" = 'ZS=F' THEN "import_parity_mxn_ton" END), 0) AS "soy_parity_mxn_ton"
FROM "v_futures_parity_benchmark"
GROUP BY substr("trade_date", 1, 4)
ORDER BY "year";

-- ============================================================================
-- TRANSACTIONAL DML EXAMPLES (INSERT, UPDATE, DELETE)
-- ============================================================================

-- DML-1: Insert a new open-cycle benchmark plot in Texcoco / Valle de México (Maíz Blanco)
INSERT INTO "production_units" (
    "unit_code", "district_id", "commodity_id", "cycle_id",
    "tech_tier", "planted_area_ha", "harvested_area_ha",
    "realized_yield_ton_ha", "planting_date", "harvest_date"
)
VALUES (
    'DDR-TEX-MB-2026-DEMO',
    (SELECT "id" FROM "agricultural_districts" WHERE "ddr_code" = 'DDR-075-TEX'),
    (SELECT "id" FROM "commodities" WHERE "name_es" = 'Maíz Blanco'),
    (SELECT "id" FROM "production_cycles" WHERE "crop_year" = 2026 AND "season" = 'Primavera-Verano' AND "water_regime" = 'Temporal'),
    'Media',
    18.0,
    17.5,
    5.20,
    '2026-05-12',
    '2026-11-18'
);

-- DML-2: Attach a Put Option hedge covering 70% of expected harvest (63.7 MT <= 91.0 MT -> passes trigger!)
INSERT INTO "hedge_positions" (
    "unit_id", "instrument_type", "open_date", "settle_date",
    "hedged_tons", "strike_or_entry_mxn_ton", "settlement_mxn_ton", "premium_cost_mxn_ton"
)
VALUES (
    (SELECT "id" FROM "production_units" WHERE "unit_code" = 'DDR-TEX-MB-2026-DEMO'),
    'Put Option',
    '2026-05-20',
    '2026-11-20',
    63.7,
    5850.00,
    5210.00,
    215.00
);

-- DML-3: Update settlement price on the open hedge contract
UPDATE "hedge_positions"
SET "settlement_mxn_ton" = 5140.00
WHERE "unit_id" = (SELECT "id" FROM "production_units" WHERE "unit_code" = 'DDR-TEX-MB-2026-DEMO');

-- DML-4: Clean up demo production unit (ON DELETE CASCADE removes its hedge automatically)
DELETE FROM "production_units"
WHERE "unit_code" = 'DDR-TEX-MB-2026-DEMO';
