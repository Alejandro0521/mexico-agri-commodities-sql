#!/usr/bin/env python3
"""
AgroMetrics & Risk Engine MX — Empirical Market & Agro-Economic ETL Pipeline
Downloads 6 years (2021–2026) of real daily CME/CBOT & ICE futures + USD/MXN +
WTI Crude + Henry Hub Natural Gas, calibrates Mexican DDR regional farm-gate
parity prices, cost ledgers, and producer hedge contracts, builds agrometrics.db,
and exports a reproducible offline seed.sql + CSV snapshots.
"""

import os
import random
import sqlite3
import numpy as np
import pandas as pd
import yfinance as yf

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql")
DB_PATH = os.path.join(BASE_DIR, "agrometrics.db")
SEED_PATH = os.path.join(BASE_DIR, "seed.sql")

os.makedirs(DATA_DIR, exist_ok=True)
random.seed(20260521)
np.random.seed(20260521)

# 1. Fetch real 2021-2026 market data from Yahoo Finance
FUTURES_TICKERS = ["ZC=F", "ZW=F", "ZS=F", "KC=F", "LE=F", "SB=F"]
MACRO_TICKERS = ["MXN=X", "CL=F", "NG=F"]
ALL_TICKERS = FUTURES_TICKERS + MACRO_TICKERS

print("[1/5] Downloading 2021–2026 empirical market series (CME/ICE, USD/MXN, WTI, NatGas)...")
raw = yf.download(ALL_TICKERS, start="2021-01-01", progress=False, auto_adjust=False)

# Build clean daily macro DataFrame (forward-fill holidays across FX/Energy so every futures day has macro)
macro_df = pd.DataFrame({
    "usd_mxn": raw["Close"]["MXN=X"],
    "wti_usd_bbl": raw["Close"]["CL=F"],
    "natgas_usd_mmbtu": raw["Close"]["NG=F"],
}).sort_index().ffill().bfill()
macro_df = macro_df[macro_df["usd_mxn"] > 0].dropna()
macro_df.index.name = "trade_date"
macro_df.to_csv(os.path.join(DATA_DIR, "macro_daily_2021_2026.csv"), float_format="%.4f")

# Build clean daily OHLCV futures DataFrame
futures_rows = []
COMMODITIES = [
    # id, name_es, name_en, category, ticker, exchange, unit, factor_to_usd_ton, typical_basis_usd_ton
    (1, "Maíz Amarillo",      "Yellow Corn",      "Granos",           "ZC=F", "CBOT/CME",   "US cents/bu", 0.3936825, 38.0),
    (2, "Trigo Panificable",  "Bread Wheat",      "Granos",           "ZW=F", "CBOT/CME",   "US cents/bu", 0.3674370, 42.0),
    (3, "Soya",               "Soybeans",         "Oleaginosas",      "ZS=F", "CBOT/CME",   "US cents/bu", 0.3674370, 45.0),
    (4, "Café Arábica",       "Arabica Coffee",   "Agroindustriales", "KC=F", "ICE",        "US cents/lb", 22.046226, -120.0),
    (5, "Bovino en Pie",      "Live Cattle",      "Pecuarios",        "LE=F", "CME",        "US cents/lb", 22.046226, -310.0),
    (6, "Azúcar / Caña",      "Raw Sugar #11",    "Agroindustriales", "SB=F", "ICE",        "US cents/lb", 22.046226, 65.0),
    (7, "Maíz Blanco",        "White Corn",       "Granos",           None,   "SNIIM-Spot", "MXN/ton",     1.0,       58.0),
    (8, "Aguacate Hass",      "Hass Avocado",     "Frutales",         None,   "SNIIM-Spot", "MXN/ton",     1.0,       0.0),
]
ticker_to_cid = {c[4]: c[0] for c in COMMODITIES if c[4] is not None}

valid_macro_dates = set(macro_df.index.strftime("%Y-%m-%d"))
for tkr, cid in ticker_to_cid.items():
    sub = pd.DataFrame({
        "open": raw["Open"][tkr],
        "high": raw["High"][tkr],
        "low": raw["Low"][tkr],
        "close": raw["Close"][tkr],
        "volume": raw["Volume"][tkr].fillna(0),
    }).dropna(subset=["open", "high", "low", "close"]).sort_index()

    for dt, r in sub.iterrows():
        d_str = dt.strftime("%Y-%m-%d")
        if d_str not in valid_macro_dates:
            continue
        o, h, l, c_val = float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])
        if min(o, h, l, c_val) <= 0:
            continue
        hi = max(h, o, l, c_val)
        lo = min(l, o, h, c_val)
        vol = max(0, int(r["volume"]))
        futures_rows.append((cid, d_str, round(o, 4), round(hi, 4), round(lo, 4), round(c_val, 4), vol))

