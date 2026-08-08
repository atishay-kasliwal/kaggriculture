# V6 Money And Price Sheet

This is only a basic money/pricing sheet.

For the next improvement hypothesis, see `research/v7_day_by_day_plan.md`.

It shows:

- How much money v6 had each day.
- What fixed-price things are available to buy.
- What v6 bought and sold in the smoke test.
- Basic buying power from that day's starting cash.

Smoke test used: `submission.py` vs `pass`, seed `20260807`.

## Fixed Prices

### Seeds

| Seed | Price |
|---|---:|
| WHEAT seed | $10 |
| CARROT seed | $20 |
| TOMATO seed | $50 |
| STRAWBERRY seed | $100 |
| MELON seed | $80 |

### Animals

| Animal | Price | Needs |
|---|---:|---|
| GOOSE | $300 | COOP |
| COW | $400 | PASTURE |
| SHEEP | $500 | PASTURE |

### Land

| Land buy | Price | Result |
|---|---:|---|
| 1st extra land | $1,000 | Unlocks 2nd quadrant |
| 2nd extra land | $2,000 | Unlocks 3rd quadrant |
| 3rd extra land | $4,000 | Unlocks 4th quadrant |
| All extra land total | $7,000 | Full map unlocked |

### Workers

Worker cost resets each day. Total package costs:

| Hired workers in one day | Total cost |
|---:|---:|
| 1 | $1 |
| 2 | $2 |
| 3 | $4 |
| 4 | $7 |
| 5 | $12 |
| 6 | $20 |
| 7 | $33 |
| 8 | $54 |
| 9 | $88 |
| 10 | $143 |
| 11 | $232 |

## Day-By-Day Money And Buys

