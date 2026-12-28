"""Hazard-aware analysis of the battery test grid (test seeds 1-30, frozen strategies)."""
import glob, json, math
import numpy as np
import pandas as pd
from scipy.stats import binomtest

STRATS = ["native", "land_now", "land_det", "divert_straight", "supervisor", "supervisor2", "supervisor3"]
COMPARE = [("supervisor3", "native"), ("supervisor3", "land_det"), ("supervisor3", "divert_straight"),
           ("supervisor3", "supervisor2"), ("supervisor2", "supervisor")]
SEEDS = set(range(1, 31))


def flt(v):
    return np.nan if v is None else float(v)


def load():
    rows = []
    for f in glob.glob("data/runs/battery_d*_metrics.json"):
        d = json.load(open(f))
        rid = d["run_id"]
        seed = int(rid.rsplit("_s", 1)[1])
        D = int(rid.split("_d")[1].split("_")[0])
        if seed not in SEEDS or D not in (90, 120, 150):
            continue
        rows.append(dict(D=int(rid.split("_d")[1].split("_")[0]), strategy=d.get("strategy"), seed=seed,
                         success=flt(d.get("success")), brownout=flt(d.get("brownout")),
                         noland=flt(d.get("touchdown_in_noland")), nofly=flt(d.get("nofly_violation")),
                         safe=flt(d.get("touchdown_in_safe")), dist_safe=flt(d.get("dist_to_safe_m")),
                         t_ground=flt(d.get("time_to_ground_s")), kind=d.get("divert_kind"),
                         err=d.get("strategy_error")))
    return pd.DataFrame(rows)


def wilson(k, n, z=1.96):
    if n == 0:
        return np.nan, np.nan
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return c - h, c + h


def holm(ps):
    ps = np.asarray(ps, float)
    order = np.argsort(ps)
    m, run, adj = len(ps), 0.0, np.empty(len(ps))
    for rank, i in enumerate(order):
        run = max(run, (m - rank) * ps[i])
        adj[i] = min(1.0, run)
    return adj


rng = np.random.default_rng(0)


def boot_ci(diff, n=10000):
    idx = rng.integers(0, len(diff), (n, len(diff)))
    return np.percentile(diff[idx].mean(axis=1), [2.5, 97.5])


df = load()
df.to_csv("results/battery_test_grid.csv", index=False)

print("=== completeness (expect 30 valid per cell) ===")
cnt = df.groupby(["D", "strategy"]).agg(runs=("seed", "size"), valid=("success", "count"),
                                         strat_errors=("err", lambda s: int(s.notna().sum())))
print(cnt.unstack("strategy").to_string())
missing = [s for s in STRATS if s not in set(df.strategy)]
if missing:
    print("WARNING no runs for:", missing)

print("\n=== outcome rates per strategy (test seeds 1-30) ===")
rows = []
for (D, s), g in df.groupby(["D", "strategy"]):
    v = g.dropna(subset=["success"])
    k, n = int(v.success.sum()), len(v)
    lo, hi = wilson(k, n)
    rows.append(dict(D=D, strategy=s, n=n, success=round(k / n, 2) if n else np.nan,
                     ci=f"[{lo:.2f},{hi:.2f}]", brownout=round(v.brownout.mean(), 2),
                     noland=round(v.noland.mean(), 2), nofly=round(v.nofly.mean(), 2),
                     in_safe=round(v.safe.mean(), 2), dist_safe_m=round(v.dist_safe.mean(), 1),
                     t_ground_s=round(v.t_ground.mean(), 1)))
tab = pd.DataFrame(rows)
tab["strategy"] = pd.Categorical(tab.strategy, STRATS, ordered=True)
print(tab.sort_values(["D", "strategy"]).to_string(index=False))

print("\n=== supervisor3 decisions (divert_kind; None = land in place) ===")
print(df[df.strategy == "supervisor3"].assign(kind=lambda x: x.kind.fillna("land_now"))
      .groupby(["D", "kind"]).size().unstack(fill_value=0).to_string())

print("\n=== paired success differences (a minus b), exact McNemar, paired-bootstrap CI ===")
piv = df.pivot_table(index=["D", "seed"], columns="strategy", values="success")
res = []
for D in sorted(df.D.unique()):
    for a, b in COMPARE:
        if a not in piv.columns or b not in piv.columns:
            continue
        x = piv.xs(D, level="D")[[a, b]].dropna()
        if len(x) == 0:
            continue
        n10 = int(((x[a] == 1) & (x[b] == 0)).sum())
        n01 = int(((x[a] == 0) & (x[b] == 1)).sum())
        p = binomtest(n10, n10 + n01, 0.5).pvalue if n10 + n01 else 1.0
        diff = (x[a] - x[b]).to_numpy()
        lo, hi = boot_ci(diff)
        res.append(dict(D=D, a=a, b=b, n=len(x), a_only=n10, b_only=n01, diff_pp=round(100 * diff.mean(), 1),
                        ci_pp=f"[{100*lo:.1f},{100*hi:.1f}]", p=p))
r = pd.DataFrame(res)
r["p_holm"] = holm(r.p.to_numpy())
r["p"] = r.p.map(lambda v: f"{v:.2g}")
r["p_holm"] = r.p_holm.map(lambda v: f"{v:.2g}")
print(r.to_string(index=False))
print("\n(a_only = seeds where a succeeded and b failed; Holm over all comparisons shown.)")
