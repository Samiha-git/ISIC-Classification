"""Command-line calibration:
python scripts/calibrate.py --file test.xlsx --desc description --code expert_code --revision Rev.5 \
       [--language en] [--semantic] [--no-notes] [--holdout] [--target 0.95] [--save]"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import core.classification_engine as ce  # noqa: E402
from core import calibration as cal  # noqa: E402
from core.classification_engine import ClassificationEngine  # noqa: E402
from utils.file_handler import read_dataset  # noqa: E402


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--file", required=True)
    a.add_argument("--desc", required=True)
    a.add_argument("--code", required=True)
    a.add_argument("--revision", default="Rev.5")
    a.add_argument("--language", default="en")
    a.add_argument("--semantic", action="store_true")
    a.add_argument("--no-notes", action="store_true")
    a.add_argument("--holdout", action="store_true", help="calibrate on a random half, report on the other")
    a.add_argument("--target", type=float, default=0.95)
    a.add_argument("--target-medium", type=float, default=0.80)
    a.add_argument("--save", action="store_true", help="write data/calibration.json")
    x = a.parse_args()
    df = read_dataset(x.file)
    eng = ClassificationEngine.from_db(x.revision, semantic="auto" if x.semantic else "off", use_notes=not x.no_notes)
    d, excluded = cal.evaluate_detailed(eng, df, x.desc, x.code, x.language)
    print(f"Usable records: {len(d)} (excluded: {excluded} with an expert code that is not a class of {x.revision})")
    print(f"Semantic layer: {'on' if eng.semantic_enabled else 'off'}")
    dev, test = cal.split_dev_test(d) if x.holdout else (d, None)
    fmt = lambda m: {k: (round(v, 3) if isinstance(v, float) else v) for k, v in m.items()}
    print("\nCurrent thresholds", ce.current_thresholds())
    print("Metrics (calibration set):", fmt(cal.metrics(dev)))
    t = ce.current_thresholds()
    print(cal.confidence_table(dev, t["high_score"], t["high_margin"], t["medium_score"], t["min_score"]).to_string(index=False))
    rec = cal.recommend(dev, x.target, x.target_medium)
    print("\nRecommendation:", rec["high"], rec["medium"])
    for n in rec["notes"]:
        print(" -", n)
    new = dict(t)
    if rec["high"]:
        new.update(high_score=rec["high"]["high_score"], high_margin=rec["high"]["high_margin"])
    if rec["medium"]:
        new["medium_score"] = rec["medium"]["medium_score"]
    if test is not None and len(test):
        print("\nHold-out (unseen) metrics:", fmt(cal.metrics(test)))
        print("High precision on hold-out at current:", cal.high_precision(test, t["high_score"], t["high_margin"]),
              "| at recommended:", cal.high_precision(test, new["high_score"], new["high_margin"]))
    if x.save:
        cal.save_thresholds(new, {"file": Path(x.file).name, "n_records": len(d), "holdout": x.holdout,
                                  "semantic": eng.semantic_enabled, "notes": not x.no_notes, "revision": x.revision})
        print("\nSaved to", ce.CALIBRATION_FILE)


if __name__ == "__main__":
    main()
