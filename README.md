# Match Chance Lab

Match Chance Lab is a free, browser-only site for learning probability with real football history. Pick two national
teams to see their win, draw and loss chances. Then play the forecaster game, where you set your own chances for real
past matches and are scored like a weather forecaster.

**No betting, no money, no odds from bookmakers, no ads, no tracking.** The site is for learning and should not be
used to gamble.

## What is in it

- **Match chances.** Win, draw and loss chances for any two of 237 active national teams, on neutral ground or at
  home. The site also shows expected goals, a scoreline heat map, and a "play it 1,000 times" simulation that shows the
  law of large numbers.
- **Forecaster game.** 10 random real matches from 2018–2026. You set your chances, see the result, and compare your
  Brier score with the model's.
- **Team ratings.** Elo ratings for every team, with rating history since 1990 and the last 10 results.
- **Learn.** Short cards on upsets, draws, home advantage and Brier scores, plus a calibration chart.

## Model and honest test

1. **Ratings.** Elo ratings are updated match by match from 1872, World Football Elo style: K by match type, a
   goal-difference multiplier and +100 for home advantage.
2. **Goals.** Each side's goals follow Poisson(exp(a + b * rating gap / 400)), with a Dixon–Coles style draw
   correction. These were fitted only on 2000–2017.
3. **Test.** Every one of the 8,630 matches from 2018-01-01 to 2026-10-06 was predicted using only pre-match ratings:

| Forecast | Log loss | Brier | Most likely outcome right |
|---|---|---|---|
| This model | 0.870 | 0.511 | 60.4% |
| Base rates (home/draw/away frequencies) | 1.047 | 0.630 | 47.7% |
| 1/3 each | 1.099 | 0.667 | 47.7% |

The model is well calibrated: forecasts of 70–80% averaged 74.7%, and those outcomes happened 74.8% of the time. The
full table is in `docs/backtest.md`.

## Data

The data is *International football results from 1872 to 2026* by Mart Jürisoo
(https://github.com/martj42/international_results), released under CC0. It covers men's full internationals only.
Penalty shoot-outs count as draws.

## Commands

```bash
pip install numpy pandas scipy        # Python 3.10+
python3 -m src.build                  # ratings, model, backtest -> site/data.json, docs/backtest.md
node tests/check_site.mjs             # browser maths = Python maths (400 matches), sanity checks
python3 -m http.server 8614 --directory site
```

To refresh with newer results, download the three CSV files from the data repository into `data/raw/`, then run
`python3 -m src.build`.
