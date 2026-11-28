# PREREG_ZOO — single-feature "feature zoo" search, family-wise controlled

Written 2026-11-28 BEFORE any code runs on real data. Never edited afterwards.
Prior history: ~18 rules already tested (momentum, VWAP, scalping, overnight long variants, NQ/ES rel-value): no edge.

## Data / sessions
- `data\NQ_1m.csv` (primary), `data\ES_1m.csv` (replication). Loaded with `harness.load_1m` (America/New_York).
- Valid session = weekday whose first RTH bar is 09:30 and last is 15:59 (same filter as `overnight_test.py`). Half days are not valid sessions.
- Exchange calendar ("trading days") = weekdays with ANY bar between 09:30 and 15:59 ET in the NQ file (includes half days). A weekday with no RTH bars = market holiday.
- Per valid session k: open (09:30 bar open), close (15:59 bar close), high/low (RTH), RTH volume, iid_o / iid_c (instrument_id of first/last RTH bar).
- Roll day = valid session whose iid_c differs from the previous valid session's iid_c.
- FOMC flag: SKIPPED (no verifiable FOMC date file in the project).

## Targets (one trade per day, 1 contract, fixed times; entry date = t)
| id | entry | exit | decision info |
|---|---|---|---|
| ON | 15:59 close of t | 09:30 open of next valid session | session t complete |
| ID | 09:30 open of t | 15:59 close of t | sessions up to t-1, plus gap of t |
| CC1 | 15:59 close of t | 15:59 close of next valid session | session t complete |
| CC5 | 15:59 close of t | 15:59 close of 5th next valid session | session t complete |

A trade is valid only if: entry date t is not a roll day, and the instrument_id at the entry bar equals the instrument_id at the exit bar (for CC5 also equal on every intermediate session close). Otherwise no trade (skipped).
P&L ($) = direction x (exit - entry) x point value - $19. NQ $20/pt, ES $50/pt.
CC5 trades overlap (new 5-day trade each day); that is handled by the HAC t (below) and by the permutation inference.

## Feature "reference session" k
For ON/CC1/CC5: k = t (the session just completed at decision time). For ID: k = the valid session before t.
Calendar and decoy features always use the entry date t.

## Terciles (no lookahead)
For a feature value x_k, cut-points = 1/3 and 2/3 quantiles of the previous 252 valid sessions' values x_{k-252..k-1} (min 200 non-missing, else missing -> no trade). Bin T1 = x < q1/3, T2 = q1/3 <= x < q2/3, T3 = x >= q2/3.

## Features and bins (80 bins total)
Calendar (30 bins)
1. DOW: Mon..Fri of t (5)
2. TOM: t is the last trading day of its month or among the first 3 trading days of its month: IN / OUT (2)
3. WOM: week of month = (day_of_month-1)//7 + 1 -> 1..5 (5)
4. OPEX: week (Mon-Fri) containing the 3rd Friday of the month: QOPEX (Mar/Jun/Sep/Dec), MOPEX (other months), NONE (3)
5. HOL: PRE (next weekday after t is a market holiday), POST (previous weekday before t is a market holiday), NONE (3) [if both, PRE]
6. MOY: month of t (12)

Price / vol state (28 bins), computed at session k
7. RET_SIGN: r_k = close_k/close_{k-1} - 1 (missing if k is a roll day): UP (r>0) / DOWN (r<=0) (2)
8. RET_T: tercile of r_k (3)
9. RANGE_T: tercile of (high_k-low_k)/close_k (3)
10. GAP_T: tercile of gap = open_t/close_{prev valid session} - 1, using t's gap for ALL targets (known at 09:30 of t); missing if contracts differ (3)
11. RV20_T: tercile of std (ddof=1) of the last 20 roll-free close-to-close log returns ending at k (3)
12. D20_T, 13. D50_T, 14. D200_T: tercile of C_k/SMA_n(C)_k - 1, C = roll-adjusted continuous close (cumulative log returns with roll-day return set to 0, exponentiated) (3 each = 9)
15. CLOSEPOS: (close_k-low_k)/(high_k-low_k), fixed bins LOW [0,1/3), MID [1/3,2/3), HIGH [2/3,1] (3)
16. SPREAD: r_k(ES) - r_k(NQ) > 0 -> POS, <= 0 -> NEG; missing if either is missing (2)

