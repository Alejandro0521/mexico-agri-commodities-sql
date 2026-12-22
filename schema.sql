-- ============================================================================
-- AgroMetrics & Risk Engine MX (v2.0 — Harvard CS50 SQL Final Project)
-- Institutional Relational Database for Mexican Agricultural Economics,
-- Import Parity Pricing ("Precio de Indiferencia"), Unit Cost Accounting,
-- and Commodity Derivatives Hedging (2021–2026 Empirical Market Series).
--
-- Author : Gabriel Alejandro Basilio Almaraz
-- GitHub : Alejandro0521 | edX : AlejandroBasi_1
-- Engine : SQLite 3 (Strict 3NF / BCNF, Foreign Keys, Triggers, Window Views)
-- ============================================================================

PRAGMA foreign_keys = ON;

-- ============================================================================
-- 1. GEOGRAPHIC & INSTITUTIONAL HIERARCHY (3NF / BCNF)
-- ============================================================================

-- Mexican agricultural producing states
CREATE TABLE "states" (
    "id" INTEGER,
    "iso_code" TEXT NOT NULL UNIQUE CHECK (length("iso_code") BETWEEN 2 AND 6),
    "name" TEXT NOT NULL UNIQUE,
    "macro_region" TEXT NOT NULL CHECK (
        "macro_region" IN ('Noroeste', 'Norte', 'Occidente', 'Bajío', 'Centro', 'Sur-Sureste')
    ),
    PRIMARY KEY ("id")
);

-- Distritos de Desarrollo Rural (DDR - SADER/SIAP regional agricultural hubs)
CREATE TABLE "agricultural_districts" (
    "id" INTEGER,
    "ddr_code" TEXT NOT NULL UNIQUE,
    "name" TEXT NOT NULL,
    "state_id" INTEGER NOT NULL,
    "altitude_masl" INTEGER NOT NULL CHECK ("altitude_masl" >= 0),
    "nearest_port_or_border" TEXT NOT NULL,
    "freight_usd_per_ton" NUMERIC NOT NULL CHECK ("freight_usd_per_ton" >= 0),
    PRIMARY KEY ("id"),
    UNIQUE ("state_id", "name"),
    FOREIGN KEY ("state_id") REFERENCES "states"("id") ON DELETE RESTRICT
);

-- ============================================================================
-- 2. COMMODITIES, INTERNATIONAL FUTURES & MACRO-ENERGY BENCHMARKS
-- ============================================================================

-- Agricultural commodities linked to international futures contracts (CME/CBOT & ICE)
-- quote_to_usd_ton_factor converts raw exchange quote directly into USD per Metric Ton (MT):
--   * Corn (ZC=F quoted in US cents/bushel): (1 / 100 USD/c) * 39.36825 bu/MT = 0.3936825
--   * Wheat & Soybeans (ZW=F, ZS=F in US cents/bushel, 60 lb/bu): 0.01 * 36.7437 = 0.367437
--   * Coffee, Live Cattle, Sugar (KC=F, LE=F, SB=F in US cents/lb): 0.01 * 2204.6226 = 22.046226
CREATE TABLE "commodities" (
    "id" INTEGER,
    "name_es" TEXT NOT NULL UNIQUE,
    "name_en" TEXT NOT NULL UNIQUE,
    "category" TEXT NOT NULL CHECK (
        "category" IN ('Granos', 'Oleaginosas', 'Agroindustriales', 'Pecuarios', 'Frutales')
    ),
    "futures_ticker" TEXT UNIQUE, -- NULL allowed for non-exchange perennials (e.g., Avocado)
    "exchange" TEXT CHECK ("exchange" IN ('CBOT/CME', 'ICE', 'CME', 'SNIIM-Spot')),
    "quote_unit" TEXT NOT NULL,
    "quote_to_usd_ton_factor" NUMERIC NOT NULL CHECK ("quote_to_usd_ton_factor" > 0),
    "typical_basis_usd_ton" NUMERIC NOT NULL DEFAULT 0, -- Mexican physical basis over futures
    PRIMARY KEY ("id")
);

