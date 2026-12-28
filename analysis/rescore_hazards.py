"""Add hazard metrics + success to metrics JSONs that lack them (native, land_now).
Validated first against land_det runs, whose stored hazard metrics are known-good."""
import glob, json, os, sys
import pandas as pd
from recoverbench.scenario import load
from recoverbench.hazards import layout_for
from recoverbench.run import finish_row

LEVELS = (90, 120, 150)
_side = {}


def parse(rid):
    return int(rid.split("_d")[1].split("_")[0]), int(rid.rsplit("_s", 1)[1])


def side_for(D):
    if D not in _side:
        sc = load(f"scenarios/battery_d{D}_native.yaml")
        _side[D] = getattr(sc, "mission", sc).side_m
    return _side[D]


def runs():
    for f in sorted(glob.glob("data/runs/battery_d*_metrics.json")):
        d = json.load(open(f))
        try:
            D, seed = parse(d["run_id"])
        except Exception:
            continue
        if D in LEVELS and seed <= 30 and os.path.exists(f.replace("_metrics.json", "_ulog.parquet")):
            yield f, d


def rescore(f, d, off):
    D, seed = parse(d["run_id"])
    g = pd.read_parquet(f.replace("_metrics.json", "_ulog.parquet"))
    row = dict(d)
    out = finish_row(row, g, layout_for(seed + off, side_for(D)))
    return out if isinstance(out, dict) else row


ref = [(f, d) for f, d in runs() if d["strategy"] == "land_det" and d.get("success") is not None]
print(len(ref), "land_det reference runs")
if not ref:
    sys.exit("no reference runs found - stopping")
best = None
for off in (0, 10000):
    ok = sum(all(bool(rescore(f, d, off).get(k)) == bool(d.get(k))
                 for k in ("touchdown_in_noland", "nofly_violation", "success")) for f, d in ref)
    print(f"layout offset {off}: {ok}/{len(ref)} match")
    if best is None or ok > best[1]:
        best = (off, ok)
if best[1] < len(ref):
    sys.exit("validation FAILED - nothing written")
off = best[0]

n = bad = 0
for f, d in runs():
    if d["strategy"] in ("native", "land_now") and d.get("success") is None:
        try:
            s = json.dumps(rescore(f, d, off), indent=1,
                           default=lambda o: o.item() if hasattr(o, "item") else str(o))
            with open(f, "w") as fh:
                fh.write(s)
            n += 1
        except Exception as e:
            bad += 1
            print("FAILED", f, repr(e))
print(f"rescored {n}, failed {bad}")