futures_rows.sort(key=lambda x: (x[1], x[0]))
pd.DataFrame(
    futures_rows,
    columns=["commodity_id", "trade_date", "open_quote", "high_quote", "low_quote", "close_quote", "volume"]
).to_csv(os.path.join(DATA_DIR, "futures_daily_2021_2026.csv"), index=False)

print(f"      -> {len(macro_df):,} macro trading days | {len(futures_rows):,} empirical OHLCV futures rows.")

# 2. Initialize SQLite DB from schema.sql
print("[2/5] Creating SQLite database and applying BCNF schema, triggers & views...")
if os.path.exists(DB_PATH):
    os.remove(DB_PATH)

conn = sqlite3.connect(DB_PATH)
conn.execute("PRAGMA foreign_keys = ON;")
with open(SCHEMA_PATH, encoding="utf-8") as f:
    conn.executescript(f.read())

# 3. Populate Geographic, Commodity & Input Master Tables
STATES = [
    (1,  "MX-SIN", "Sinaloa",          "Noroeste"),
    (2,  "MX-SON", "Sonora",           "Noroeste"),
    (3,  "MX-CHH", "Chihuahua",        "Norte"),
    (4,  "MX-TAM", "Tamaulipas",       "Norte"),
    (5,  "MX-JAL", "Jalisco",          "Occidente"),
    (6,  "MX-MIC", "Michoacán",        "Occidente"),
    (7,  "MX-GUA", "Guanajuato",       "Bajío"),
    (8,  "MX-MEX", "Estado de México", "Centro"),
    (9,  "MX-VER", "Veracruz",         "Sur-Sureste"),
    (10, "MX-CHP", "Chiapas",          "Sur-Sureste"),
]

DISTRICTS = [
    (1,  "DDR-134-GUA", "Guasave",                1,  50,   "Topolobampo",       18.0),
    (2,  "DDR-136-CUL", "Culiacán",               1,  60,   "Topolobampo",       21.0),
    (3,  "DDR-148-CAJ", "Cajeme (Valle del Yaqui)",2, 40,   "Guaymas",           19.0),
    (4,  "DDR-006-CUA", "Cuauhtémoc",             3,  2060, "Ciudad Juárez",     34.0),
    (5,  "DDR-156-DIA", "Díaz Ordaz / Río Bravo", 4,  35,   "Matamoros / Altamira", 22.0),
    (6,  "DDR-071-CGU", "Ciudad Guzmán",          5,  1507, "Manzanillo",        29.0),
    (7,  "DDR-066-BAR", "La Barca (Ciénega)",     5,  1530, "Manzanillo",        33.0),
    (8,  "DDR-097-URU", "Uruapan",                6,  1620, "Lázaro Cárdenas",   28.0),
    (9,  "DDR-092-ZAM", "Zamora",                 6,  1560, "Lázaro Cárdenas",   30.0),
    (10, "DDR-045-CEL", "Celaya",                 7,  1750, "Altamira / Veracruz",41.0),
    (11, "DDR-075-TEX", "Texcoco (Valle de México)",8,2250, "Veracruz",          46.0),
    (12, "DDR-073-TOL", "Toluca",                 8,  2660, "Veracruz",          49.0),
    (13, "DDR-119-COR", "Córdoba",                9,  860,  "Veracruz",          19.0),
    (14, "DDR-108-TAP", "Tapachula (Soconusco)",  10, 170,  "Puerto Chiapas",    25.0),
]

INPUT_CATEGORIES = [
    (1, "Semilla y Material Vegetativo", "Variable", 0),
    (2, "Fertilizantes Nitrogenados y Fosfatados", "Variable", 1),
    (3, "Protección Fitosanitaria",      "Variable", 0),
    (4, "Agua, Bombeo y Energía",        "Variable", 1),
    (5, "Mano de Obra y Cosecha",        "Variable", 0),
    (6, "Maquinaria, Diésel y Fletes",   "Variable", 1),
    (7, "Seguro Agrícola y Cuotas Fijas","Fijo",     0),
]

