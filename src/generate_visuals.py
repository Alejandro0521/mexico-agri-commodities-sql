#!/usr/bin/env python3
"""
Generates high-resolution ER Diagram (docs/er_diagram.png) and 3 empirical
quantitative finance & agricultural economics charts (docs/charts/*.png)
directly from live SQL queries on agrometrics.db.
"""

import os
import sqlite3
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.patches as patches

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "agrometrics.db")
DOCS_DIR = os.path.join(BASE_DIR, "docs")
CHARTS_DIR = os.path.join(DOCS_DIR, "charts")
os.makedirs(CHARTS_DIR, exist_ok=True)

plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Arial", "Helvetica"]
plt.rcParams["axes.edgecolor"] = "#CBD5E1"
plt.rcParams["axes.linewidth"] = 0.8

conn = sqlite3.connect(DB_PATH)

# ============================================================================
# 1. HIGH-RES BCNF ENTITY-RELATIONSHIP DIAGRAM (docs/er_diagram.png)
# ============================================================================
fig, ax = plt.subplots(figsize=(16, 10), dpi=220)
ax.set_xlim(0, 100)
ax.set_ylim(0, 100)
ax.axis("off")
fig.patch.set_facecolor("#F8FAFC")

ax.text(
    50, 96.5,
    "AgroMetrics & Risk Engine MX — Relational BCNF Schema (13 Tables, 3 Triggers, 5 Views)",
    ha="center", va="center", fontsize=15, fontweight="bold", color="#0F172A"
)
ax.text(
    50, 93.3,
    "CS50 SQL Final Project · Gabriel Alejandro Basilio Almaraz (UACh – DICEA)",
    ha="center", va="center", fontsize=10.5, color="#475569"
)

boxes = {
    "states": (4, 73, 20, 14, "#1E3A8A", [
        "PK id", "UK iso_code", "UK name", "   macro_region"
    ]),
    "agricultural_districts": (4, 50, 22, 17, "#1E3A8A", [
        "PK id", "UK ddr_code", "FK state_id", "   name, altitude_masl",
        "   nearest_port_or_border", "   freight_usd_per_ton"
    ]),
    "production_cycles": (4, 27, 22, 16, "#0F766E", [
        "PK id", "UK (crop_year, season,", "    water_regime)", "   cycle_status (Cerrado/Abierto)"
    ]),
    "input_categories": (4, 6, 22, 14, "#0F766E", [
        "PK id", "UK name", "   cost_nature (Var/Fijo)", "   energy_linked (0/1)"
    ]),
    "commodities": (38, 71, 25, 17, "#7C2D12", [
        "PK id", "UK name_es / name_en", "UK futures_ticker", "   exchange, category",
        "   quote_to_usd_ton_factor", "   typical_basis_usd_ton"
    ]),
    "regional_physical_prices": (38, 49, 25, 16, "#7C2D12", [
        "PK id", "FK commodity_id", "FK district_id", "   year_month (UK)",
        "   local_basis_usd_ton", "   observed_farmgate_mxn_ton"
    ]),
    "production_units": (38, 24, 25, 19, "#0F766E", [
        "PK id", "UK unit_code", "FK district_id, commodity_id", "FK cycle_id",
        "   tech_tier, planted_area_ha", "   harvested_area_ha, yield_ton_ha",
        "   planting_date, harvest_date"
    ]),
    "inputs": (38, 4, 25, 15, "#0F766E", [
        "PK id", "FK category_id", "UK name, unit",
        "   base_cost_mxn", "   fx_pass_through"
    ]),
    "macro_daily": (73, 73, 23, 15, "#581C87", [
        "PK trade_date", "   usd_mxn (Spot FX)", "   wti_usd_bbl (CL=F)",
        "   natgas_usd_mmbtu (NG=F)"
    ]),
    "futures_daily": (73, 50, 23, 17, "#581C87", [
        "PK id", "FK commodity_id (UK)", "FK trade_date (UK)",
        "   open/high/low/close_quote", "   volume (9,004 real rows)"
    ]),
    "audit_price_alerts": (73, 30, 23, 15, "#991B1B", [
        "PK id [AUTO-TRIGGER]", "FK commodity_id", "   trade_date, daily_return_pct",
        "   alert_severity (>= |4.5%|)"
    ]),
    "hedge_positions": (73, 14, 23, 13, "#991B1B", [
        "PK id [<=100% TRIGGER]", "FK unit_id (CASCADE)",
        "   instrument_type, hedged_tons", "   strike, settle, premium"
    ]),
    "unit_cost_ledgers": (73, 0.5, 23, 11.5, "#0F766E", [
        "PK id [LOCK TRIGGER]", "FK unit_id, input_id",
        "   quantity_per_ha, unit_cost_mxn"
    ]),
}

