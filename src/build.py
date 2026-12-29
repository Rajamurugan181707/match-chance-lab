"""Match Chance Lab: ratings, goal model, backtest and site data.

Data: martj42/international_results (CC0), every men's international football match since 1872.

1. Elo ratings, updated match by match (World Football Elo style):
   K by match type, a goal-difference multiplier and +100 for the home side when not on neutral ground.
2. Goal model: each side's goals ~ Poisson(exp(a + b * rating_gap / 400)), fitted only on 2000-2017 matches
   using ratings from *before* each match. A small draw adjustment (rho) is fitted on the same years.
3. Backtest: every match from 2018-01-01 on is predicted using only the ratings before kick-off and the model
   fitted on earlier years. It is scored against simple baselines.

Run from the project root:  python3 -m src.build
Writes site/data.json and docs/backtest.md.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.stats import poisson

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
TRAIN = ("2000-01-01", "2017-12-31")
TEST_FROM = "2018-01-01"
HOME_ADV = 100.0
MAXG = 10                       # scorelines 0..10 per side


def k_factor(t: str) -> float:
    t = t.lower()
    if t == "fifa world cup":
        return 60
    if "qualification" in t:
        return 40
    if t in {"uefa euro", "copa américa", "african cup of nations", "afc asian cup", "gold cup",
             "confederations cup", "concacaf championship", "oceania nations cup"}:
        return 50
    if t == "friendly":
        return 20
    return 30


def gd_mult(gd: int) -> float:
    gd = abs(gd)
    return 1.0 if gd <= 1 else 1.5 if gd == 2 else (11 + gd) / 8


def load() -> pd.DataFrame:
    df = pd.read_csv(RAW / "results.csv", parse_dates=["date"])
    df = df.dropna(subset=["home_score", "away_score"]).copy()
    df["home_score"] = df.home_score.astype(int)
    df["away_score"] = df.away_score.astype(int)
    df["neutral"] = df.neutral.astype(str).str.upper().eq("TRUE")
    # former names -> current names, so a country's history is continuous
    fn = pd.read_csv(RAW / "former_names.csv", parse_dates=["start_date", "end_date"])
    for _, r in fn.iterrows():
        for col in ["home_team", "away_team"]:
            m = (df[col] == r.former) & (df.date >= r.start_date) & (df.date <= r.end_date)
            df.loc[m, col] = r.current
    return df.sort_values("date", kind="stable").reset_index(drop=True)


def run_elo(df: pd.DataFrame):
    R: dict[str, float] = {}
    pre_h, pre_a = np.zeros(len(df)), np.zeros(len(df))
    hist: dict[str, list] = {}
    for i, r in enumerate(df.itertuples(index=False)):
        rh, ra = R.get(r.home_team, 1500.0), R.get(r.away_team, 1500.0)
        pre_h[i], pre_a[i] = rh, ra
        dr = rh - ra + (0 if r.neutral else HOME_ADV)
        we = 1 / (10 ** (-dr / 400) + 1)
        w = 1.0 if r.home_score > r.away_score else 0.5 if r.home_score == r.away_score else 0.0
        delta = k_factor(r.tournament) * gd_mult(r.home_score - r.away_score) * (w - we)
        R[r.home_team], R[r.away_team] = rh + delta, ra - delta
        d = r.date.strftime("%Y-%m-%d")
        hist.setdefault(r.home_team, []).append((d, R[r.home_team]))
        hist.setdefault(r.away_team, []).append((d, R[r.away_team]))
    df = df.assign(elo_h=pre_h, elo_a=pre_a)
    df["gap"] = df.elo_h - df.elo_a + np.where(df.neutral, 0, HOME_ADV)
    return df, R, hist


def fit_goals(train: pd.DataFrame):
    """Poisson regression, log(lambda) = a + b * gap/400, pooled over both sides of each match."""
    x = np.r_[train.gap, -train.gap] / 400
    y = np.r_[train.home_score, train.away_score]
    a, b = math.log(y.mean()), 0.0
    for _ in range(50):                                   # Newton steps (2 parameters)
        lam = np.exp(a + b * x)
        g = np.array([np.sum(y - lam), np.sum((y - lam) * x)])
        Hm = np.array([[lam.sum(), (lam * x).sum()], [(lam * x).sum(), (lam * x * x).sum()]])
        step = np.linalg.solve(Hm, g)
        a, b = a + step[0], b + step[1]
        if np.abs(step).max() < 1e-10:
            break
    return float(a), float(b)


def score_grid(lh: float, la: float, rho: float) -> np.ndarray:
    g = np.outer(poisson.pmf(np.arange(MAXG + 1), lh), poisson.pmf(np.arange(MAXG + 1), la))
    # Dixon-Coles style correction for the four low scores (changes draw share)
    g[0, 0] *= 1 - lh * la * rho
    g[0, 1] *= 1 + lh * rho
    g[1, 0] *= 1 + la * rho
    g[1, 1] *= 1 - rho
    return g / g.sum()


def probs(gap: np.ndarray, a: float, b: float, rho: float) -> np.ndarray:
    out = np.zeros((len(gap), 3))
    for i, d in enumerate(gap):
        g = score_grid(math.exp(a + b * d / 400), math.exp(a - b * d / 400), rho)
        out[i] = [np.tril(g, -1).sum(), np.trace(g), np.triu(g, 1).sum()]
    return out


def outcome(df):            # 0 home win, 1 draw, 2 away win
    return np.where(df.home_score > df.away_score, 0, np.where(df.home_score == df.away_score, 1, 2))


def metrics(P, y):
    onehot = np.eye(3)[y]
    p = np.clip(P[np.arange(len(y)), y], 1e-12, 1)
    return {"log_loss": float(-np.log(p).mean()),
            "brier": float(((P - onehot) ** 2).sum(axis=1).mean()),
            "accuracy": float((P.argmax(axis=1) == y).mean())}


def main():
    df, R, hist = load_and_rate()
    train = df[(df.date >= TRAIN[0]) & (df.date <= TRAIN[1])]
    test = df[df.date >= TEST_FROM].copy()
    a, b = fit_goals(train)
    ytr = outcome(train)
    rho = float(minimize_scalar(lambda r: metrics(probs(train.gap.to_numpy(), a, b, r), ytr)["log_loss"],
                                bounds=(-0.3, 0.3), method="bounded").x)
    yte = outcome(test)
    P = probs(test.gap.to_numpy(), a, b, rho)
    P0 = probs(test.gap.to_numpy(), a, b, 0.0)

    # baselines: always 1/3 each; and how often home/draw/away happened in training (split by neutral)
    base = {}
    for neu in [False, True]:
        t = ytr[train.neutral.to_numpy() == neu]
        base[neu] = np.bincount(t, minlength=3) / len(t)
    Pbase = np.array([base[n] for n in test.neutral])
    res = {"model": metrics(P, yte), "model_no_draw_adjust": metrics(P0, yte),
           "base_rates": metrics(Pbase, yte), "uniform": metrics(np.full((len(yte), 3), 1 / 3), yte)}
    # calibration: predicted probability of each outcome vs how often it happened
    calib = []
    allp, ally = P.ravel(), np.eye(3)[yte].ravel()
    for lo in np.arange(0, 1, 0.1):
        m = (allp >= lo) & (allp < lo + 0.1 + (1e-9 if lo >= 0.9 else 0))
        if m.sum() >= 30:
            calib.append({"lo": round(float(lo), 1), "pred": float(allp[m].mean()), "obs": float(ally[m].mean()), "n": int(m.sum())})
    # upsets: how often the model's underdog (< 30 %) actually won
    fav = P[:, [0, 2]].max(axis=1)
    big = fav >= 0.7
    upset_rate = float(((P.argmax(axis=1) != yte) & big).sum() / big.sum())

    # ---- site data ----
    last = df.date.max()
    active_cut = last - pd.Timedelta(days=4 * 365)
    played = pd.concat([df[["date", "home_team"]].rename(columns={"home_team": "t"}),
                        df[["date", "away_team"]].rename(columns={"away_team": "t"})])
    lastplay = played.groupby("t").date.max()
    nplay = played.groupby("t").size()
    teams = sorted([t for t in R if lastplay[t] >= active_cut and nplay[t] >= 30], key=lambda t: -R[t])
    # Load penalty shootouts for H2H & team stats
    so_path = RAW / "shootouts.csv"
    shootouts = pd.read_csv(so_path, parse_dates=["date"]) if so_path.exists() else pd.DataFrame(columns=["date", "home_team", "away_team", "winner"])
    so_wins: dict[str, int] = {}
    so_losses: dict[str, int] = {}
    so_pair: dict[tuple[str, str], list[int]] = {}
    for r in shootouts.itertuples(index=False):
        sh, sa, sw = r.home_team, r.away_team, r.winner
        if pd.isna(sw):
            continue
        loser = sa if sw == sh else sh
        so_wins[sw] = so_wins.get(sw, 0) + 1
        so_losses[loser] = so_losses.get(loser, 0) + 1
        t1, t2 = (sh, sa) if sh < sa else (sa, sh)
        rec = so_pair.setdefault((t1, t2), [0, 0])
        if sw == t1:
            rec[0] += 1
        elif sw == t2:
            rec[1] += 1

    major_tours = {"fifa world cup", "uefa euro", "copa américa", "african cup of nations", "afc asian cup", "gold cup"}
    modern = df[df.date >= "2018-01-01"]

    team_out = []
    for rank, t in enumerate(teams, 1):
        h = hist[t]
        # one point per year (rating at the end of that year) from 1990, plus the latest
        yearly, seen = [], set()
        for d, v in reversed(h):
            y = int(d[:4])
            if y >= 1990 and y not in seen:
                seen.add(y); yearly.append([y, round(v)])
        yearly.sort()
        m = df[(df.home_team == t) | (df.away_team == t)].tail(10)
        form = []
        pts10 = 0
        for r in m.itertuples(index=False):
            home = r.home_team == t
            gf, ga = (r.home_score, r.away_score) if home else (r.away_score, r.home_score)
            pts10 += 3 if gf > ga else (1 if gf == ga else 0)
            form.append([r.date.strftime("%Y-%m-%d"), r.away_team if home else r.home_team, int(gf), int(ga), r.tournament])
        best = max(h, key=lambda p: p[1])

        # Modern tactical metrics (2018+) for 6-axis radar & pitch heatmap
        mt = modern[(modern.home_team == t) | (modern.away_team == t)]
        if len(mt) > 0:
            is_h = mt.home_team == t
            gf_s = np.where(is_h, mt.home_score, mt.away_score)
            ga_s = np.where(is_h, mt.away_score, mt.home_score)
            gf_pg = round(float(gf_s.mean()), 2)
            ga_pg = round(float(ga_s.mean()), 2)
            cs_pct = round(float((ga_s == 0).mean() * 100), 1)
        else:
            gf_pg, ga_pg, cs_pct = 1.2, 1.2, 25.0

        # Major tournament win rate (all-time)
        mj = df[((df.home_team == t) | (df.away_team == t)) & df.tournament.str.lower().isin(major_tours)]
        if len(mj) > 0:
            is_h = mj.home_team == t
            mj_w = np.where(is_h, mj.home_score > mj.away_score, mj.away_score > mj.home_score).mean()
            major_wr = round(float(mj_w * 100), 1)
        else:
            major_wr = 35.0

        team_out.append({
            "name": t, "rating": round(R[t], 1), "rank": rank, "played": int(nplay[t]),
            "best": [best[0], round(best[1])], "hist": yearly, "form": form,
            "gf_pg": gf_pg, "ga_pg": ga_pg, "cs_pct": cs_pct,
            "form_pts": round(pts10 / max(len(form), 1), 2),
            "major_wr": major_wr,
            "pen": [so_wins.get(t, 0), so_losses.get(t, 0)],
        })

    # Head-to-Head compact index for all active team pairs
    active_set = set(teams)
    top70_set = set(teams[:70])
    h2h_raw: dict[str, dict] = {}
    for r in df.itertuples(index=False):
        ht, at = r.home_team, r.away_team
        if ht not in active_set or at not in active_set:
            continue
        if ht < at:
            t1, t2, s1, s2 = ht, at, int(r.home_score), int(r.away_score)
        else:
            t1, t2, s1, s2 = at, ht, int(r.away_score), int(r.home_score)
        key = f"{t1}|{t2}"
        rec = h2h_raw.get(key)
        if rec is None:
            rec = {"n": 0, "w1": 0, "d": 0, "w2": 0, "g1": 0, "g2": 0, "b1": [0, ""], "b2": [0, ""], "recent": []}
            h2h_raw[key] = rec
        rec["n"] += 1
        rec["g1"] += s1
        rec["g2"] += s2
        if s1 > s2:
            rec["w1"] += 1
            if (s1 - s2) > rec["b1"][0]:
                rec["b1"] = [s1 - s2, f"{s1}-{s2} ({r.date.strftime('%Y')})"]
        elif s2 > s1:
            rec["w2"] += 1
            if (s2 - s1) > rec["b2"][0]:
                rec["b2"] = [s2 - s1, f"{s2}-{s1} ({r.date.strftime('%Y')})"]
        else:
            rec["d"] += 1
        if t1 in top70_set and t2 in top70_set:
            rec["recent"].append([r.date.strftime("%Y-%m-%d"), s1, s2, r.tournament, bool(r.neutral)])
            if len(rec["recent"]) > 5:
                rec["recent"].pop(0)

    h2h_out = {}
    for key, rec in h2h_raw.items():
        t1, t2 = key.split("|")
        p1, p2 = so_pair.get((t1, t2), [0, 0])
        # Compact list: [n, w1, d, w2, g1, g2, pen1, pen2, big1, big2, recent]
        h2h_out[key] = [rec["n"], rec["w1"], rec["d"], rec["w2"], rec["g1"], rec["g2"], p1, p2, rec["b1"][1], rec["b2"][1], rec["recent"]]

    # Hall of Fame: Peak Elo ratings in 150 years + Biggest Competitive Upsets since 2010
    peak_elo = sorted(
        [{"team": t, "rating": round(max(h, key=lambda p: p[1])[1]), "date": max(h, key=lambda p: p[1])[0]}
         for t, h in hist.items() if t in active_set and len(h) >= 40],
        key=lambda x: -x["rating"]
    )[:8]

    comp_modern = test[test.home_team.isin(active_set) & test.away_team.isin(active_set) & (test.tournament != "Friendly")].copy()
    comp_modern["ph"], comp_modern["pd"], comp_modern["pa"] = probs(comp_modern.gap.to_numpy(), a, b, rho).T
    upset_rows = []
    for r in comp_modern.itertuples(index=False):
        if r.home_score > r.away_score and r.ph < 0.16:
            upset_rows.append({"date": r.date.strftime("%Y-%m-%d"), "winner": r.home_team, "loser": r.away_team,
                               "score": f"{int(r.home_score)}-{int(r.away_score)}", "chance": round(float(r.ph * 100), 1), "tour": r.tournament})
        elif r.away_score > r.home_score and r.pa < 0.16:
            upset_rows.append({"date": r.date.strftime("%Y-%m-%d"), "winner": r.away_team, "loser": r.home_team,
                               "score": f"{int(r.away_score)}-{int(r.home_score)}", "chance": round(float(r.pa * 100), 1), "tour": r.tournament})
    biggest_upsets = sorted(upset_rows, key=lambda x: x["chance"])[:8]

    # forecaster game: real test-period matches between active teams, with the model's honest pre-match forecast
    g = test[test.home_team.isin(teams) & test.away_team.isin(teams)].copy()
    g["ph"], g["pd"], g["pa"] = probs(g.gap.to_numpy(), a, b, rho).T
    g = g[g.tournament != "Friendly"].sample(n=min(400, len(g)), random_state=2026).sort_values("date")
    game = [[r.date.strftime("%Y-%m-%d"), r.home_team, r.away_team, bool(r.neutral), r.tournament, r.city, r.country,
             int(r.home_score), int(r.away_score), round(r.ph, 4), round(r.pd, 4), round(r.pa, 4),
             round(r.elo_h), round(r.elo_a)] for r in g.itertuples(index=False)]

    data = {
        "updated": last.strftime("%Y-%m-%d"), "n_matches": int(len(df)),
        "first": df.date.min().strftime("%Y-%m-%d"),
        "model": {"a": a, "b": b, "rho": rho, "home_adv": HOME_ADV, "maxg": MAXG,
                  "train": list(TRAIN), "test_from": TEST_FROM},
        "eval": {"n_test": int(len(test)), "metrics": res, "calibration": calib,
                 "big_favourite_share": float(big.mean()), "big_favourite_miss_rate": upset_rate,
                 "outcome_share_test": (np.bincount(yte, minlength=3) / len(yte)).tolist()},
        "teams": team_out, "game": game, "h2h": h2h_out,
        "hall_of_fame": {"peak_elo": peak_elo, "biggest_upsets": biggest_upsets},
    }
    (ROOT / "site").mkdir(exist_ok=True)
    (ROOT / "site" / "data.json").write_text(json.dumps(data, separators=(",", ":")))

    (ROOT / "docs").mkdir(exist_ok=True)
    lines = [f"# Backtest (generated by src/build.py)\n",
             f"Data: {len(df):,} matches, {data['first']} to {data['updated']}.",
             f"Model fitted on {TRAIN[0]}..{TRAIN[1]}: a = {a:.4f}, b = {b:.4f}, rho = {rho:.4f}.",
             f"Tested on {len(test):,} matches from {TEST_FROM}, each predicted with pre-match ratings only.\n",
             "| Forecast | Log loss | Brier (3-way) | Most-likely outcome correct |", "|---|---|---|---|"]
    names = {"model": "Match Chance Lab model", "model_no_draw_adjust": "Same, without draw adjustment",
             "base_rates": "Base rates (home/draw/away frequencies)", "uniform": "1/3 each"}
    for k, v in res.items():
        lines.append(f"| {names[k]} | {v['log_loss']:.4f} | {v['brier']:.4f} | {100 * v['accuracy']:.1f}% |")
    lines += ["", "Lower log loss and Brier are better.", "",
              f"When the model gave a side 70% or more ({100 * big.mean():.1f}% of matches), "
              f"that side failed to win {100 * upset_rate:.1f}% of the time.", "",
              "## Calibration (all three outcomes pooled)", "", "| Predicted | Mean predicted | Happened | n |", "|---|---|---|---|"]
    for c in calib:
        lines.append(f"| {c['lo']:.1f}–{c['lo'] + 0.1:.1f} | {100 * c['pred']:.1f}% | {100 * c['obs']:.1f}% | {c['n']:,} |")
    (ROOT / "docs" / "backtest.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\nsite/data.json {len(json.dumps(data, separators=(',', ':'))) // 1024} KB, {len(team_out)} teams, {len(game)} game matches")


def load_and_rate():
    return run_elo(load())


if __name__ == "__main__":
    main()