-- Daily macro & energy benchmarks (2021–2026 empirical market observations):
--   * usd_mxn       : Spot exchange rate (Yahoo Finance MXN=X)
--   * wti_usd_bbl   : WTI Crude Oil (CL=F) -> drives agricultural diesel & freight
--   * natgas_mmbtu  : Henry Hub Natural Gas (NG=F) -> primary feedstock for Ammonia/Urea
CREATE TABLE "macro_daily" (
    "trade_date" TEXT, -- ISO-8601 YYYY-MM-DD
    "usd_mxn" NUMERIC NOT NULL CHECK ("usd_mxn" > 0),
    "wti_usd_bbl" NUMERIC CHECK ("wti_usd_bbl" > 0),
    "natgas_usd_mmbtu" NUMERIC CHECK ("natgas_usd_mmbtu" > 0),
    PRIMARY KEY ("trade_date")
);

-- Empirical daily OHLCV futures series (2021–2026, ~9,000 real trading records)
CREATE TABLE "futures_daily" (
    "id" INTEGER,
    "commodity_id" INTEGER NOT NULL,
    "trade_date" TEXT NOT NULL,
    "open_quote" NUMERIC NOT NULL CHECK ("open_quote" > 0),
    "high_quote" NUMERIC NOT NULL CHECK ("high_quote" > 0),
    "low_quote" NUMERIC NOT NULL CHECK ("low_quote" > 0),
    "close_quote" NUMERIC NOT NULL CHECK ("close_quote" > 0),
    "volume" INTEGER NOT NULL DEFAULT 0 CHECK ("volume" >= 0),
    PRIMARY KEY ("id"),
    UNIQUE ("commodity_id", "trade_date"),
    CHECK ("high_quote" >= "low_quote"),
    FOREIGN KEY ("commodity_id") REFERENCES "commodities"("id") ON DELETE RESTRICT,
    FOREIGN KEY ("trade_date") REFERENCES "macro_daily"("trade_date") ON DELETE RESTRICT
);

-- Regional monthly physical basis & observed local farm-gate prices in Mexico (SNIIM/SIAP style)
CREATE TABLE "regional_physical_prices" (
    "id" INTEGER,
    "commodity_id" INTEGER NOT NULL,
    "district_id" INTEGER NOT NULL,
    "year_month" TEXT NOT NULL CHECK (length("year_month") = 7), -- YYYY-MM
    "local_basis_usd_ton" NUMERIC NOT NULL,
    "observed_farmgate_mxn_ton" NUMERIC NOT NULL CHECK ("observed_farmgate_mxn_ton" > 0),
    PRIMARY KEY ("id"),
    UNIQUE ("commodity_id", "district_id", "year_month"),
    FOREIGN KEY ("commodity_id") REFERENCES "commodities"("id") ON DELETE RESTRICT,
    FOREIGN KEY ("district_id") REFERENCES "agricultural_districts"("id") ON DELETE RESTRICT
);

-- ============================================================================
-- 3. AGRONOMIC CYCLES, PRODUCTION UNITS & COST ACCOUNTING LEDGERS
-- ============================================================================

-- Standardized cost taxonomy (FIRA / Agro-corporate accounting)
CREATE TABLE "input_categories" (
    "id" INTEGER,
    "name" TEXT NOT NULL UNIQUE,
    "cost_nature" TEXT NOT NULL CHECK ("cost_nature" IN ('Variable', 'Fijo')),
    "energy_linked" INTEGER NOT NULL DEFAULT 0 CHECK ("energy_linked" IN (0, 1)),
    PRIMARY KEY ("id")
);

-- Specific technical inputs with energy/FX pass-through sensitivity
CREATE TABLE "inputs" (
    "id" INTEGER,
    "category_id" INTEGER NOT NULL,
    "name" TEXT NOT NULL UNIQUE,
    "unit" TEXT NOT NULL,
    "base_cost_mxn" NUMERIC NOT NULL CHECK ("base_cost_mxn" >= 0),
    "fx_pass_through" NUMERIC NOT NULL DEFAULT 0 CHECK ("fx_pass_through" BETWEEN 0 AND 1),
    PRIMARY KEY ("id"),
    FOREIGN KEY ("category_id") REFERENCES "input_categories"("id") ON DELETE RESTRICT
);

-- Agricultural cycles with accounting close status (enforced by immutability trigger)
CREATE TABLE "production_cycles" (
    "id" INTEGER,
    "crop_year" INTEGER NOT NULL CHECK ("crop_year" BETWEEN 2020 AND 2030),
    "season" TEXT NOT NULL CHECK ("season" IN ('Primavera-Verano', 'Otoño-Invierno', 'Perenne-Anual')),
    "water_regime" TEXT NOT NULL CHECK ("water_regime" IN ('Riego Tecnificado', 'Riego Gravedad', 'Temporal')),
    "cycle_status" TEXT NOT NULL DEFAULT 'Abierto' CHECK ("cycle_status" IN ('Abierto', 'Cerrado')),
    PRIMARY KEY ("id"),
    UNIQUE ("crop_year", "season", "water_regime")
);