centers = {}
for title, (x, y, w, h, hdr_color, fields) in boxes.items():
    rect = patches.FancyBboxPatch(
        (x, y), w, h, boxstyle="round,pad=0.3,rounding_size=0.8",
        linewidth=1.2, edgecolor=hdr_color, facecolor="#FFFFFF", zorder=3
    )
    ax.add_patch(rect)
    hdr = patches.FancyBboxPatch(
        (x, y + h - 3.3), w, 3.3, boxstyle="round,pad=0.3,rounding_size=0.6",
        linewidth=0, facecolor=hdr_color, zorder=4
    )
    ax.add_patch(hdr)
    ax.text(x + w / 2, y + h - 1.65, title, ha="center", va="center",
            fontsize=9.2, fontweight="bold", color="#FFFFFF", zorder=5)
    for i, fld in enumerate(fields):
        ax.text(x + 0.9, y + h - 5.2 - i * 2.0, fld, ha="left", va="center",
                fontsize=7.7, family="monospace", color="#1E293B", zorder=5)
    centers[title] = (x, y, w, h)

edges = [
    ("states", "agricultural_districts"),
    ("agricultural_districts", "regional_physical_prices"),
    ("agricultural_districts", "production_units"),
    ("commodities", "regional_physical_prices"),
    ("commodities", "production_units"),
    ("commodities", "futures_daily"),
    ("commodities", "audit_price_alerts"),
    ("macro_daily", "futures_daily"),
    ("production_cycles", "production_units"),
    ("input_categories", "inputs"),
    ("inputs", "unit_cost_ledgers"),
    ("production_units", "unit_cost_ledgers"),
    ("production_units", "hedge_positions"),
]

for src, dst in edges:
    x1, y1, w1, h1 = centers[src]
    x2, y2, w2, h2 = centers[dst]
    sx, sy = x1 + w1 / 2, y1 + h1 / 2
    dx, dy = x2 + w2 / 2, y2 + h2 / 2
    ax.annotate(
        "", xy=(dx, dy), xytext=(sx, sy),
        arrowprops=dict(arrowstyle="-|>", color="#64748B", lw=1.25, shrinkA=28, shrinkB=28, connectionstyle="arc3,rad=0.06"),
        zorder=2
    )

plt.tight_layout()
plt.savefig(os.path.join(DOCS_DIR, "er_diagram.png"), dpi=220, facecolor=fig.get_facecolor())
plt.close()

# ============================================================================
# 2. CHART 1: 6-YEAR EMPIRICAL IMPORT PARITY (MXN/TON) & NATGAS FEEDSTOCK SHOCK
# ============================================================================
df_par = pd.read_sql_query("""
    SELECT trade_date, ticker, import_parity_mxn_ton, natgas_usd_mmbtu, usd_mxn
    FROM v_futures_parity_benchmark
    WHERE ticker IN ('ZC=F', 'ZW=F', 'ZS=F')
    ORDER BY trade_date;
""", conn)
df_par["trade_date"] = pd.to_datetime(df_par["trade_date"])

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 7.2), dpi=200, sharex=True, gridspec_kw={"height_ratios": [2.1, 1]})
fig.patch.set_facecolor("#FFFFFF")

palette = {"ZC=F": "#D97706", "ZW=F": "#1D4ED8", "ZS=F": "#059669"}
labels = {
    "ZC=F": "Maíz Amarillo (CBOT ZC=F → Paridad MXN/ton)",
    "ZW=F": "Trigo Panificable (CBOT ZW=F → Paridad MXN/ton)",
    "ZS=F": "Soya (CBOT ZS=F → Paridad MXN/ton)",
}
for tkr in ["ZS=F", "ZW=F", "ZC=F"]:
    sub = df_par[df_par["ticker"] == tkr]
    ax1.plot(sub["trade_date"], sub["import_parity_mxn_ton"], lw=1.45, color=palette[tkr], label=labels[tkr])