| Day | Start money | End money | Land at start | V6 bought | V6 sold | Simple buying power at start |
|---:|---:|---:|---:|---|---|---|
| 0 | $3,000 | $988 | 1 | MELON seed:25, worker:5 | - | wheat seed x300; melon seed x37; 5 workers yes; 11 workers yes; next land $1,000: yes |
| 1 | $988 | $976 | 1 | worker:5 | - | wheat seed x98; melon seed x12; 5 workers yes; 11 workers yes; next land $1,000: no |
| 2 | $976 | $964 | 1 | worker:5 | - | wheat seed x97; melon seed x12; 5 workers yes; 11 workers yes; next land $1,000: no |
| 3 | $964 | $952 | 1 | worker:5 | - | wheat seed x96; melon seed x12; 5 workers yes; 11 workers yes; next land $1,000: no |
| 4 | $952 | $940 | 1 | worker:5 | - | wheat seed x95; melon seed x11; 5 workers yes; 11 workers yes; next land $1,000: no |
| 5 | $940 | $928 | 1 | worker:5 | - | wheat seed x94; melon seed x11; 5 workers yes; 11 workers yes; next land $1,000: no |
| 6 | $928 | $916 | 1 | worker:5 | - | wheat seed x92; melon seed x11; 5 workers yes; 11 workers yes; next land $1,000: no |
| 7 | $916 | $904 | 1 | worker:5 | - | wheat seed x91; melon seed x11; 5 workers yes; 11 workers yes; next land $1,000: no |
| 8 | $904 | $892 | 1 | worker:5 | - | wheat seed x90; melon seed x11; 5 workers yes; 11 workers yes; next land $1,000: no |
| 9 | $892 | $880 | 1 | worker:5 | - | wheat seed x89; melon seed x11; 5 workers yes; 11 workers yes; next land $1,000: no |
| 10 | $880 | $5,241 | 1 | WHEAT seed:86, land:3, worker:11 | MELON:48 | wheat seed x88; melon seed x11; 5 workers yes; 11 workers yes; next land $1,000: no |
| 11 | $6,689 | $14,597 | 4 | WHEAT seed:10, worker:11 | MELON:42 | wheat seed x668; melon seed x83; 5 workers yes; 11 workers yes; all land owned |
| 12 | $14,597 | $19,224 | 4 | WHEAT seed:10, worker:11 | MELON:24, WHEAT:6 | wheat seed x1459; melon seed x182; 5 workers yes; 11 workers yes; all land owned |
| 13 | $19,364 | $20,891 | 4 | WHEAT seed:19, worker:11 | MELON:6, WHEAT:27 | wheat seed x1936; melon seed x242; 5 workers yes; 11 workers yes; all land owned |
| 14 | $20,957 | $22,120 | 4 | WHEAT seed:17, worker:11 | WHEAT:44 | wheat seed x2095; melon seed x261; 5 workers yes; 11 workers yes; all land owned |
| 15 | $22,231 | $23,275 | 4 | WHEAT seed:12, worker:11 | WHEAT:41 | wheat seed x2223; melon seed x277; 5 workers yes; 11 workers yes; all land owned |
| 16 | $23,337 | $23,488 | 4 | WHEAT seed:18, worker:11 | WHEAT:17 | wheat seed x2333; melon seed x291; 5 workers yes; 11 workers yes; all land owned |
| 17 | $23,562 | $24,051 | 4 | WHEAT seed:20, worker:11 | WHEAT:27 | wheat seed x2356; melon seed x294; 5 workers yes; 11 workers yes; all land owned |
| 18 | $24,125 | $25,061 | 4 | WHEAT seed:12, worker:11 | WHEAT:37 | wheat seed x2412; melon seed x301; 5 workers yes; 11 workers yes; all land owned |
| 19 | $25,051 | $25,901 | 4 | WHEAT seed:16, worker:11 | WHEAT:34 | wheat seed x2505; melon seed x313; 5 workers yes; 11 workers yes; all land owned |
| 20 | $25,963 | $26,834 | 4 | WHEAT seed:13, worker:11 | WHEAT:36 | wheat seed x2596; melon seed x324; 5 workers yes; 11 workers yes; all land owned |
| 21 | $26,896 | $27,572 | 4 | WHEAT seed:15, worker:11 | WHEAT:31 | wheat seed x2689; melon seed x336; 5 workers yes; 11 workers yes; all land owned |
| 22 | $27,552 | $28,242 | 4 | WHEAT seed:19, worker:11 | WHEAT:30 | wheat seed x2755; melon seed x344; 5 workers yes; 11 workers yes; all land owned |
| 23 | $28,376 | $29,010 | 4 | WHEAT seed:15, worker:11 | WHEAT:32 | wheat seed x2837; melon seed x354; 5 workers yes; 11 workers yes; all land owned |
| 24 | $29,010 | $29,610 | 4 | WHEAT seed:15, worker:11 | WHEAT:27 | wheat seed x2901; melon seed x362; 5 workers yes; 11 workers yes; all land owned |
| 25 | $29,674 | $30,417 | 4 | WHEAT seed:14, worker:11 | WHEAT:32 | wheat seed x2967; melon seed x370; 5 workers yes; 11 workers yes; all land owned |
| 26 | $30,528 | $31,725 | 4 | WHEAT seed:16, worker:11 | WHEAT:46 | wheat seed x3052; melon seed x381; 5 workers yes; 11 workers yes; all land owned |
| 27 | $31,816 | $32,467 | 4 | WHEAT seed:16, worker:11 | WHEAT:31 | wheat seed x3181; melon seed x397; 5 workers yes; 11 workers yes; all land owned |
| 28 | $32,467 | $33,027 | 4 | worker:11 | WHEAT:21 | wheat seed x3246; melon seed x405; 5 workers yes; 11 workers yes; all land owned |
| 29 | $33,252 | $34,074 | 4 | worker:11 | WHEAT:34 | wheat seed x3325; melon seed x415; 5 workers yes; 11 workers yes; all land owned |

## Optimal Check Tab

Read this section as: forget version names and ask, "Have we proven this is the best possible thing to do on this day?"

Answer rule:

- `Yes` means mathematically proven or exhaustively tested enough to trust.
- `No` means not proven optimal yet. It may still be good, but we need to test alternatives.

Right now, no full day is proven globally optimal.