INPUTS = [
    (1,  1, "Semilla Híbrida Certificada Alto Rendimiento", "saco",     4150.0, 0.65),
    (2,  1, "Semilla Seleccionada / Planta Injertada",      "unidad",     72.0, 0.20),
    (3,  2, "Urea Granulada 46-0-0 (Vinculada a Gas Nat.)", "ton",     11900.0, 0.85),
    (4,  2, "Fosfato Diamónico DAP 18-46-0",                "ton",     15800.0, 0.85),
    (5,  3, "Programa Fitosanitario Integral",              "paquete",  4350.0, 0.70),
    (6,  4, "Energía Eléctrica Bombeo y Cuota Módulo Riego","ha",       5400.0, 0.25),
    (7,  5, "Jornales Agrícolas y Cuadrilla de Corte",      "jornal",    350.0, 0.05),
    (8,  6, "Labores Mecanizadas, Diésel Agro y Acarreo",   "servicio", 6950.0, 0.50),
    (9,  7, "Póliza Seguro Climático Catastrófico / FIRA",  "ha",       2350.0, 0.15),
    (10, 1, "Alimento Balanceado y Suplemento Mineral",     "ton",      6850.0, 0.60),
]

CYCLES = []
cy_id = 1
for yr in range(2021, 2027):
    status = "Cerrado" if yr <= 2025 else "Abierto"
    for season in ("Otoño-Invierno", "Primavera-Verano", "Perenne-Anual"):
        for reg in ("Riego Tecnificado", "Riego Gravedad", "Temporal"):
            if season == "Otoño-Invierno" and reg == "Temporal":
                continue
            CYCLES.append((cy_id, yr, season, reg, status))
            cy_id += 1

with conn:
    conn.executemany("INSERT INTO states VALUES (?, ?, ?, ?);", STATES)
    conn.executemany("INSERT INTO agricultural_districts VALUES (?, ?, ?, ?, ?, ?, ?);", DISTRICTS)
    conn.executemany("INSERT INTO commodities VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);", COMMODITIES)
    conn.executemany("INSERT INTO input_categories VALUES (?, ?, ?, ?);", INPUT_CATEGORIES)
    conn.executemany("INSERT INTO inputs VALUES (?, ?, ?, ?, ?, ?);", INPUTS)
    conn.executemany("INSERT INTO production_cycles VALUES (?, ?, ?, ?, ?);", CYCLES)

    print("[3/5] Inserting empirical macro & futures time series (firing volatility shock trigger)...")
    macro_tuples = [
        (dt.strftime("%Y-%m-%d"), round(float(r["usd_mxn"]), 4), round(float(r["wti_usd_bbl"]), 4), round(float(r["natgas_usd_mmbtu"]), 4))
        for dt, r in macro_df.iterrows()
    ]
    conn.executemany("INSERT INTO macro_daily VALUES (?, ?, ?, ?);", macro_tuples)
    conn.executemany(
        "INSERT INTO futures_daily (commodity_id, trade_date, open_quote, high_quote, low_quote, close_quote, volume) VALUES (?, ?, ?, ?, ?, ?, ?);",
        futures_rows
    )

# 4. Compute empirical monthly averages from DB to calibrate regional physical prices & fertilizer shocks
print("[4/5] Generating empirically anchored Mexican regional prices, 216 production units & ledgers...")
monthly_parity = pd.read_sql_query("""
    SELECT
        commodity_id,
        substr(trade_date, 1, 7) AS ym,
        AVG(futures_usd_ton) AS fut_usd_ton,
        AVG(usd_mxn) AS fx,
        AVG(natgas_usd_mmbtu) AS natgas,
        AVG(wti_usd_bbl) AS wti
    FROM v_futures_parity_benchmark
    GROUP BY commodity_id, substr(trade_date, 1, 7)
""", conn)

mp_lookup = {(int(r.commodity_id), r.ym): r for r in monthly_parity.itertuples()}
corn_lookup = {r.ym: r for r in monthly_parity[monthly_parity["commodity_id"] == 1].itertuples()}
all_yms = sorted(monthly_parity["ym"].unique())
district_map = {d[0]: d for d in DISTRICTS}
comm_map = {c[0]: c for c in COMMODITIES}

