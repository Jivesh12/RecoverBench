"""Supervisor time-to-empty estimator error on development seeds (101-110)."""
import json, glob
import pandas as pd

rows = []
for f in sorted(glob.glob("data/runs/battery_d*_supervisor_s1[01][0-9]_metrics.json")):
    d = json.load(open(f))
    if "decide_sim_s" not in d:
        continue
    D = float(d["run_id"].split("_d")[1].split("_")[0])
    g = pd.read_parquet(f"data/runs/{d['run_id']}_ulog.parquet")
    arm = g[g.stat_arming_state == 2].t_abs.iloc[0]
    t_empty = d.get("t_empty_after_fault_s") or 0.505 * D
    true_tte = d["t_inj_sim"] + t_empty - (arm + d["decide_sim_s"])
    rows.append(dict(D=D, decision=d.get("decision"), est=d.get("tte_est_s"), true=true_tte,
                     detect_delay=arm + d["detect_sim_s"] - d["t_inj_sim"],
                     brownout=d.get("brownout"), success=d.get("success")))
r = pd.DataFrame(rows)
r["err"] = r.est - r.true
r["ratio"] = r.est / r.true
print("runs analysed:", len(r))
print(r.groupby("D")[["detect_delay", "est", "true", "err", "ratio"]]
      .agg(["mean", "std", "min", "max"]).round(1).T.to_string())
print(r.groupby("D")[["brownout", "success"]].mean().round(2))
print(r.groupby(["D", "decision"]).size())