-- Benchmark regional production units (180+ commercial & smallholder units across 2021–2026)
CREATE TABLE "production_units" (
    "id" INTEGER,
    "unit_code" TEXT NOT NULL UNIQUE,
    "district_id" INTEGER NOT NULL,
    "commodity_id" INTEGER NOT NULL,
    "cycle_id" INTEGER NOT NULL,
    "tech_tier" TEXT NOT NULL CHECK ("tech_tier" IN ('Alta Tecnología', 'Media', 'Tradicional')),
    "planted_area_ha" NUMERIC NOT NULL CHECK ("planted_area_ha" > 0),
    "harvested_area_ha" NUMERIC NOT NULL CHECK ("harvested_area_ha" > 0 AND "harvested_area_ha" <= "planted_area_ha"),
    "realized_yield_ton_ha" NUMERIC NOT NULL CHECK ("realized_yield_ton_ha" > 0),
    "planting_date" TEXT NOT NULL,
    "harvest_date" TEXT NOT NULL CHECK ("harvest_date" > "planting_date"),
    PRIMARY KEY ("id"),
    FOREIGN KEY ("district_id") REFERENCES "agricultural_districts"("id") ON DELETE RESTRICT,
    FOREIGN KEY ("commodity_id") REFERENCES "commodities"("id") ON DELETE RESTRICT,
    FOREIGN KEY ("cycle_id") REFERENCES "production_cycles"("id") ON DELETE RESTRICT
);

-- Granular line-item cost ledger per hectare for each production unit
CREATE TABLE "unit_cost_ledgers" (
    "id" INTEGER,
    "unit_id" INTEGER NOT NULL,
    "input_id" INTEGER NOT NULL,
    "quantity_per_ha" NUMERIC NOT NULL CHECK ("quantity_per_ha" > 0),
    "unit_cost_mxn" NUMERIC NOT NULL CHECK ("unit_cost_mxn" >= 0),
    "incurred_date" TEXT NOT NULL,
    PRIMARY KEY ("id"),
    FOREIGN KEY ("unit_id") REFERENCES "production_units"("id") ON DELETE CASCADE,
    FOREIGN KEY ("input_id") REFERENCES "inputs"("id") ON DELETE RESTRICT
);

-- ============================================================================
-- 4. DERIVATIVES HEDGING & AUTOMATED RISK AUDIT TABLES
-- ============================================================================

-- Producer / cooperative price-risk hedge contracts (ASCA / FIRA / CME hedging programs)
CREATE TABLE "hedge_positions" (
    "id" INTEGER,
    "unit_id" INTEGER NOT NULL,
    "instrument_type" TEXT NOT NULL CHECK ("instrument_type" IN ('Put Option', 'Short Futures', 'Forward Fisico')),
    "open_date" TEXT NOT NULL,
    "settle_date" TEXT NOT NULL CHECK ("settle_date" >= "open_date"),
    "hedged_tons" NUMERIC NOT NULL CHECK ("hedged_tons" > 0),
    "strike_or_entry_mxn_ton" NUMERIC NOT NULL CHECK ("strike_or_entry_mxn_ton" > 0),
    "settlement_mxn_ton" NUMERIC NOT NULL CHECK ("settlement_mxn_ton" > 0),
    "premium_cost_mxn_ton" NUMERIC NOT NULL DEFAULT 0 CHECK ("premium_cost_mxn_ton" >= 0),
    PRIMARY KEY ("id"),
    FOREIGN KEY ("unit_id") REFERENCES "production_units"("id") ON DELETE CASCADE
);

-- Automated risk & volatility audit log populated automatically by SQLite Triggers
CREATE TABLE "audit_price_alerts" (
    "id" INTEGER,
    "commodity_id" INTEGER NOT NULL,
    "trade_date" TEXT NOT NULL,
    "prev_close_quote" NUMERIC NOT NULL,
    "new_close_quote" NUMERIC NOT NULL,
    "daily_return_pct" NUMERIC NOT NULL,
    "alert_severity" TEXT NOT NULL CHECK ("alert_severity" IN ('HIGH_VOLATILITY', 'EXTREME_TAIL_SHOCK')),
    "created_at" TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY ("id"),
    FOREIGN KEY ("commodity_id") REFERENCES "commodities"("id") ON DELETE CASCADE
);