# Map realistic Commodity -> Districts in Mexico
COMM_DISTRICTS = {
    1: [4, 5, 6, 7, 10],           # Maíz Amarillo: Chihuahua, Tamaulipas, Jalisco, Guanajuato
    2: [1, 3, 10],                 # Trigo: Sinaloa, Sonora (Yaqui), Guanajuato
    3: [5, 14],                    # Soya: Tamaulipas, Chiapas
    4: [13, 14],                   # Café Arábica: Córdoba (Veracruz), Soconusco (Chiapas)
    5: [2, 3, 6, 13],              # Bovino: Sinaloa, Sonora, Jalisco, Veracruz
    6: [6, 13],                    # Caña / Azúcar (precio eq. azúcar/caña industrial): Jalisco, Veracruz
    7: [1, 2, 6, 7, 10, 11, 12],   # Maíz Blanco: Sinaloa, Jalisco, Bajío, Texcoco, Toluca
    8: [6, 8, 9, 11],              # Aguacate Hass: Uruapan, Zamora, Cd. Guzmán, Edomex
}

phys_rows = []
for cid, d_list in COMM_DISTRICTS.items():
    base_basis = comm_map[cid][8]
    for did in d_list:
        freight = district_map[did][6]
        for ym in all_yms:
            if cid in (1, 2, 3, 4, 5, 6) and (cid, ym) in mp_lookup:
                ref = mp_lookup[(cid, ym)]
                local_basis = round(base_basis + np.random.normal(0, 6.5), 2)
                parity_mxn = (ref.fut_usd_ton + freight + local_basis) * ref.fx
                # Add modest regional spatial friction (+/- 3.5%)
                obs_mxn = round(max(1800.0, parity_mxn * np.random.uniform(0.965, 1.038)), 2)
            elif cid == 7 and ym in corn_lookup:  # Maíz Blanco = CBOT Yellow Corn + tortilla-grade white premium + freight
                ref = corn_lookup[ym]
                local_basis = round(58.0 + np.random.normal(0, 7.5), 2)
                parity_mxn = (ref.fut_usd_ton + freight + local_basis) * ref.fx
                obs_mxn = round(max(3800.0, parity_mxn * np.random.uniform(0.97, 1.05)), 2)
            else:  # Aguacate Hass export-anchored MXN/ton
                ref = corn_lookup.get(ym)
                fx = ref.fx if ref else 19.0
                month_num = int(ym.split("-")[1])
                seasonal = 1.14 if month_num in (1, 2, 5, 6) else 0.94  # Super Bowl & early summer peak
                local_basis = 0.0
                obs_mxn = round(1780.0 * fx * seasonal * np.random.uniform(0.93, 1.08), 2)
            phys_rows.append((cid, did, ym, local_basis, obs_mxn))

# Build 216 Production Units across 2021-2026 + Ledgers + Hedges
cycle_lookup = {(c[1], c[2], c[3]): c[0] for c in CYCLES}

# Agronomic yield & cost profiles: (yield_tec, yield_grav, yield_temp, plant_m, harv_m, season_pref)
AGRO_PROFILES = {
    1: (12.4, 10.2, 5.4, "05", "11", "Primavera-Verano"),  # Maíz Amarillo
    2: (7.2,  6.3,  3.1, "12", "05", "Otoño-Invierno"),    # Trigo
    3: (3.4,  2.8,  1.9, "06", "11", "Primavera-Verano"),  # Soya
    4: (2.6,  2.1,  1.4, "03", "12", "Perenne-Anual"),     # Café Arábica (oro eq. ton/ha)
    5: (1.85, 1.55, 1.10,"01", "11", "Perenne-Anual"),     # Bovino intensivo eq. ton peso vivo/ha
    6: (8.8,  7.6,  5.5, "01", "05", "Perenne-Anual"),     # Azúcar eq. recuperable ton/ha
    7: (11.8, 9.9,  4.8, "05", "11", "Primavera-Verano"),  # Maíz Blanco (OI en Sinaloa)
    8: (12.2, 10.4, 7.8, "01", "06", "Perenne-Anual"),     # Aguacate Hass
}

units_rows = []
ledger_rows = []
hedge_rows = []
uid = 1

phys_price_map = {(r[0], r[1], r[2]): r[4] for r in phys_rows}

