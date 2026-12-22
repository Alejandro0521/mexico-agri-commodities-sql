# Design Document — AgroMetrics & Risk Engine MX

**Author:** Gabriel Alejandro Basilio Almaraz  
**GitHub:** `Alejandro0521` | **edX:** `AlejandroBasi_1`  
**Affiliation:** Agricultural Economics Engineering (UACh – DICEA), Texcoco, Mexico  
**Course:** CS50's Introduction to Databases with SQL — Harvard University

---

## Video Overview

*(Insert your public or unlisted YouTube URL here once recorded — max 3:00 minutes.)*

---

## Scope

### Purpose
**AgroMetrics & Risk Engine MX** is an empirical relational database system in **Boyce–Codd Normal Form (BCNF)** built to answer core quantitative questions in Mexican agricultural economics, commodity trading, and farm-level credit/price risk management:
1. **International-to-Local Spatial Transmission (*Precio de Indiferencia*):** How do daily Chicago (CME/CBOT) and ICE agricultural futures (`ZC=F` Corn, `ZW=F` Wheat, `ZS=F` Soybeans, `KC=F` Coffee, `LE=F` Live Cattle, `SB=F` Sugar) translate into Mexican regional farm-gate parity prices in MXN/metric ton after accounting for `USD/MXN` spot FX, port/border freight to Mexican *Distritos de Desarrollo Rural* (DDRs), and local physical basis?
2. **Energy-to-Fertilizer Cost Pass-Through:** How much do Henry Hub Natural Gas (`NG=F` — primary feedstock for Ammonia/Urea) and WTI Crude Oil (`CL=F` — agricultural diesel & transport) compress farm-level margins across irrigated vs. rainfed regimes?
3. **Derivatives Hedging & Downside Risk (`VaR`):** How effectively do producer **Put Options**, **Short Futures**, and **Physical Forwards** protect net margins per hectare against tail price drops while enforcing strict anti-speculation risk limits (`<= 100%` of expected physical output)?

### Data Scale & Empirical Grounding (`14,269` Relational Tuples)
- **`9,004` real daily OHLCV futures observations (2021–2026)** across 6 CME/ICE contracts.
- **`1,554` real daily macro-energy trading days (2021–2026)** for `USD/MXN`, WTI Crude, and Henry Hub Natural Gas.
- **`209` historical tail-volatility alerts (`>= |4.5%|` daily moves)** automatically detected and logged during ingestion by a SQLite `AFTER INSERT` trigger.
- **`2,088` monthly regional physical price observations** across **10 Mexican states** and **14 DDR agricultural hubs** (including Guasave, Valle del Yaqui, Uruapan, Celaya, Texcoco, Córdoba, and Soconusco).
- **`150` benchmark production units**, **`1,112` granular cost ledger items**, and **`55` derivatives hedge positions** across 2021–2026 cycles.

### Out of Scope
- Sub-second tick/order-book microstructure data (daily OHLCV settlement is sufficient for seasonal hedging and import parity).
- Individual farmer personally identifiable information (PII) or tax invoices (CFDI).
- Geospatial polygon rasters (spatial freight friction is modeled via explicit port-to-DDR USD/ton transport differentials).

---

## Functional Requirements

Users of **AgroMetrics & Risk Engine MX** can:
1. **Convert raw exchange quotes (`cents/bu`, `cents/lb`) into Mexican Import Parity (`MXN/MT`)** dynamically via SQL views, incorporating 20-day rolling moving averages and daily return series.
2. **Compute non-parametric Historical Value-at-Risk (`VaR 95%` and `VaR 99%`)** and annualized volatility purely in SQL using `ROW_NUMBER()` and window partitions.
3. **Audit unit production costs** split into `Variable` vs. `Fijo` and energy-linked shares (`%` of total cost per hectare) via partitioned window functions.
4. **Evaluate derivatives hedging P&L** (non-linear payoff `MAX(K - S_T, 0) - premium` for Put Options vs. linear payoff `(F_0 - S_T)` for Short Futures/Forwards) alongside unhedged vs. hedged `B/C` ratios and break-even yields (`ton/ha`).
5. **Enforce institutional risk & accounting policies automatically inside the database engine** via triggers (blocking speculative over-hedging `> 100%` of physical tonnage, locking closed accounting cycles, and logging extreme volatility days).

---

## Representation

### Entity-Relationship Diagram (BCNF — 13 Tables)

![Entity-Relationship Diagram](docs/er_diagram.png)

```mermaid
erDiagram
    states ||--o{ agricultural_districts : "contains"
    agricultural_districts ||--o{ regional_physical_prices : "observes"
    agricultural_districts ||--o{ production_units : "hosts"
    commodities ||--o{ futures_daily : "trades_as"
    commodities ||--o{ regional_physical_prices : "priced_in"
    commodities ||--o{ production_units : "cultivated_as"
    commodities ||--o{ audit_price_alerts : "triggers"
    macro_daily ||--o{ futures_daily : "aligns_with"
    production_cycles ||--o{ production_units : "governs"
    input_categories ||--o{ inputs : "classifies"
    inputs ||--o{ unit_cost_ledgers : "billed_in"
    production_units ||--o{ unit_cost_ledgers : "incurs"
    production_units ||--o{ hedge_positions : "hedges_with"
```

### Entities & Design Rationale