ax1.set_title("Paridad de Importación en México (2021–2026: 1,500+ Sesiones Reales CME/CBOT × USD/MXN)",
              fontsize=12.5, fontweight="bold", color="#0F172A", pad=10)
ax1.set_ylabel("Precio de Indiferencia (MXN / Tonelada Métrica)", fontsize=10, fontweight="bold", color="#1E293B")
ax1.grid(True, linestyle="--", alpha=0.35)
ax1.legend(loc="upper right", frameon=True, fontsize=9)

macro_sub = df_par[df_par["ticker"] == "ZC=F"]
ax2.plot(macro_sub["trade_date"], macro_sub["natgas_usd_mmbtu"], color="#DC2626", lw=1.35, label="Gas Natural Henry Hub (USD/MMBtu — Insumo Urea)")
ax2.set_ylabel("Gas Natural (USD/MMBtu)", fontsize=9.5, fontweight="bold", color="#DC2626")
ax2.grid(True, linestyle="--", alpha=0.35)
ax2_r = ax2.twinx()
ax2_r.plot(macro_sub["trade_date"], macro_sub["usd_mxn"], color="#334155", lw=1.2, alpha=0.8, label="Tipo de Cambio Spot USD/MXN")
ax2_r.set_ylabel("USD / MXN", fontsize=9.5, fontweight="bold", color="#334155")

lines1, l1 = ax2.get_legend_handles_labels()
lines2, l2 = ax2_r.get_legend_handles_labels()
ax2.legend(lines1 + lines2, l1 + l2, loc="upper right", fontsize=8.5)

plt.tight_layout()
plt.savefig(os.path.join(CHARTS_DIR, "01_import_parity_and_macro_2021_2026.png"), dpi=200)
plt.close()

# ============================================================================
# 3. CHART 2: EMPIRICAL ANNUALIZED VOLATILITY & HISTORICAL VaR (95% / 99%)
# ============================================================================
df_var = pd.read_sql_query("""
    WITH ranked_returns AS (
        SELECT commodity, ticker, daily_return_pct,
               ROW_NUMBER() OVER (PARTITION BY commodity ORDER BY daily_return_pct ASC) AS rn_asc,
               COUNT(*) OVER (PARTITION BY commodity) AS n_obs
        FROM v_futures_parity_benchmark WHERE daily_return_pct IS NOT NULL
    ),
    moments AS (
        SELECT commodity, ticker,
               ROUND(SQRT(AVG(daily_return_pct*daily_return_pct) - AVG(daily_return_pct)*AVG(daily_return_pct))*SQRT(252.0), 2) AS vol_ann
        FROM ranked_returns GROUP BY commodity, ticker
    )
    SELECT m.commodity, m.ticker, m.vol_ann,
           ROUND(MAX(CASE WHEN r.rn_asc = CAST(r.n_obs * 0.05 AS INTEGER) THEN ABS(r.daily_return_pct) END), 2) AS var95,
           ROUND(MAX(CASE WHEN r.rn_asc = CAST(r.n_obs * 0.01 AS INTEGER) THEN ABS(r.daily_return_pct) END), 2) AS var99
    FROM moments m JOIN ranked_returns r ON m.commodity = r.commodity
    GROUP BY m.commodity, m.ticker ORDER BY m.vol_ann ASC;
""", conn)

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 5.2), dpi=200)
fig.patch.set_facecolor("#FFFFFF")
y_pos = np.arange(len(df_var))
names = [f"{r.commodity} ({r.ticker})" for r in df_var.itertuples()]

bars = ax1.barh(y_pos, df_var["vol_ann"], color="#1E3A8A", height=0.58)
ax1.set_yticks(y_pos)
ax1.set_yticklabels(names, fontsize=9.5, fontweight="bold")
ax1.set_xlabel("Volatilidad Anualizada (%)", fontsize=10, fontweight="bold")
ax1.set_title("Volatilidad Anualizada Empírica (2021–2026)", fontsize=11.5, fontweight="bold")
ax1.grid(True, axis="x", linestyle="--", alpha=0.35)
for b in bars:
    ax1.text(b.get_width() + 0.5, b.get_y() + b.get_height()/2, f"{b.get_width():.1f}%", va="center", fontsize=8.8)
ax1.set_xlim(0, df_var["vol_ann"].max() * 1.18)