-- ============================================================================
-- 5. INTEGRITY & RISK MANAGEMENT TRIGGERS
-- ============================================================================

-- Trigger 1: Prevent speculative over-hedging (> 100% of expected physical production)
CREATE TRIGGER "trg_prevent_overhedging"
BEFORE INSERT ON "hedge_positions"
FOR EACH ROW
BEGIN
    SELECT CASE
        WHEN (
            COALESCE((SELECT SUM("hedged_tons") FROM "hedge_positions" WHERE "unit_id" = NEW."unit_id"), 0)
            + NEW."hedged_tons"
        ) > (
            SELECT ("harvested_area_ha" * "realized_yield_ton_ha") * 1.0001
            FROM "production_units"
            WHERE "id" = NEW."unit_id"
        )
        THEN RAISE(ABORT, 'RISK_POLICY_VIOLATION: Hedged tonnage cannot exceed 100% of unit physical production.')
    END;
END;

-- Trigger 2: Accounting immutability — block ledger edits once a production cycle is closed
CREATE TRIGGER "trg_immutable_closed_cycle_costs"
BEFORE UPDATE ON "unit_cost_ledgers"
FOR EACH ROW
WHEN (
    SELECT pc."cycle_status"
    FROM "production_units" pu
    JOIN "production_cycles" pc ON pu."cycle_id" = pc."id"
    WHERE pu."id" = OLD."unit_id"
) = 'Cerrado'
BEGIN
    SELECT RAISE(ABORT, 'ACCOUNTING_LOCK_VIOLATION: Cannot modify cost ledgers of a closed production cycle.');
END;

-- Trigger 3: Automated market surveillance — flag daily futures moves >= |4.5%| into audit_price_alerts
CREATE TRIGGER "trg_detect_volatility_shock"
AFTER INSERT ON "futures_daily"
FOR EACH ROW
WHEN (
    SELECT "close_quote"
    FROM "futures_daily"
    WHERE "commodity_id" = NEW."commodity_id"
      AND "trade_date" < NEW."trade_date"
    ORDER BY "trade_date" DESC
    LIMIT 1
) IS NOT NULL
BEGIN
    INSERT INTO "audit_price_alerts" (
        "commodity_id", "trade_date", "prev_close_quote", "new_close_quote", "daily_return_pct", "alert_severity"
    )
    SELECT
        NEW."commodity_id",
        NEW."trade_date",
        prev."close_quote",
        NEW."close_quote",
        ROUND(((NEW."close_quote" - prev."close_quote") / prev."close_quote") * 100.0, 3),
        CASE
            WHEN ABS((NEW."close_quote" - prev."close_quote") / prev."close_quote") >= 0.075 THEN 'EXTREME_TAIL_SHOCK'
            ELSE 'HIGH_VOLATILITY'
        END
    FROM (
        SELECT "close_quote"
        FROM "futures_daily"
        WHERE "commodity_id" = NEW."commodity_id"
          AND "trade_date" < NEW."trade_date"
        ORDER BY "trade_date" DESC
        LIMIT 1
    ) AS prev
    WHERE ABS((NEW."close_quote" - prev."close_quote") / prev."close_quote") >= 0.045;
END;

-- ============================================================================
-- 6. COMPOSITE & COVERING INDEXES (Performance Engineering)
-- ============================================================================

CREATE INDEX "idx_futures_commodity_date_close"
    ON "futures_daily" ("commodity_id", "trade_date", "close_quote");

CREATE INDEX "idx_physical_prices_lookup"
    ON "regional_physical_prices" ("commodity_id", "district_id", "year_month", "observed_farmgate_mxn_ton");

CREATE INDEX "idx_units_commodity_district_cycle"
    ON "production_units" ("commodity_id", "district_id", "cycle_id");

CREATE INDEX "idx_ledgers_unit_covering"
    ON "unit_cost_ledgers" ("unit_id", "input_id", "quantity_per_ha", "unit_cost_mxn");

CREATE INDEX "idx_hedges_unit"
    ON "hedge_positions" ("unit_id");

CREATE INDEX "idx_alerts_commodity_severity"
    ON "audit_price_alerts" ("commodity_id", "alert_severity", "trade_date");

-- ============================================================================
-- 7. QUANTITATIVE & ECONOMETRIC ANALYTICAL VIEWS
-- ============================================================================

