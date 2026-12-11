# Ready103 production evidence

Read-only check on 2026-12-10T21:30:53+00:00 (2026-12-11T01:00:53+03:30 Tehran). Running build `v12-ready103-intraday-reversal`, process started 2026-12-06T10:48:23.614290+00:00. Entrypoint `low_tf_wsgi:application`. No provider requests were made. The SQL uses a consistent SQLite `mode=ro` transaction against the active container.

## Requested market, spot data, exact frames

| Frame | Latest decision Tehran | Candle close Tehran | Latest blocker | Retained rows / unique bars | Possible closed-bar slots | Technical pass / admitted | Separate Forward stale rows | First receipt lag median / p90 in seconds |
|---|---|---|---|---:|---:|---:|---:|---:|
| 1m | 00:58:58 | 00:58:00 | early_level_not_reached | 1925 / 1925 | 6402 | 0 / 0 | 1393 | 47.4 / 57.6 |
| 5m | 00:42:14 | 00:40:00 | early_level_not_reached | 223 / 223 | 1281 | 0 / 0 | 19 | 173.7 / 278.2 |
| 15m | 00:30:40 | 00:30:00 | early_level_not_reached | 244 / 244 | 427 | 0 / 0 | 2 | 454.8 / 794.4 |
| 30m | 00:49:03 | 00:30:00 | ranging_market | 183 / 182 | 214 | 0 / 0 | 3 | 677.9 / 1472.5 |

The last snapshot per frame and durable observations count distinct things. The receiver freezes the first exact, archived, source-bound evidence per cohort and candle, rather than all scheduler executions. Possible closed bars are a calendar denominator for a continuously traded market, not a count of received candles. The lag is end-to-end from candle close to first retained observation and cannot be split retrospectively into queue time, feed load, inference, AI review and publication. Reused publication and totals of all scheduling attempts cannot be inferred. The separate Forward journal is subject to cohort timing and can repeat a candle across cohorts. Its expiration label `ai_decision_stale` comes from the candle deadline guard, which can run even when AI has not been reached.

Every retained gate record on these four ETH frames shows `technical=REJECT`, with the model, news, agent and final-selection gates `NOT_REACHED`. The two most common reasons respectively by 1/5/15/30 were `early_level_not_reached` (884/102/116/72) and `higher_timeframes_not_aligned` (368/55/51/51). No formal or shadow signal was recorded for these exact four pairs during the build.

| Frame | Actual spot venue in retained records | Separate advisory agent claims |
|---|---|---|
| 1m | BINANCE 11, BYBIT 52, KUCOIN 1862 | 0 retained claims |
| 5m | OKX 23, KUCOIN 187, BYBIT 13 | 1 automatic/completed, 8 dispatches |
| 15m | BINANCE 2, KUCOIN 240, BYBIT 2 | 1 automatic/error, 1 dispatches |
| 30m | BINANCE 6, KUCOIN 175, BYBIT 2 | 1 automatic/error, 2 dispatches |

Each of the four pairs had one currently eligible pinned watcher. Catalog scanning and the deadline scheduler were enabled. The catalog observation rows include 17 markets on each frame and at sample time 13/15/17/16 entries for 1/5/15/30 respectively were past their recorded due time. Those counters show backlog at the snapshot time, with no causal allocation to a particular processing stage. Admin AI opt-in was active. Applicable counters were 16 used against the 40 user and 100 central daily base caps, with the separate agent and independent scopes at 13 and 2. `ai_decision_audit` did not exist in the active app database. The retained provider health events across markets show 91 successes and one `provider_connection_failed`; these are generic transport records and provide no official-entry attempt counts. The advisory claims above are separate from the final official selector.

## All-market shadow rows, first-party database

From the image start, 39 `server_shadow` rows and zero `server_native` rows were persisted. There were 31 simulated fills, with 23 filled closures. The latter consist of 16 STOPPED (12 before TP1, 4 after TP1), 6 TIME_EXIT and 1 TARGET_COMPLETE. One setup was INVALIDATED before entry. Seven remained PENDING_ENTRY and none of these seven was past its recorded deadline at this sample. There were no nonexact or ambiguous flags among these 39 rows at the sample. This sample excludes manually recorded outcomes and contains no exchange fill confirmation.

A separate read used the running image's pure `performance.qualify_closed_outcome` function with the stored execution protocol, actual simulated fill, and configured cost. Of the 23 eligible closures, 7 had positive net R and 16 negative net R, including 2 positive and 2 negative outcomes among the 4 stops after TP1. Across 31 fills with computable net-to-TP1 geometry, zero had net TP1 reward-to-risk under 0.25R and the observed minimum was 0.4087R. The 104.9 example is code reproduction evidence. No past-deadline PENDING_ENTRY row was found in the complete historical table at the extra sample.

The retained supervisor table across markets contains 16 technical passes on the build interval, all on other ETH frames (60m, 120m, 240m, 480m, 960m, 1D) and all blocked by `ai_quality_target_unproven` before the final AI selection. The table depends on accepted observer contexts and is not the full catalog audit. This does not substitute other frames for 1m, 5m, 15m, or 30m.

## Reproduction

The companion audit script runs as a Python stdin script inside the original application container and opens the database with `mode=ro` and `PRAGMA query_only=ON`. The anonymized receipt supplies raw grouped reasons and scopes. Source hashes and the commit binding are verified separately.
