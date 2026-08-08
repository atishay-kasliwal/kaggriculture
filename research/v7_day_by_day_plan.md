# V7 Day-By-Day Plan Hypothesis

This file is the next strategy hypothesis after the current v6 smoke test.

Important: this is not proven optimal yet. It is the plan we should test next.

Implementation status: v7 is wired into `planner/versions.py` as a V7-A
challenger. The final `agent()` override in `submission.py` is restored to
the current champion all-11 labor schedule.

## Core Idea

Keep the strong opening:

- Melon first.
- Cash spike around day 10.
- Use cash to unlock land.
- Run production.
- Liquidate at the end.

Change the weak assumptions:

- Do not blindly hire 11 workers every day after day 10.
- Do not blindly assume wheat is the best crop for every middle/endgame day.
- Every seed after day 20 must pass a return-on-investment check.

## Confidence

| Part | Confidence | Current read |
|---|---|---|
| Melon opening | High | Evidence supports keeping the 25-melon rush. |
| Day-10 expansion | Medium | Buying all 3 lands is strong, but staged land still needs testing. |
| 11 workers every day | Low | Could be overspending if workers are walking/idling. |
| Wheat all middle game | Low | Wheat is safe and fast, but maybe not the highest ceiling. |
| Endgame seed cutoff | Medium | Correct idea, but cutoff day should be tested. |

## Fixed Price Reminder

| Item | Cost |
|---|---:|
| WHEAT seed | $10 |
| CARROT seed | $20 |
| TOMATO seed | $50 |
| STRAWBERRY seed | $100 |
| MELON seed | $80 |
| GOOSE | $300 |
| COW | $400 |
| SHEEP | $500 |
| Extra land 1 | $1,000 |
| Extra land 2 | $2,000 |
| Extra land 3 | $4,000 |
| 5 workers/day | $12 |
| 8 workers/day | $54 |
| 10 workers/day | $143 |
| 11 workers/day | $232 |

## V7 Daily Plan

| Day | Main action | Buy plan | Worker plan | Optimization question |
|---:|---|---|---|---|
| 0 | Start melon engine | Buy 25 MELON seeds | Hire 5 | Is 25 melons better than 23/24/26? |
| 1 | Finish/maintain melon field | No new seeds unless melon count is short | Hire 5 | Is 5 workers the cheapest way to keep 25 alive? |
| 2 | Maintain melons | No expansion | Hire 5 | Test 4/5/6 maintenance workers. |
| 3 | Maintain melons | No expansion | Hire 5 | Same worker-count check. |
| 4 | Maintain melons | No expansion | Hire 5 | Same worker-count check. |
| 5 | Maintain melons | No second crop yet | Hire 5 | Test whether a small side crop helps. |
| 6 | Maintain melons | No heavy spend | Hire 5 | Test early transition setup. |
| 7 | Maintain melons | No heavy spend | Hire 5 | Test whether fewer workers can still cover all melons. |
| 8 | Maintain melons | No heavy spend | Hire 5 | Test late maintenance worker reduction. |
| 9 | Transition prep | Avoid new crop spend | Minimum workers needed | Maybe reduce worker spend before payout. |
| 10 | Cash explosion | Sell melons, buy land, buy wheat baseline | Start with 8-11 workers | Test 1/2/3 land buys and 8-15 workers. |
| 11 | Start full-farm production | Wheat baseline | Hire only useful workers | Compare wheat vs carrot/tomato/strawberry. |
| 12 | Production | Rebuy profitable seeds | Dynamic workers | Check worker idle/walking time. |
| 13 | Production | Wheat baseline, test alternatives | Dynamic workers | Is wheat density too low or too high? |
| 14 | Production | Wheat or best ROI crop | Dynamic workers | Compare crop mix by market price. |
| 15 | Production | Avoid blind seed increases | Dynamic workers | Profit per worker, not max workers. |
| 16 | Diagnostic day | Keep only ROI-positive buys | Worker utilization test | v6 had weak growth here, inspect bottleneck. |
| 17 | Production | Replant only profitable crops | Dynamic workers | Start reducing useless worker actions. |
| 18 | Production | Wheat baseline plus fertilizer test | Dynamic workers | Does fertilizer improve ROI? |
| 19 | Production | Crop choice based on remaining time | Dynamic workers | Are all 4 quadrants actually productive? |
| 20 | Major checkpoint | Buy seeds only if they can mature | Dynamic workers | How many harvest cycles remain? |
| 21 | Extraction | Continue profitable wheat/crop cycles | Dynamic workers | Harvest-only vs replant. |
| 22 | Extraction | No unnecessary investment | Dynamic workers | Every seed needs ROI before day 29. |
| 23 | Extraction | Profitable seeds only | Dynamic workers | Start focusing on cash extraction. |
| 24 | Conservative mode | Buy only clear ROI seeds | Reduce if idle | Test day-24 seed ROI. |
| 25 | Endgame cutoff begins | Stop any crop that cannot mature | Reduce if idle | Test exact cutoff day. |
| 26 | Final production check | Last serious seed decision | Reduce if idle | Buy only if full profitable cycle remains. |
| 27 | Likely last crop cycle | Maybe last wheat buys | Reduce if idle | Confirm if day 27 buys still pay. |
| 28 | Liquidation | No wheat buys | Hire only harvest/sell workers | Challenge 11-worker rule hard. |
| 29 | Final cash | No seeds, no land, no animals | Hire only if same-day cash positive | Harvest/drop/sell only. |

