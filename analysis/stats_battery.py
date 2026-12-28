"""Per-level paired analysis of battery fault. Usage: python analysis/stats_battery.py data/results_battery.csv"""
import sys
import numpy as np, pandas as pd
from scipy import stats

df = pd.read_csv(sys.argv[1])
df["brownout"] = df["brownout"].astype(str).map({"True": True, "False": False})
df["brownout"] = df["brownout"].astype(object).where(df.result == "completed")
df["D"] = df.scenario.str.extract(r"_d(\d+)_")[0].astype(float)
t_empty = df.t_empty_after_fault_s.fillna(0.505 * df.D)   # fitted when battery not empty at touchdown
df["margin_s"] = t_empty - df.time_to_ground_s
rng = np.random.default_rng(0)


def wilson(k, n, z=1.96):
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(c - h, 0), min(c + h, 1)


def boot(d, n=10000):
    return np.percentile(rng.choice(d, (n, len(d)), replace=True).mean(axis=1), [2.5, 97.5])


pv = {}
for sc, g in df.groupby("scenario"):
    b = g.pivot(index="seed", columns="strategy", values="brownout").dropna().astype(bool)
    m = g.pivot(index="seed", columns="strategy", values="margin_s").dropna()
    print(f"\n== {sc}  (paired seeds: brownout n={len(b)}, margin n={len(m)})")
    for s in ("native", "land_now"):
        k, n = int(b[s].sum()), len(b)
        lo, hi = wilson(k, n)
        print(f"  brownout {s:9s}: {k}/{n}  (Wilson 95% {lo:.2f}-{hi:.2f})")
    x = int((b["native"] & ~b["land_now"]).sum()); y = int((~b["native"] & b["land_now"]).sum())
    pv[f"{sc} brownout (McNemar)"] = stats.binomtest(x, x + y, 0.5).pvalue if x + y else 1.0
    d = (m["land_now"] - m["native"]).to_numpy()
    lo, hi = boot(d)
    pv[f"{sc} margin (Wilcoxon)"] = stats.wilcoxon(d).pvalue if np.any(d != 0) else 1.0
    print(f"  margin  native {m['native'].mean():.1f}  land_now {m['land_now'].mean():.1f} s | "
          f"paired diff (land_now-native) {d.mean():.1f} s, bootstrap 95% CI [{lo:.1f}, {hi:.1f}]")

order = sorted(pv, key=pv.get); run = 0.0
print("\nHolm-adjusted p (raw -> adjusted):")
for i, k in enumerate(order):
    run = max(run, min(1.0, (len(order) - i) * pv[k]))
    print(f"  {k}: {pv[k]:.3g} -> {run:.3g}")
