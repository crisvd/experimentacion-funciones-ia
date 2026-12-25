"""Command line: python -m abtest <command>."""
from __future__ import annotations

import argparse
import json
import sys

from . import decision, pitfalls, report, stats, validation
from .scenarios import HELDOUT_SEED, worlds
from .sim import simulate, truth


def _dump(o) -> None:
    print(json.dumps(report._round(o), indent=2, default=float))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="abtest", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("power", help="sample size for a mean or a proportion")
    p.add_argument("--sd", type=float, help="standard deviation of the metric (means)")
    p.add_argument("--delta", type=float, required=True, help="absolute difference to detect")
    p.add_argument("--p0", type=float, help="control rate (proportions)")
    p.add_argument("--alpha", type=float, default=0.05)
    p.add_argument("--power", type=float, default=0.8)

    sub.add_parser("validate", help="empirical false-positive rate and power at the planned n")
    sub.add_parser("pitfalls", help="measure every classic mistake")
    sub.add_parser("calibrate", help="DEV: compare candidate decision-rule settings")
    sub.add_parser("freeze", help="write config/prereg.json and its lock from the DEV pilot")
    sub.add_parser("check-prereg", help="fail if prereg.json no longer matches prereg.lock")

    p = sub.add_parser("decide", help="simulate ONE finished experiment and apply the frozen rule")
    p.add_argument("--world", choices=sorted(worlds()), default="effective")
    p.add_argument("--seed", type=int, default=HELDOUT_SEED + 999_999)

    sub.add_parser("heldout", help="run the frozen rule over the held-out seeds")
    p = sub.add_parser("report", help="write reports/analysis.{json,md}")
    p.add_argument("--check", action="store_true", help="recompute and compare with the committed report")
    p.add_argument("--render", action="store_true", help="only re-render analysis.md from analysis.json")
    a = ap.parse_args(argv)

    try:
        if a.cmd == "power":
            if a.p0 is not None:
                n = stats.n_per_arm_prop(a.p0, a.p0 + a.delta, a.alpha, a.power)
            elif a.sd is not None:
                n = stats.n_per_arm_mean(a.sd, a.delta, a.alpha, a.power)
            else:
                ap.error("give --sd (a mean) or --p0 (a proportion)")
            print(f"n per arm = {n:,} (total {2 * n:,}), alpha={a.alpha}, power={a.power}")
        elif a.cmd == "validate":
            _dump(validation.validate())
        elif a.cmd == "pitfalls":
            _dump(pitfalls.run_all())
        elif a.cmd == "calibrate":
            _dump(validation.calibrate())
        elif a.cmd == "freeze":
            if decision.LOCK.exists():
                print("config/prereg.lock already exists: a frozen plan is not overwritten. "
                      "Delete both files deliberately if you really mean to re-plan.", file=sys.stderr)
                return 2
            _dump(validation.freeze())
        elif a.cmd == "check-prereg":
            decision.load_prereg()
            print("prereg.json matches prereg.lock")
        elif a.cmd == "decide":
            cfg = decision.load_prereg()
            sc = worlds()[a.world]
            d = simulate(sc, 2 * cfg["n_per_arm"], a.seed)
            res = decision.analyze(d, cfg)
            print(f"world={a.world} (true change {100 * truth(sc)['rel_change']:+.1f}%)")
            _dump(res)
        elif a.cmd == "heldout":
            _dump(validation.heldout())
        elif a.cmd == "report" and a.render:
            old = json.loads((report.REPORTS / "analysis.json").read_text(encoding="utf-8"))
            (report.REPORTS / "analysis.md").write_text(report.markdown(old) + "\n", encoding="utf-8")
            print("re-rendered reports/analysis.md")
        elif a.cmd == "report":
            fresh = report.compute()
            if a.check:
                old = json.loads((report.REPORTS / "analysis.json").read_text(encoding="utf-8"))
                bad = report.compare(fresh, old)
                if bad:
                    print("\n".join(bad[:30]), file=sys.stderr)
                    print(f"{len(bad)} differences from the committed report", file=sys.stderr)
                    return 1
                print("reports/analysis.json reproduces")
            else:
                report.write(fresh)
                print("wrote reports/analysis.json and reports/analysis.md")
    except decision.PreregError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