## One-Page Plan

```text
DAY       ACTION                         OBJECTIVE
0         25 melon + 5 workers           Start cash engine
1         5 workers                      Finish/maintain melons
2-8       5 workers                      Grow melons
9         Minimum melon workers          Preserve cash before payout

10        Sell melons                    Cash spike
          Buy land baseline              Expand capacity
          Buy wheat baseline             Start production
          Hire useful workers            Do not blindly overhire

11-15     Production                     Wheat baseline, crop alternatives tested
16        Diagnostic day                 Find worker/routing bottleneck
17-19     Production                     Profit per worker

20        ROI checkpoint                 Production vs transition
21-23     Extraction                     Replant only profitable crops
24-26     Conservative production        Test seed cutoff
27        Last possible crop cycle       Confirm final buy day
28-29     Liquidation                    Harvest/drop/sell only
```

## Biggest V7 Change

The biggest change is worker logic.

Instead of:

```text
Always hire 11 workers from day 10 to day 29.
```

Use:

```text
Hire workers only while the farm is worker-bottlenecked.
Stop hiring more when extra workers mostly walk, wait, or fail to create same-day/near-term value.
```

## Tests Needed To Prove Or Reject V7

| Test | Range |
|---|---|
| Melon opening cap | 23, 24, 25, 26 melons |
| Early maintenance workers | 4, 5, 6 workers |
| Day-10 land buys | 1, 2, 3 land buys |
| Day-10+ workers | 8, 9, 10, 11, 12, 13, 14, 15 workers |
| Middle crop | Wheat, carrot, tomato, strawberry, mixed |
| Fertilizer | No fertilizer vs wheat fertilizer |
| Endgame seed cutoff | Stop buying on day 24, 25, 26, 27, 28 |
| Liquidation workers | 0-11 workers on days 28-29 |

## Current Recommendation

If submitting immediately, use current `submission.py`. It points at the
all-11 labor champion, not the reduced-labor V7-A experiment.

If improving before submit, build v7 around:

- Same melon opening.
- Dynamic worker count after day 10.
- ROI-based crop/seed decisions after day 20.
- Stronger liquidation on days 28-29.

## Smoke Results

| Test | Result |
|---|---|
| `submission.py` all-11 vs `pass` | `$34,074` vs `$3,000` |
| V7-A vs `pass` | `$33,597` vs `$3,000` |
| `make_version("v7")` V7-A vs `pass` | `$33,597` vs `$3,000` |
| Local `v6` vs `v7` ladder smoke, run `#8` | v7 average `$15,605.5`, v6 average `$15,535.0` |
| Past-opponent benchmark run `#18` | Barathan mirror `1-1-0`, average delta `+$146`; other melon cases `6-0` |

## Labor Sweep Results

Controlled sweep: same melon opening, same land timing, same wheat strategy.
Only worker schedule changed. CSV output:
`.ladder/v7-labor-sweep-a-f.csv`.

| Variant | Day 10-23 | Day 24-27 | Day 28 | Day 29 | Avg final | Avg day 10 | Avg day 20 | Avg day 24 | Avg day 27 | Read |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| V7-F | 11 | 11 | 11 | 11 | $33,094 | $5,241 | $26,405 | $28,897 | $31,388 | Current champion labor curve. |
| V7-E | 11 | 11 | 11 | 8 | $33,077 | $5,241 | $26,405 | $28,897 | $31,388 | Almost tied; only day-29 labor reduced. |
| V7-D | 11 | 11 | 10 | 6 | $33,043 | $5,241 | $26,405 | $28,897 | $31,388 | Close, but still below F. |
| V7-B | 11 | 11 | 8 | 6 | $32,934 | $5,241 | $26,405 | $28,897 | $31,388 | Reducing day-28/day-29 labor loses value. |
| V7-A | 11 | 10 | 8 | 6 | $32,587 | $5,241 | $26,405 | $28,874 | $31,064 | Challenger, not winner. |
| V7-C | 11 | 10 | 10 | 6 | $32,587 | $5,241 | $26,405 | $28,874 | $31,064 | Same as V7-A in this sweep. |

Conclusion from this sweep:

- V7-A is a good experimental baseline, but not proven better than all-11.
- Reducing day-28/day-29 labor did not improve final cash in this controlled test.
- Keeping all 11 workers remains the current champion.
- V7-A remains useful as a challenger, but it should not replace the champion until it wins across more seeds/opponents.
- Next labor test should focus on V7-F vs V7-E vs V7-D across more opponents/seeds.

## Next Experiment Result: Crop Engine

See `research/v8_crop_engine_sweep.md`.

Short version:

- Strawberry after day 10 beat the passive `$34,074` threshold, averaging about `$41,273` vs `pass`.
- It also scored well against `starter` and `random`.
- It failed against Barathan-style pressure and lost badly to the current wheat champion in a local head-to-head.
- Therefore strawberry is a high-ceiling research clue, not the current submission.