1. **`states`** (`id`, `iso_code`, `name`, `macro_region`): Normalized state dimension with `CHECK` constraint restricting `macro_region` to Mexico's 6 agricultural regions.
2. **`agricultural_districts`** (`id`, `ddr_code`, `name`, `state_id`, `altitude_masl`, `nearest_port_or_border`, `freight_usd_per_ton`): Models SADER/SIAP *Distritos de Desarrollo Rural* and their exact inland freight cost from entry ports/borders — eliminating transitive dependency of freight on production units (3NF/BCNF).
3. **`commodities`** (`id`, `name_es`, `name_en`, `category`, `futures_ticker`, `exchange`, `quote_unit`, `quote_to_usd_ton_factor`, `typical_basis_usd_ton`): Stores exact physical-to-metric-ton conversion factors (`0.3936825` for Corn bushels, `0.3674370` for Wheat/Soy bushels, `22.046226` for `cents/lb` contracts). Allows `NULL` `futures_ticker` for domestic spot-only crops (`Maíz Blanco`, `Aguacate Hass`).
4. **`macro_daily`** (`trade_date` PK, `usd_mxn`, `wti_usd_bbl`, `natgas_usd_mmbtu`): Separating daily FX and energy benchmarks into their own date-keyed relation avoids repeating `usd_mxn`, `wti`, and `natgas` 6 times per day across `futures_daily` (saving >27,000 redundant attribute cells and guaranteeing BCNF).
5. **`futures_daily`** (`id`, `commodity_id`, `trade_date`, `open_quote`, `high_quote`, `low_quote`, `close_quote`, `volume`): Enforces `UNIQUE(commodity_id, trade_date)`, `CHECK(high_quote >= low_quote)`, and foreign keys to both `commodities` and `macro_daily`.
6. **`regional_physical_prices`** (`id`, `commodity_id`, `district_id`, `year_month`, `local_basis_usd_ton`, `observed_farmgate_mxn_ton`): Monthly local basis and farm-gate prices per DDR.
7. **`input_categories`** & **`inputs`**: Separates cost nature (`Variable`/`Fijo`) and `energy_linked` flags at the category level while storing unit-specific `fx_pass_through` (`0..1`) on individual inputs.
8. **`production_cycles`**: Composite `UNIQUE(crop_year, season, water_regime)` plus `cycle_status` (`Abierto`/`Cerrado`).
9. **`production_units`**: Regional farm benchmark records enforcing `harvested_area_ha <= planted_area_ha` and `harvest_date > planting_date`.
10. **`unit_cost_ledgers`**: Line-item input expenditure per hectare (`ON DELETE CASCADE` from `production_units`).
11. **`hedge_positions`**: Derivatives contracts (`Put Option`, `Short Futures`, `Forward Fisico`) tied to `production_units` (`ON DELETE CASCADE`).
12. **`audit_price_alerts`**: Append-only surveillance table automatically populated by `trg_detect_volatility_shock`.

### Automated Database Triggers
- **`trg_prevent_overhedging` (`BEFORE INSERT ON hedge_positions`):** Computes cumulative hedged tonnage for the unit and calls `RAISE(ABORT, 'RISK_POLICY_VIOLATION...')` if total hedged volume exceeds `100%` of physical production (`harvested_area_ha * realized_yield_ton_ha`).
- **`trg_immutable_closed_cycle_costs` (`BEFORE UPDATE ON unit_cost_ledgers`):** Blocks retroactive cost tampering once a unit's `production_cycles.cycle_status = 'Cerrado'`.
- **`trg_detect_volatility_shock` (`AFTER INSERT ON futures_daily`):** Compares each newly inserted settlement against the prior trading day and logs `HIGH_VOLATILITY` (`>= 4.5%`) or `EXTREME_TAIL_SHOCK` (`>= 7.5%`) alerts automatically.

---

## Optimizations & Empirical Query-Plan Benchmarks

Six targeted composite/covering B-tree indexes were engineered so high-frequency analytical joins resolve directly inside index leaves (`USING COVERING INDEX`) without table heap lookups:
- `idx_futures_commodity_date_close` on `futures_daily(commodity_id, trade_date, close_quote)`
- `idx_ledgers_unit_covering` on `unit_cost_ledgers(unit_id, input_id, quantity_per_ha, unit_cost_mxn)`
- `idx_physical_prices_lookup` on `regional_physical_prices(commodity_id, district_id, year_month, observed_farmgate_mxn_ton)`
- `idx_units_commodity_district_cycle` on `production_units(commodity_id, district_id, cycle_id)`
- `idx_hedges_unit` on `hedge_positions(unit_id)`
- `idx_alerts_commodity_severity` on `audit_price_alerts(commodity_id, alert_severity, trade_date)`

See [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md) for reproducible `EXPLAIN QUERY PLAN` trees and 400-iteration latency measurements showing **up to ~3x speedup** on covering-index range scans over `futures_daily` and `unit_cost_ledgers`.

---

## Limitations & Future Work

1. **Basis & Farm-Unit Calibration:** While the `9,004` futures rows and `1,554` FX/energy rows are 100% empirical daily market observations (2021–2026), farm-unit ledgers and monthly DDR basis spreads are calibrated benchmark distributions aligned to SIAP/FIRA agronomic parameters rather than confidential farm tax records.
2. **Constant Contract Multiplier Assumption:** `futures_daily` tracks front-month continuous futures (`ZC=F`, `ZW=F`, etc.), which can exhibit roll-yield jumps on contract expiration dates. Future work can store individual contract maturities (`ZCZ26`, `ZCH27`) to model term-structure carry (`contango` vs. `backwardation`).
3. **Single-Writer Engine:** SQLite 3 excels at embedded OLAP and reproducible research; scaling to concurrent multi-desk trading or cooperative ERP workloads translates directly to PostgreSQL / Google Cloud SQL.
