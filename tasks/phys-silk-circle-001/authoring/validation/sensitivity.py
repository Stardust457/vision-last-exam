"""Perturb the public-input tracker without consulting any hidden labels."""
import argparse
import importlib.util
import json
from pathlib import Path

TASK = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("public_solver", TASK / "solution/solve.py")
solver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(solver)

# Load after the solver sets the BLAS thread count.
from build import distances, dump, last_hits, margins
import numpy as np


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", type=Path, default=TASK / "environment/assets")
    parser.add_argument("--output", type=Path, default=Path("sensitivity-rerun.json"))
    args = parser.parse_args()
    data = json.loads((args.workspace / "calibration.json").read_bytes())
    frames = [args.workspace / "cam02" / f"{i:03d}.jpg" for i in range(150)]
    lights, radius = data["lights"], data["radius_px"]
    options = [{}, {"temperature": 0.60}, {"temperature": 0.72}, {"shape": 0.20},
               {"shape": 0.30}, {"bending": 1.25}, {"bending": 1.75},
               {"inertia": 0.02}, {"inertia": 0.04}]
    trials = []
    for parameters in options:
        points = solver.track(data["first_frame_xy"], frames, **parameters)
        assert points.shape == (150, 225, 2) and np.isfinite(points).all()
        result = solver.render(points, lights, radius)
        d = distances(points, lights)
        colors, last, _ = last_hits(d, radius)
        assert result == {"dyed": colors.reshape(15, 15).tolist()}
        if not parameters:
            baseline, baseline_times = colors, last
        row = {
            "changes_to_defaults": parameters,
            "different_cells_vs_default": int(np.sum(colors != baseline)),
            "different_last_hit_frames_vs_default": int(np.sum(last != baseline_times)),
            "estimated_min_decision_margin_px": float(margins(d, colors, radius).min()),
        }
        print(row, flush=True)
        trials.append(row)
    dump(args.output, trials)


if __name__ == "__main__":
    main()