Flow proxies (9 bins), session k
17. VOLR_T: tercile of RTH volume_k / mean(RTH volume_{k-20..k-1}) (3)
18. LASTHR_T: tercile of volume(15:00-15:59)/RTH volume (3)
19. FIRSTHR_T: tercile of (max high - min low over 09:30-10:29)/(RTH high-low) (3)

DECOYS (13 bins), date t
20. MOON: lunar age = (JD_noonUTC(t) - 2451550.1) mod 29.530588853; quartile = floor(age/29.530588853*4) -> Q0..Q3 (4)
21. DOM_PAR: day of month odd / even (2)
22. DOY_PAR: day of year odd / even (2)
23. DIGSUM: sum of digits of YYYYMMDD mod 3 -> 0/1/2 (3)
24. COIN: numpy default_rng(20261128).integers(0,2) drawn once over every calendar date 2010-01-01..2027-12-31 in order; coin of t (2)

## Rule grammar and N
Conditional rule = target (4) x direction (LONG/SHORT, 2) x one feature bin (80) -> trade on day t only if label(t) == bin. No combinations.
Nulls: ALWAYS_LONG per target (4). Reported, used as benchmark in Step 4; NOT part of the permutation family (a constant label cannot be permuted).
**N = 4 x 2 x 80 + 4 = 644** (640 conditional rules, of which 104 are decoy rules, + 4 nulls).
Same grammar on ES for replication: ES's own price/flow features with identical definitions; calendar/decoy identical; SPREAD identical.

## Statistics
Per rule, net per-trade x_i, n trades. t = mean / se with
se^2 = n/(n-1) * (1/n^2) * [g0 + 2*sum_{l=1..L}(1-l/(L+1)) g_l], where e_t = 1{trade on t}(x_t - mean) on the daily calendar of valid sessions, g_l = sum_t e_t e_{t-l}.
L = 0 for ON, ID, CC1 (plain t); L = 4 for CC5 (Newey-West for 5-day overlap).
Sharpe = mean/sd of the daily P&L series (zeros on no-trade days) x sqrt(252). Max DD on cumulative daily P&L. Net by calendar year.
Eligibility: n >= 150 in-sample. Ineligible rules are reported and excluded from the family.

## Split
IN-SAMPLE: entry dates 2015-01-01 .. 2023-11-30. HOLD-OUT: entry dates 2023-12-01 .. end of data. (Features may use history before the split; the trailing windows roll forward with no refitting.) Hold-out P&L is not computed until Step 4, and is computed exactly once.

## Family-wise test (in-sample, NQ)
- B = 2000 permutations, numpy default_rng(7).
- Each permutation: split the in-sample valid-session sequence into consecutive 20-session blocks (last block may be shorter), shuffle block order, and move the WHOLE feature-label row of each date with it (all features jointly); targets/validity stay on their dates. Recompute t for all eligible conditional rules.
- Family p_i = (1 + #{b : max_j |t_j^b| >= |t_i|}) / (B+1).
- Marginal p_i = (1 + #{b : |t_i^b| >= |t_i|}) / (B+1). BH-FDR q-values on the marginal p over all eligible rules.
- Survivor = family p < 0.05.

## Decoy validity check (procedure INVALID -> STOP if either)
- Any decoy rule has family p < 0.05, OR
- Fraction of eligible decoy rules with marginal p < 0.05 exceeds 10% (5% nominal; ~10% allows for LONG/SHORT mirror pairs = ~52 effective tests).
Also report the decoys' ranks by |t| among all eligible rules, and the overall fraction with marginal p < 0.05.

## Step 3 — ES replication (survivors only)
Same rule (target, direction, feature bin) on ES, same in-sample dates, ES's own features. Pass: net > 0 AND t > 2.

## Step 4 — Hold-out (only ES-replicated survivors), NQ, run once
Pass ALL: net > 0 after costs; t > 2; same sign as in-sample (implied); and beats the matching null: with mu0 = per-trade mean net of ALWAYS-<same direction> for the same target over the hold-out, the t-stat (same formula/L) of (x_i - mu0) over the rule's hold-out trades > 2.
No retesting, tuning or flipping after the hold-out is seen.

## Output
results_zoo.txt (all numbers), RESULTS_ZOO.md (N, decoy behavior, survivors per stage, one honest paragraph). If nothing survives: "no edge", stop.