for yr in range(2021, 2027):
    # Empirical annual macro drivers from real downloaded data!
    yr_macro = macro_df[macro_df.index.year == yr]
    avg_fx = float(yr_macro["usd_mxn"].mean())
    avg_ng = float(yr_macro["natgas_usd_mmbtu"].mean())
    avg_wti = float(yr_macro["wti_usd_bbl"].mean())

    # Pass-through multipliers relative to 2021 baseline (captures real 2022 Urea/NatGas spike!)
    ng_mult = np.clip(0.72 + 0.11 * avg_ng, 0.85, 1.68)
    diesel_mult = np.clip(0.75 + 0.004 * avg_wti, 0.88, 1.38)
    fx_mult = avg_fx / 19.50
    labor_infl = 1.0 + 0.075 * (yr - 2021)

    for cid, d_list in COMM_DISTRICTS.items():
        y_tec, y_grav, y_temp, pm, hm, base_season = AGRO_PROFILES[cid]
        for did in d_list[:4]:  # up to 4 representative DDRs per commodity per year -> ~200+ units
            # Winter irrigated grains (Otoño-Invierno: planted Nov yr-1, harvested May yr)
            if base_season == "Otoño-Invierno" or (cid == 7 and did in (1, 2, 3)):
                season = "Otoño-Invierno"
                reg = random.choice(["Riego Tecnificado", "Riego Gravedad"])
                p_date = f"{yr-1}-11-15"
                h_date = f"{yr}-05-18"
            elif base_season == "Perenne-Anual":
                season = "Perenne-Anual"
                reg = "Temporal" if did in (11, 13, 14) and random.random() < 0.45 else random.choice(["Riego Tecnificado", "Riego Gravedad"])
                p_date = f"{yr}-01-15"
                h_date = f"{yr}-{hm}-20"
            else:
                season = "Primavera-Verano"
                reg = "Temporal" if did in (7, 11, 12, 14) else random.choice(["Riego Tecnificado", "Riego Gravedad", "Temporal"])
                p_date = f"{yr}-{pm}-12"
                h_date = f"{yr}-{hm}-18"

            cy_key = (yr, season, reg)
            if cy_key not in cycle_lookup:
                continue
            cy_id_val = cycle_lookup[cy_key]

            if reg == "Riego Tecnificado":
                tier = "Alta Tecnología"
                base_y = y_tec
                area = round(random.uniform(22.0, 85.0), 1)
            elif reg == "Riego Gravedad":
                tier = "Media"
                base_y = y_grav
                area = round(random.uniform(12.0, 45.0), 1)
            else:
                tier = random.choice(["Media", "Tradicional"])
                base_y = y_temp
                area = round(random.uniform(4.5, 22.0), 1)

            harv_area = round(area * random.uniform(0.94, 1.00), 1)
            realized_y = round(base_y * random.uniform(0.86, 1.14), 2)
            ddr_short = district_map[did][1].split("-")[2]
            ucode = f"U{uid:03d}-{ddr_short}-C{cid}-{yr}"

            units_rows.append((
                uid, ucode, did, cid, cy_id_val, tier, area, harv_area, realized_y, p_date, h_date
            ))

            # Build unit cost ledger items anchored to real macro multipliers
            intensity = 1.0 if reg != "Temporal" else 0.64
            if cid == 8:  # Aguacate Hass
                items = [
                    (2, 18.0, 72.0 * fx_mult),
                    (3, 1.05, 11900.0 * ng_mult * fx_mult),
                    (4, 0.75, 15800.0 * ng_mult * fx_mult),
                    (5, 7.5,  4350.0 * fx_mult),
                    (7, 125.0, 350.0 * labor_infl),
                    (8, 3.2,  6950.0 * diesel_mult),
                    (9, 1.0,  4600.0),
                ]
            elif cid == 4:  # Café Arábica
                items = [
                    (2, 25.0, 72.0),
                    (3, 0.55, 11900.0 * ng_mult * fx_mult),
                    (4, 0.35, 15800.0 * ng_mult * fx_mult),
                    (5, 2.4,  4350.0 * fx_mult),
                    (7, 92.0, 350.0 * labor_infl),
                    (8, 1.4,  6950.0 * diesel_mult),
                    (9, 1.0,  2100.0),
                ]
            elif cid == 5:  # Bovino en Pie
                items = [
                    (10, 2.6 * intensity, 6850.0 * fx_mult),
                    (5,  1.8, 4350.0 * fx_mult),
                    (7,  36.0, 350.0 * labor_infl),
                    (8,  2.1, 6950.0 * diesel_mult),
                    (9,  1.0, 2800.0),
                ]
            else:  # Grains, Soy, Sugar
                items = [
                    (1, round(1.15 * intensity, 2), 4150.0 * fx_mult),
                    (3, round(0.46 * intensity, 2), 11900.0 * ng_mult * fx_mult),
                    (4, round(0.26 * intensity, 2), 15800.0 * ng_mult * fx_mult),
                    (5, round(1.15 * intensity, 2), 4350.0 * fx_mult),
                    (7, round(13.5 * intensity, 1), 350.0 * labor_infl),
                    (8, round(1.35 * intensity, 2), 6950.0 * diesel_mult),
                    (9, 1.0, 2350.0),
                ]
            if reg != "Temporal":
                items.append((6, 1.0, 5400.0 * diesel_mult))

            for inp_id, qty, ucost in items:
                ledger_rows.append((
                    uid, inp_id, round(float(qty), 2), round(float(ucost) * random.uniform(0.95, 1.05), 2), p_date
                ))

            # Producer derivatives hedging (~55% of commercial irrigated/medium units hedge 50%-85% of output!)
            harv_ym = h_date[:7]
            spot_harv = phys_price_map.get((cid, did, harv_ym))
            plant_ym = p_date[:7]
            spot_plant = phys_price_map.get((cid, did, plant_ym), spot_harv)

            if spot_harv and cid in (1, 2, 3, 4, 5, 6, 7) and reg != "Temporal" and random.random() < 0.68:
                total_tons = harv_area * realized_y
                cov_ratio = random.uniform(0.50, 0.85)  # strictly <= 100% (validated by trg_prevent_overhedging!)
                hedged_tons = round(total_tons * cov_ratio, 2)
                inst = random.choice(["Put Option", "Put Option", "Short Futures", "Forward Fisico"])
                strike = round(spot_plant * random.uniform(0.98, 1.06), 2)
                premium = round(strike * 0.036, 2) if inst == "Put Option" else 0.0
                hedge_rows.append((
                    uid, inst, p_date, h_date, hedged_tons, strike, spot_harv, premium
                ))

            uid += 1