h = 0.34
ax2.barh(y_pos - h/2, df_var["var95"], height=h, color="#F59E0B", label="VaR Histórico 95% (Pérdida diaria %)")
ax2.barh(y_pos + h/2, df_var["var99"], height=h, color="#B91C1C", label="VaR Histórico 99% (Cola extrema %)")
ax2.set_yticks(y_pos)
ax2.set_yticklabels(names, fontsize=9.5)
ax2.set_xlabel("Pérdida Máxima Diaria Esperada (%)", fontsize=10, fontweight="bold")
ax2.set_title("Value-at-Risk (VaR) No Paramétrico en Futuros Agrícolas", fontsize=11.5, fontweight="bold")
ax2.grid(True, axis="x", linestyle="--", alpha=0.35)
ax2.legend(loc="lower right", fontsize=8.5)

plt.tight_layout()
plt.savefig(os.path.join(CHARTS_DIR, "02_empirical_volatility_and_var.png"), dpi=200)
plt.close()

# ============================================================================
# 4. CHART 3: UNHEDGED VS HEDGED MARGINS UNDER MACRO FERTILIZER/FX STRESS TEST
# ============================================================================
df_st = pd.read_sql_query("""
    WITH shock AS (
        SELECT l.unit_id,
               SUM(CASE WHEN ic.energy_linked = 1 THEN (l.quantity_per_ha * l.unit_cost_mxn) * 0.30
                        ELSE (l.quantity_per_ha * l.unit_cost_mxn) * (i.fx_pass_through * 0.12) END) AS c_shock
        FROM unit_cost_ledgers l
        JOIN inputs i ON l.input_id = i.id
        JOIN input_categories ic ON i.category_id = ic.id
        GROUP BY l.unit_id
    )
    SELECT p.commodity,
           ROUND(AVG(p.unhedged_margin_ha_mxn) / 1000.0, 2) AS base_k,
           ROUND(AVG((p.spot_revenue_ha_mxn * 0.88) - (p.total_cost_ha_mxn + s.c_shock)) / 1000.0, 2) AS stress_unhedged_k,
           ROUND(AVG(((p.spot_revenue_ha_mxn * 0.88) - (p.total_cost_ha_mxn + s.c_shock))
                 + p.hedge_pnl_ha_mxn
                 + (CASE WHEN p.hedge_coverage_pct > 0 THEN (p.spot_revenue_ha_mxn * 0.12 * (p.hedge_coverage_pct / 100.0)) ELSE 0 END)) / 1000.0, 2) AS stress_hedged_k
    FROM v_unit_profitability_and_risk p
    JOIN shock s ON p.unit_id = s.unit_id
    WHERE p.commodity IN ('Maíz Blanco', 'Maíz Amarillo', 'Trigo Panificable', 'Soya', 'Azúcar / Caña', 'Bovino en Pie')
      AND p.water_regime != 'Temporal'
    GROUP BY p.commodity
    ORDER BY base_k DESC;
""", conn)

fig, ax = plt.subplots(figsize=(11.5, 5.4), dpi=200)
fig.patch.set_facecolor("#FFFFFF")
x = np.arange(len(df_st))
w = 0.26

ax.bar(x - w, df_st["base_k"], width=w, color="#0F766E", label="Margen Base (Miles MXN/ha)")
ax.bar(x, df_st["stress_unhedged_k"], width=w, color="#DC2626", label="Estrés SIN Cobertura (+30% Energía/Urea, -12% Precio)")
ax.bar(x + w, df_st["stress_hedged_k"], width=w, color="#1D4ED8", label="Estrés CON Cobertura Derivados (Put / Futuros)")

ax.axhline(0, color="#0F172A", lw=1.0)
ax.set_xticks(x)
ax.set_xticklabels(df_st["commodity"], fontsize=9.8, fontweight="bold")
ax.set_ylabel("Margen Neto por Hectárea (Miles de MXN / ha)", fontsize=10, fontweight="bold")
ax.set_title("Efectividad de Coberturas Financieras ante Choque Macroeconómico en Unidades de Riego",
             fontsize=12, fontweight="bold", pad=10)
ax.grid(True, axis="y", linestyle="--", alpha=0.35)
ax.legend(loc="upper right", fontsize=9)

plt.tight_layout()
plt.savefig(os.path.join(CHARTS_DIR, "03_hedging_macro_stress_test.png"), dpi=200)
plt.close()

conn.close()
print("SUCCESS: Generated docs/er_diagram.png and 3 empirical charts in docs/charts/")