-- View 1: Daily International Futures converted to USD/MT & MXN/MT Import Parity Benchmark
--         + Daily Returns & 20-Day Moving Average using SQL Window Functions
CREATE VIEW "v_futures_parity_benchmark" AS
WITH "base_quotes" AS (
    SELECT
        f."commodity_id",
        c."name_es" AS "commodity",
        c."futures_ticker" AS "ticker",
        f."trade_date",
        f."close_quote",
        ROUND(f."close_quote" * c."quote_to_usd_ton_factor", 2) AS "futures_usd_ton",
        ROUND((f."close_quote" * c."quote_to_usd_ton_factor") + c."typical_basis_usd_ton", 2) AS "border_parity_usd_ton",
        m."usd_mxn",
        m."wti_usd_bbl",
        m."natgas_usd_mmbtu",
        ROUND(((f."close_quote" * c."quote_to_usd_ton_factor") + c."typical_basis_usd_ton") * m."usd_mxn", 2) AS "import_parity_mxn_ton",
        LAG(f."close_quote") OVER (PARTITION BY f."commodity_id" ORDER BY f."trade_date") AS "prev_close_quote"
    FROM "futures_daily" f
    JOIN "commodities" c ON f."commodity_id" = c."id"
    JOIN "macro_daily" m ON f."trade_date" = m."trade_date"
)
SELECT
    "commodity_id",
    "commodity",
    "ticker",
    "trade_date",
    "close_quote",
    "futures_usd_ton",
    "border_parity_usd_ton",
    "usd_mxn",
    "import_parity_mxn_ton",
    "wti_usd_bbl",
    "natgas_usd_mmbtu",
    ROUND((("close_quote" - "prev_close_quote") / "prev_close_quote") * 100.0, 4) AS "daily_return_pct",
    ROUND(
        AVG("import_parity_mxn_ton") OVER (
            PARTITION BY "commodity_id"
            ORDER BY "trade_date"
            ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
        ),
        2
    ) AS "ma20_parity_mxn_ton"
FROM "base_quotes";

-- View 2: Granular Unit Cost Aggregation (Variable vs Fixed Cost/ha & Unit Cost MXN/ton)
CREATE VIEW "v_unit_cost_accounting" AS
SELECT
    pu."id" AS "unit_id",
    pu."unit_code",
    s."name" AS "state",
    s."macro_region",
    ad."ddr_code",
    ad."name" AS "district",
    c."name_es" AS "commodity",
    c."category" AS "commodity_category",
    pc."crop_year",
    pc."season",
    pc."water_regime",
    pu."tech_tier",
    pu."planted_area_ha",
    pu."harvested_area_ha",
    pu."realized_yield_ton_ha",
    ROUND(pu."harvested_area_ha" * pu."realized_yield_ton_ha", 2) AS "total_output_tons",
    pu."harvest_date",
    ROUND(SUM(CASE WHEN ic."cost_nature" = 'Variable' THEN l."quantity_per_ha" * l."unit_cost_mxn" ELSE 0 END), 2) AS "variable_cost_ha_mxn",
    ROUND(SUM(CASE WHEN ic."cost_nature" = 'Fijo' THEN l."quantity_per_ha" * l."unit_cost_mxn" ELSE 0 END), 2) AS "fixed_cost_ha_mxn",
    ROUND(SUM(l."quantity_per_ha" * l."unit_cost_mxn"), 2) AS "total_cost_ha_mxn",
    ROUND(SUM(l."quantity_per_ha" * l."unit_cost_mxn") / pu."realized_yield_ton_ha", 2) AS "breakeven_price_mxn_ton"
FROM "production_units" pu
JOIN "agricultural_districts" ad ON pu."district_id" = ad."id"
JOIN "states" s ON ad."state_id" = s."id"
JOIN "commodities" c ON pu."commodity_id" = c."id"
JOIN "production_cycles" pc ON pu."cycle_id" = pc."id"
JOIN "unit_cost_ledgers" l ON l."unit_id" = pu."id"
JOIN "inputs" i ON l."input_id" = i."id"
JOIN "input_categories" ic ON i."category_id" = ic."id"
GROUP BY pu."id";

