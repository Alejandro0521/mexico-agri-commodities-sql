# Empirical Query Optimization & Indexing Benchmarks

Evaluated on `agrometrics.db` (**14,269 relational tuples**, SQLite 3.55.0) over **400 iterations** per query.

| Workload | Plan (With Covering Index) | Plan (Without Index) | Indexed Time (ms) | Unindexed Time (ms) | Speedup |
| :--- | :--- | :--- | ---: | ---: | ---: |
| Parity Lookup & Range Aggregation (`futures_daily`) | `SEARCH futures_daily USING COVERING INDEX idx_futures_commodity_date_close (commodity_id=? AND trade_date>? AND trade_date<?)` | `SEARCH futures_daily USING INDEX sqlite_autoindex_futures_daily_1 (commodity_id=? AND trade_date>? AND trade_date<?)` | 19.79 | 63.85 | **3.23x** |
| Unit Cost Ledger Aggregation (`unit_cost_ledgers`) | `SEARCH unit_cost_ledgers USING COVERING INDEX idx_ledgers_unit_covering (unit_id>? AND unit_id<?)` | `SCAN unit_cost_ledgers / USE TEMP B-TREE FOR GROUP BY` | 24.35 | 45.82 | **1.88x** |
| Regional Farm-Gate Join (`regional_physical_prices`) | `SEARCH regional_physical_prices USING COVERING INDEX idx_physical_prices_lookup (commodity_id=? AND district_id=? AND year_month>?)` | `SEARCH regional_physical_prices USING INDEX sqlite_autoindex_regional_physical_prices_1 (commodity_id=? AND district_id=? AND year_month>?)` | 4.40 | 4.61 | **1.05x** |
