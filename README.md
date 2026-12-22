# AgroMetrics & Risk Engine MX

**Relational Database System for Mexican Agricultural Economics, Import Parity Pricing (*Precio de Indiferencia*), Farm-Level Cost Accounting, and Commodity Derivatives Hedging (2021–2026 Empirical Market Series)**

[![SQLite 3](https://img.shields.io/badge/SQLite_3-BCNF_%7C_Triggers_%7C_Window_SQL-003B57?style=flat-square&logo=sqlite&logoColor=white)](#)
[![Python 3](https://img.shields.io/badge/Python-ETL_%7C_yfinance_%7C_Matplotlib-3776AB?style=flat-square&logo=python&logoColor=white)](#)
[![Harvard CS50 SQL](https://img.shields.io/badge/Harvard_CS50_SQL-Final_Project-A51C30?style=flat-square)](#)

**Author:** Gabriel Alejandro Basilio Almaraz — *Agricultural Economics Engineering (UACh – DICEA)*  
**Links:** [LinkedIn](https://www.linkedin.com/in/gabriel-basilio-almaraz/) · [GitHub (`@Alejandro0521`)](https://github.com/Alejandro0521)

---

## Executive Highlights (14,269 Relational Tuples)

- **Empirical Market Foundation (2021–2026):** Integrates **9,004 real daily OHLCV futures records** across CME/CBOT & ICE (`ZC=F` Corn, `ZW=F` Wheat, `ZS=F` Soybeans, `KC=F` Coffee, `LE=F` Live Cattle, `SB=F` Sugar #11) joined to **1,554 real daily macro-energy benchmarks** (`USD/MXN` spot FX, WTI Crude Oil `CL=F`, and Henry Hub Natural Gas `NG=F`).
- **Strict BCNF Architecture (13 Tables, 3 Triggers, 6 Covering Indexes, 5 Views):**
  - Enforces **anti-speculation risk policy** (`trg_prevent_overhedging` aborts any hedge exceeding `100%` of physical production).
  - Enforces **accounting immutability** (`trg_immutable_closed_cycle_costs` locks historical closed-cycle cost ledgers).
  - Runs **automated market surveillance** (`trg_detect_volatility_shock` automatically captured **209 real historical volatility shocks `>= |4.5%|`** during ingestion).
- **Quantitative SQL Analytics (`queries.sql`):** Computes Mexican **Import Parity (*Precio de Indiferencia*) in MXN/MT**, non-parametric **Historical Value-at-Risk (`VaR 95%` & `VaR 99%`)**, spatial arbitrage basis spreads across **14 Mexican DDRs**, and **Put Option / Futures hedging stress tests** under simultaneous fertilizer (`+30%`) and commodity price (`-12%`) shocks.

---

## Visual Architecture & Empirical Findings

### 1. Relational BCNF Entity-Relationship Diagram
![ER Diagram](docs/er_diagram.png)

### 2. Mexican Import Parity (*Precio de Indiferencia*) & Natural Gas / FX Drivers (2021–2026)
![Import Parity](docs/charts/01_import_parity_and_macro_2021_2026.png)

### 3. Empirical Annualized Volatility & Non-Parametric Historical VaR (95% / 99%)
![Volatility and VaR](docs/charts/02_empirical_volatility_and_var.png)

### 4. Derivatives Hedging Effectiveness Under Macro Fertilizer & Price Stress Test
![Hedging Stress Test](docs/charts/03_hedging_macro_stress_test.png)

---

## Repository Structure

```text
.
├── DESIGN.md                       # Harvard CS50 SQL formal design specification
├── README.md                       # Executive & technical portfolio overview
├── schema.sql                      # 13 BCNF tables, 3 triggers, 6 covering indexes, 5 views
├── seed.sql                        # Offline reproducible SQL dump (14,000+ tuples)
├── queries.sql                     # Institutional analytical & transactional SQL suite
├── agrometrics.db                  # Compiled & verified SQLite 3 database
├── src/
│   ├── etl_pipeline.py             # Live Yahoo Finance + Mexican DDR agro-economic ETL
│   └── generate_visuals.py         # Renders ER diagram & empirical charts from SQLite
├── tests/
│   └── test_and_benchmark.py       # Automated FK/Trigger unit tests & EXPLAIN QUERY PLAN benchmark
├── data/
│   ├── macro_daily_2021_2026.csv   # Empirical USD/MXN, WTI & Henry Hub series
│   └── futures_daily_2021_2026.csv # Empirical CME/CBOT & ICE OHLCV series
└── docs/
    ├── BENCHMARKS.md               # Covering-index query plan & latency benchmarks
    ├── er_diagram.png              # High-resolution schema diagram
    └── charts/                     # Empirical charts queried directly from agrometrics.db
```

---

## Quickstart & Reproducibility

### Option A — Rebuild Offline from Pure SQL (Zero Dependencies)
```bash
rm -f agrometrics.db
sqlite3 agrometrics.db < schema.sql
sqlite3 agrometrics.db < seed.sql
sqlite3 -header -column agrometrics.db < queries.sql
```

### Option B — Run Full Live ETL, Integrity Tests & Visuals
```bash
uv run --with yfinance --with pandas --with numpy python3 src/etl_pipeline.py
python3 tests/test_and_benchmark.py
uv run --with pandas --with numpy --with matplotlib python3 src/generate_visuals.py
```