-- View 3: Derivatives Hedging Payoff Summary per Production Unit
CREATE VIEW "v_unit_hedging_payoff" AS
SELECT
    h."unit_id",
    COUNT(*) AS "num_contracts",
    GROUP_CONCAT(DISTINCT h."instrument_type") AS "instruments_used",
    ROUND(SUM(h."hedged_tons"), 2) AS "hedged_tons",
    ROUND(
        SUM(
            CASE
                WHEN h."instrument_type" = 'Put Option' THEN
                    (MAX(h."strike_or_entry_mxn_ton" - h."settlement_mxn_ton", 0) - h."premium_cost_mxn_ton") * h."hedged_tons"
                ELSE -- Short Futures or Forward Fisico
                    ((h."strike_or_entry_mxn_ton" - h."settlement_mxn_ton") - h."premium_cost_mxn_ton") * h."hedged_tons"
            END
        ),
        2
    ) AS "net_hedge_pnl_mxn"
FROM "hedge_positions" h
GROUP BY h."unit_id";

-- View 4: Full Unhedged vs. Hedged Farm Profitability, B/C Ratio & Break-Even Cushion
CREATE VIEW "v_unit_profitability_and_risk" AS
SELECT
    uca."unit_id",
    uca."unit_code",
    uca."state",
    uca."macro_region",
    uca."district",
    uca."commodity",
    uca."crop_year",
    uca."season",
    uca."water_regime",
    uca."tech_tier",
    uca."harvested_area_ha",
    uca."realized_yield_ton_ha",
    uca."total_output_tons",
    rpp."observed_farmgate_mxn_ton" AS "spot_price_mxn_ton",
    uca."breakeven_price_mxn_ton",
    ROUND(uca."total_cost_ha_mxn" / rpp."observed_farmgate_mxn_ton", 2) AS "breakeven_yield_ton_ha",
    ROUND(uca."realized_yield_ton_ha" * rpp."observed_farmgate_mxn_ton", 2) AS "spot_revenue_ha_mxn",
    uca."total_cost_ha_mxn",
    ROUND((uca."realized_yield_ton_ha" * rpp."observed_farmgate_mxn_ton") - uca."total_cost_ha_mxn", 2) AS "unhedged_margin_ha_mxn",
    COALESCE(hp."hedged_tons", 0) AS "hedged_tons",
    ROUND(COALESCE(hp."hedged_tons", 0) * 100.0 / uca."total_output_tons", 1) AS "hedge_coverage_pct",
    ROUND(COALESCE(hp."net_hedge_pnl_mxn", 0) / uca."harvested_area_ha", 2) AS "hedge_pnl_ha_mxn",
    ROUND(
        ((uca."realized_yield_ton_ha" * rpp."observed_farmgate_mxn_ton") - uca."total_cost_ha_mxn")
        + (COALESCE(hp."net_hedge_pnl_mxn", 0) / uca."harvested_area_ha"),
        2
    ) AS "hedged_margin_ha_mxn",
    ROUND(
        (
            ((uca."realized_yield_ton_ha" * rpp."observed_farmgate_mxn_ton") + (COALESCE(hp."net_hedge_pnl_mxn", 0) / uca."harvested_area_ha"))
            / uca."total_cost_ha_mxn"
        ),
        2
    ) AS "hedged_bc_ratio"
FROM "v_unit_cost_accounting" uca
JOIN "production_units" pu ON uca."unit_id" = pu."id"
JOIN "regional_physical_prices" rpp
    ON rpp."commodity_id" = pu."commodity_id"
   AND rpp."district_id" = pu."district_id"
   AND rpp."year_month" = substr(pu."harvest_date", 1, 7)
LEFT JOIN "v_unit_hedging_payoff" hp ON hp."unit_id" = uca."unit_id";

-- View 5: Cost Structure Share (%) by Commodity and Input Category (Window Partition)
CREATE VIEW "v_commodity_cost_structure" AS
SELECT
    c."name_es" AS "commodity",
    ic."name" AS "input_category",
    ic."cost_nature",
    ic."energy_linked",
    ROUND(SUM(l."quantity_per_ha" * l."unit_cost_mxn"), 2) AS "sample_spend_mxn_ha",
    ROUND(
        SUM(l."quantity_per_ha" * l."unit_cost_mxn") * 100.0 /
        SUM(SUM(l."quantity_per_ha" * l."unit_cost_mxn")) OVER (PARTITION BY c."name_es"),
        2
    ) AS "cost_share_pct"
FROM "unit_cost_ledgers" l
JOIN "production_units" pu ON l."unit_id" = pu."id"
JOIN "commodities" c ON pu."commodity_id" = c."id"
JOIN "inputs" i ON l."input_id" = i."id"
JOIN "input_categories" ic ON i."category_id" = ic."id"
GROUP BY c."name_es", ic."name", ic."cost_nature", ic."energy_linked";