| Day | Current agent action | Optimal? | Why not proven optimal yet | Next option to test |
|---:|---|---|---|---|
| 0 | Buy 25 melon seeds, hire 5 workers | No | We have not compared all openings from $3,000: land-first, animals, wheat, melon, mixed. | Exhaustive day-0 opener search. |
| 1 | Hire 5, finish 25 melons | No | We do not know if buying extra seeds, fewer workers, or early land setup is better. | Test 4/5/6 workers and 23/24/25 melon caps. |
| 2 | Hire 5, water melons | No | Maintenance looks logical, but worker count might be too high or low. | Test 4 vs 5 vs 6 workers during melon maintenance. |
| 3 | Hire 5, water melons | No | Same issue: not proven that all 5 hires are worth the daily cost. | Worker-count sweep. |
| 4 | Hire 5, water melons | No | Could maybe reduce workers if routing is efficient enough. | Worker routing and hire sweep. |
| 5 | Hire 5, water melons | No | We have not tested whether adding a small second crop beats pure melon maintenance. | Try small wheat/carrot side crop. |
| 6 | Hire 5, water melons | No | Could be a day to start preparing land/crop transition, but not tested. | Early transition search. |
| 7 | Hire 5, water melons | No | Still unknown if staying pure melon is best. | Mixed transition search. |
| 8 | Hire 5, water melons | No | We have not optimized when to stop hiring full melon crew. | Late melon-maintenance hire sweep. |
| 9 | Hire 5, water melons | No | Last pre-payout day might need fewer hires or setup for expansion. | Day-9 setup variants. |
| 10 | Sell melons, buy 3 land, buy wheat, hire 11 | No | This is the biggest decision; all-land immediately may or may not beat staged land. | Test 1/2/3 land buys and 8-15 workers. |
| 11 | Continue selling melon, buy wheat, hire 11 | No | Wheat may not be best post-payout crop. | Compare wheat, carrot, tomato, strawberry, mixed crop. |
| 12 | Run wheat on all land, hire 11 | No | Worker count and crop choice are still assumptions. | Worker/crop sweep. |
| 13 | Run wheat engine | No | We have not tested market-aware selling or delayed selling. | Sell timing and crop mix test. |
| 14 | Run wheat engine | No | Wheat density may be too low or too high. | Target plant-count sweep. |
| 15 | Run wheat engine | No | Could switch to carrot or another crop depending on prices. | Price-aware crop selector. |
| 16 | Run wheat engine | No | This flat money day suggests possible inefficiency. | Inspect routing, harvest/drop timing, worker count. |
| 17 | Run wheat engine | No | Not proven that buying more wheat is better than switching crops. | Wheat vs carrot closeout test. |
| 18 | Run wheat engine | No | Could use fertilizer or a different crop cycle. | Fertilizer and crop-cycle test. |
| 19 | Run wheat engine | No | We do not know if all 4 quadrants are being used optimally. | Tile allocation/routing optimization. |
| 20 | Run wheat engine | No | High-score games may do something different after day 20. | Search day-20 branch from saved state. |
| 21 | Run wheat engine | No | Could shift to faster liquidation plan. | Harvest-only vs replant test. |
| 22 | Run wheat engine | No | Still not proven that new wheat beats saving worker cost. | Buy/no-buy threshold test. |
| 23 | Run wheat engine | No | Could reduce workers or stop seeding earlier. | Endgame worker and seed cutoff sweep. |
| 24 | Run wheat engine | No | We need proof that day-24 wheat still pays after costs. | Day-24 ROI test. |
| 25 | Run wheat engine | No | Same: buying seed plus workers may or may not maximize final cash. | Day-25 ROI test. |
| 26 | Run wheat engine | No | Last strong wheat cycle is plausible, not proven. | Day-26 buy/no-buy and worker sweep. |
| 27 | Last day buying wheat | No | The cutoff might be day 26, 27, or crop-dependent. | Seed cutoff search. |
| 28 | No wheat seed buys, hire 11, sell/harvest | No | No new wheat is correct, but 11 workers may not be optimal. | Endgame worker-count sweep. |
| 29 | No wheat seed buys, hire 11, final sell/harvest | No | Final-day hiring may be worth it, but not proven. | Final-day worker ROI test. |

## Simple Read

- Day 0 had enough cash for land, animals, or melon. V6 chose melon plus 5 workers.
- Days 1-9 had enough for workers but not enough for next land.
- Day 10 started with only $880, but melon sales during the day funded all 3 land buys.
- Day 11 onward had all land owned and enough cash for workers plus wheat seeds.
- Days 28-29 bought no wheat seeds because new wheat cannot mature before the game ends.
