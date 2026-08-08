# V8 Crop Engine Sweep

Purpose: keep the current champion structure fixed and test only the crop
engine after the day-10 melon payout.

Fixed parts:

- Same melon opener.
- Same day-10 land expansion.
- Same all-11 labor schedule.
- No animals.

Variable:

- Crop planted after day 10.

## Champion Threshold

Current safe champion: `submission.py`, all-11 wheat engine.

Smoke threshold against `pass`, seed `20260807`: `$34,074`.

Any replacement candidate must beat this and also survive replay-backed
opponent pressure.

## Passive Crop Sweep

Command:

```bash
.venv/bin/python tools/run_crop_engine_sweep.py --seeds 3 --opponent pass --csv .ladder/crop-engine-sweep.csv
```

| Variant | Avg final | Avg day 10 | Avg day 20 | Avg day 24 | Avg day 27 | Beats $34,074 threshold? |
|---|---:|---:|---:|---:|---:|---|
| strawberry_engine | $41,273 | $1 | $8,346 | $19,631 | $31,376 | Yes |
| wheat_baseline | $33,094 | $5,241 | $26,405 | $28,897 | $31,388 | No |
| wheat_to_carrot_d24 | $31,065 | $5,241 | $26,405 | $27,854 | $30,033 | No |
| wheat_to_carrot_d20 | $30,603 | $5,241 | $25,248 | $27,194 | $29,372 | No |
| wheat_to_tomato_d16 | $25,382 | $5,241 | $20,103 | $19,270 | $20,935 | No |
| melon_second_wave | $23,882 | $1,141 | $13,818 | $24,622 | $24,346 | No |
| carrot_engine | $22,441 | $4,381 | $20,898 | $21,153 | $21,401 | No |
| tomato_engine | $20,459 | $1,751 | $15,438 | $20,332 | $20,923 | No |

## First Validation

Strawberry looked excellent against passive/built-in opponents:

| Opponent | 3-seed avg | Min | Scores |
|---|---:|---:|---|
| pass | $41,273 | $39,130 | $45,027, $39,130, $39,662 |
| starter | $41,729 | $39,224 | $39,224, $42,565, $43,398 |
| random | $43,404 | $41,700 | $43,972, $41,700, $44,539 |

But it failed against pressure:

| Test | Result |
|---|---|
| Local v6 vs v8 ladder smoke | v6 averaged `$22,056.5`, v8 averaged `$7,705.5` |
| Past-opponent benchmark run `#20`, Barathan mirror | v8 went `0-2`, average delta `-$12,351` |
| Past-opponent benchmark run `#20`, other melon cases | v8 went `6-0`, average reward `$41,135` |

## Interpretation

Strawberry is a high-ceiling engine when the opponent does not apply the same
kind of economic pressure. It can pass `$40k`, which is exactly why it matters.

But it is not currently safe enough for Kaggle because it loses to the
Barathan/all-11 wheat pressure profile.

## Decision

Do not replace `submission.py` with v8 yet.

Current champion remains:

```text
melon opener -> all land -> all-11 wheat engine
```

Current challenger/research clue:

```text
melon opener -> all land -> strawberry engine
```

## Next Question

Can we get strawberry's high ceiling without losing the Barathan matchup?

## Hybrid Switch Sweep

Command:

```bash
.venv/bin/python tools/run_crop_engine_sweep.py --seeds 3 --opponent pass --csv .ladder/crop-engine-hybrid-sweep.csv
```

Result: simple wheat-to-strawberry switch days did not beat the all-wheat
champion. The best hybrid was day-12 strawberry, but it was still behind
wheat.

| Variant | Avg final | Avg day 20 | Avg day 24 | Avg day 27 | Avg day 29 |
|---|---:|---:|---:|---:|---:|
| strawberry_engine | $41,273 | $8,346 | $19,631 | $31,376 | $41,273 |
| wheat_baseline | $33,094 | $26,405 | $28,897 | $31,388 | $33,094 |
| wheat_to_strawberry_d12 | $31,590 | $11,838 | $12,910 | $22,656 | $31,590 |
| wheat_to_strawberry_d14 | $28,219 | $12,689 | $12,601 | $20,649 | $28,219 |
| wheat_to_strawberry_d20 | $26,945 | $26,522 | $28,105 | $27,409 | $26,945 |
| wheat_to_strawberry_d16 | $19,430 | $14,836 | $13,908 | $14,496 | $19,430 |
| wheat_to_strawberry_d18 | $18,976 | $18,271 | $17,964 | $17,268 | $18,976 |

Interpretation: delayed strawberry is the wrong shape. Wheat keeps the farm
liquid and productive, while late strawberry arrives too slowly or interrupts
the wheat compounding engine.

## V9 Adaptive Check

Since fixed switch days failed, the next candidate is adaptive:

```text
if opponent looks like Barathan pressure:
    run all-wheat champion engine
else:
    run strawberry engine
```

Implemented as `my_agents/v9_adaptive_crop_engine.py` and registered as
planner version `v9`.

Validation:

| Test | Result |
|---|---|
| v9 vs pass/starter/random, 3 seeds | Chose strawberry every time; averages `$41,273`, `$41,729`, `$42,135` |
| Local paired v6 vs v9, 3 seeds | Exact average tie: both `$15,153.5` |
| Past-opponent benchmark run `#21`, Barathan mirror | `1-1-0`, average delta `$0` |
| Past-opponent benchmark run `#21`, other mapped cases | `12-0`, average reward about `$41,554` |
| Past-opponent benchmark run `#22`, Barathan mirror | `2-2-0`, average delta `$0` |
| Past-opponent benchmark run `#22`, other mapped cases | `24-0`, average rewards `$41,858` to `$42,719` |
| Exact `submission.py` vs v9, 3 paired seeds | Average tie, `$14,811.5` each; v9 chose wheat every game |

This is promising because it keeps the safe Barathan response while preserving
the strawberry upside against non-pressure opponents.

## Updated Decision

Do not replace `submission.py` yet. The current Kaggle-safe champion remains
the all-11 wheat engine.

Current best research challenger:

```text
v9 adaptive crop engine
```

Next validation before submission:

- Confirm v9 does not choose strawberry against any replay-backed fast melon/land pressure case that should be wheat.
- Only promote v9 to `submission.py` if the larger benchmark stays at least neutral vs Barathan and clearly higher elsewhere.