with conn:
    conn.executemany(
        "INSERT INTO regional_physical_prices (commodity_id, district_id, year_month, local_basis_usd_ton, observed_farmgate_mxn_ton) VALUES (?, ?, ?, ?, ?);",
        phys_rows
    )
    conn.executemany(
        "INSERT INTO production_units VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);",
        units_rows
    )
    conn.executemany(
        "INSERT INTO unit_cost_ledgers (unit_id, input_id, quantity_per_ha, unit_cost_mxn, incurred_date) VALUES (?, ?, ?, ?, ?);",
        ledger_rows
    )
    conn.executemany(
        "INSERT INTO hedge_positions (unit_id, instrument_type, open_date, settle_date, hedged_tons, strike_or_entry_mxn_ton, settlement_mxn_ton, premium_cost_mxn_ton) VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
        hedge_rows
    )

# 5. Export clean data-only seed.sql (INSERT statements only, so schema.sql + seed.sql rebuilds offline)
print("[5/5] Exporting reproducible offline seed.sql...")
DATA_TABLES = [
    "states", "agricultural_districts", "commodities", "input_categories", "inputs",
    "production_cycles", "macro_daily", "futures_daily", "regional_physical_prices",
    "production_units", "unit_cost_ledgers", "hedge_positions"
]

with open(SEED_PATH, "w", encoding="utf-8") as sf:
    sf.write("-- AgroMetrics & Risk Engine MX — Reproducible Data Seed (2021–2026 Empirical Market + DDR Farm Data)\n")
    sf.write("PRAGMA foreign_keys = ON;\nBEGIN TRANSACTION;\n\n")
    for tbl in DATA_TABLES:
        cur = conn.execute(f'SELECT * FROM "{tbl}"')
        cols = [d[0] for d in cur.description]
        col_list = ", ".join(f'"{c}"' for c in cols)
        for row in cur:
            vals = []
            for v in row:
                if v is None:
                    vals.append("NULL")
                elif isinstance(v, (int, float)):
                    vals.append(str(v))
                else:
                    s_esc = str(v).replace("'", "''")
                    vals.append(f"'{s_esc}'")
            sf.write(f'INSERT INTO "{tbl}" ({col_list}) VALUES ({", ".join(vals)});\n')
        sf.write("\n")
    sf.write("COMMIT;\n")

print("\n=== DATABASE SUMMARY ===")
total_rows = 0
for tbl in DATA_TABLES + ["audit_price_alerts"]:
    c = conn.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()[0]
    total_rows += c
    print(f"  {tbl:28s}: {c:6,d} rows")
print(f"  {'TOTAL RELATIONAL TUPLES':28s}: {total_rows:6,d} rows")
conn.close()
