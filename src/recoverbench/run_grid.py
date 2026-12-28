"""Run scenario x seed grid. Resumable. Writes data/results.csv."""
import argparse, json, subprocess, sys
from pathlib import Path
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "src/recoverbench/run.py"
DEFAULT = ["scenarios/gps_loss_01.yaml", "scenarios/gps_loss_landnow_01.yaml"]


def parse_seeds(s):
    a, _, b = s.partition("-")
    return list(range(int(a), int(b or a) + 1))


def run_one(path, seed, tmp_dir):
    s = yaml.safe_load(open(ROOT / path))
    assert all(k in s for k in ("id", "seed", "strategy")), "unexpected scenario schema"
    s["seed"] = seed
    tmp = tmp_dir / f"{Path(path).stem}_s{seed}.yaml"
    tmp.write_text(yaml.safe_dump(s))
    run_id = f"{s['id']}_{s['strategy']}_s{seed}"
    mj = ROOT / "data/runs" / f"{run_id}_metrics.json"
    if mj.exists():
        cached = json.load(open(mj))
        if "error" not in cached:
            return cached, s, "cached"
        mj.unlink()
    for attempt in (1, 2):
        p = subprocess.run([sys.executable, str(RUN), str(tmp)], cwd=ROOT,
                           capture_output=True, text=True)
        if mj.exists():
            out = json.load(open(mj))
            if "error" not in out or attempt == 2:
                return out, s, "ran"
            mj.unlink()
        print(f"  attempt {attempt} failed: {p.stderr.strip().splitlines()[-1:]}", flush=True)
        subprocess.run(["docker", "rm", "-f", "px4"], capture_output=True)
    return {"run_id": run_id, "result": "error"}, s, "error"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="1-3")
    ap.add_argument("--scenarios", nargs="+", default=DEFAULT)
    ap.add_argument("--out", default="data/results.csv")
    a = ap.parse_args()
    tmp_dir = ROOT / "data/tmp_scenarios"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(["docker", "rm", "-f", "px4"], capture_output=True)
    rows = []
    seeds = parse_seeds(a.seeds)
    total = len(seeds) * len(a.scenarios)
    for seed in seeds:                       # seed outermost: pairs finish together
        for path in a.scenarios:
            m, s, how = run_one(path, seed, tmp_dir)
            row = {k: v for k, v in m.items() if isinstance(v, (int, float, str, bool, type(None)))}
            row.update(scenario=s["id"], strategy=s["strategy"], seed=seed)
            rows.append(row)
            pd.DataFrame(rows).to_csv(ROOT / a.out, index=False)
            print(f"[{len(rows)}/{total}] {row.get('run_id')} {how}: {row.get('result')} "
                  f"crash={row.get('crash')} t={row.get('time_to_ground_s')}", flush=True)


if __name__ == "__main__":
    main()
