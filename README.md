# bpsim — Branch Predictor Simulator (COL 7001)

bpsim replays a branch trace through your predictor and reports accuracy and
MPKI (mispredictions per 1,000 instructions).

## Quick start

```
make                       # builds ./bpsim
./bpsim -l                 # lists predictors and their storage
./bpsim -s last_outcome    # storage breakdown of one predictor
./bpsim -p always_taken traces/*.gz
python3 tools/check_rules.py predictors/*.cpp   # run before submitting
```


| `predict(pc)` | before the outcome is known | return true for taken |
| `update(pc, taken)` | right after, with the real outcome | train tables, shift history |

Every `predict()` is followed by exactly one `update()` for the same branch,
with nothing in between, so `update()` can simply recompute what `predict()`
looked up.




