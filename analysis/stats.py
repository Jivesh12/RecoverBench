"""Paired analysis of strategies on one fault. Usage: python analysis/stats.py results/gps_loss_grid.csv"""
import sys
import numpy as np, pandas as pd
from scipy import stats

A, B = "native", "land_now"          # difference reported as A - B
df = pd.read_csv(sys.argv[1])
df["crash"] = df["crash"].astype(str).eq("True")
df["fail"] = df["crash"] | (df["result"] != "completed")
rng = np.random.default_rng(0)


def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def cliffs(x, y):
    return float(np.sign(np.subtract.outer(x, y)).mean())


def boot(d, n=10000):
    m = rng.choice(d, (n, len(d)), replace=True).mean(axis=1)
    return np.percentile(m, [2.5, 97.5])


def wide(col):
    return df.pivot(index="seed", columns="strategy", values=col)


print(f"Seeds: {df.seed.nunique()}   strategies: {sorted(df.strategy.unique())}\n")
pvals = {}

# failures (crash or timeout), paired
f = wide("fail").astype(bool)
for s in (A, B):
    k, n = int(f[s].sum()), len(f)
    lo, hi = wilson(k, n)
    print(f"failure rate {s:9s}: {k}/{n} = {k/n:.2f}  (Wilson 95% {lo:.2f}-{hi:.2f})")
b = int((f[A] & ~f[B]).sum()); c = int((~f[A] & f[B]).sum())
p_f = stats.binomtest(b, b + c, 0.5).pvalue if b + c else 1.0
pvals["failure (exact McNemar)"] = p_f
print(f"discordant seeds: {A} fails only={b}, {B} fails only={c}\n")

if "hard_descent" in df:
    h = df.groupby("strategy")["hard_descent"].apply(lambda x: x.astype(str).eq("True").sum())
    print("hard descent (>5 m/s peak, secondary):", h.to_dict(), "\n")

# continuous metric among seeds where both completed
t = wide("time_to_ground_s").dropna()
d = (t[A] - t[B]).to_numpy()
lo, hi = boot(d)
print(f"time_to_ground_s  (n={len(t)} paired seeds, both completed)")
print(f"  {A}: {t[A].mean():.1f} +/- {t[A].std():.1f}   {B}: {t[B].mean():.1f} +/- {t[B].std():.1f}")
print(f"  paired diff ({A}-{B}): {d.mean():.2f} s, bootstrap 95% CI [{lo:.2f}, {hi:.2f}]")
print(f"  Cliff's delta: {cliffs(t[A].to_numpy(), t[B].to_numpy()):.2f}   "
      f"Mann-Whitney p={stats.mannwhitneyu(t[A], t[B]).pvalue:.2g}")
pvals["time_to_ground (Wilcoxon)"] = stats.wilcoxon(d).pvalue

# Holm correction over the family
order = sorted(pvals, key=pvals.get)
adj, run = {}, 0.0
for i, k in enumerate(order):
    run = max(run, min(1.0, (len(order) - i) * pvals[k]))
    adj[k] = run
print("\nHolm-adjusted p-values:")
for k in order:
    print(f"  {k}: raw={pvals[k]:.3g}  adjusted={adj[k]:.3g}")

# what is different about the bad seeds?
cols = [c for c in ("alt_at_fault_m", "t_inj_sim", "peak_down_ms", "impact_speed_ms", "end_offset_m") if c in df]
bad = df[(df.strategy == A) & df.fail].seed.tolist()
print(f"\n{A} failure seeds: {bad}")
x = df[(df.strategy == A)].set_index("seed")[cols]
print("failures:\n", x.loc[bad].round(2).to_string())
print("others (mean):\n", x.drop(bad).mean().round(2).to_string())
