"""Compare the public-input prediction to DOT annotations after inference."""
import argparse
import importlib.util
import json
from pathlib import Path

TASK = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("public_solver", TASK / "solution/solve.py")
solver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(solver)

# Load after the solver sets the BLAS thread count.
from build import FRAMES, distances, dump, last_hits, margins, positions
import numpy as np


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path, help="Extracted C04 directory")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    assets = TASK / "environment/assets"
    data = json.loads((assets / "calibration.json").read_bytes())
    files = [assets / "cam02" / f"{i:03d}.jpg" for i in range(len(FRAMES))]
    lights, radius = data["lights"], data["radius_px"]
    path = solver.track(data["first_frame_xy"], files)
    assert path.shape == (150, 225, 2) and np.isfinite(path).all()
    result = solver.render(path, lights, radius)

    # Only now consult the private source measurements and the stored matrix.
    uv = np.loadtxt(args.source / "coordinates/2d/frame000301_cam006.txt",
                    delimiter=",").reshape(15, 15, 2)
    assert np.all(np.diff(uv[:, :, 0], axis=1) > 0)
    assert np.all(np.diff(uv[:, :, 1], axis=0) > 0)
    xy = positions(args.source, "2d", 2)
    assert np.array_equal(xy[0].round(6), data["first_frame_xy"])
    for frame, file in zip(FRAMES, files, strict=True):
        original = args.source / "images/normal_view" / f"frame{frame:06d}_cam002.jpg"
        assert original.read_bytes() == file.read_bytes()
    measured, estimated = distances(xy, lights), distances(path, lights)
    colors, last, times = last_hits(measured, radius)
    predicted, pred_last, pred_times = last_hits(estimated, radius)
    assert result == {"dyed": predicted.reshape(15, 15).tolist()}
    ref = json.loads((TASK / "tests/gt.json").read_bytes())
    assert ref == {"dyed": colors.reshape(15, 15).tolist()}
    gap = margins(measured, colors, radius)
    est_gap = margins(estimated, predicted, radius)
    diff = np.linalg.norm(path[1:] - xy[1:], axis=-1)
    facts = {
        "camera_02_jpegs_identical": len(files),
        "uv_first_frame_rows_down_columns_right": True,
        "cells_correct": int(np.sum(colors == predicted)),
        "last_hit_frame_disagreements": int(np.sum(last != pred_last)),
        "per_light_ever_hit_disagreements": int(np.sum((times >= 0) != (pred_times >= 0))),
        "tracked_location_error_px_excluding_first_frame": dict(zip(
            ["median", "p95", "max"], np.percentile(diff, [50, 95, 100]).tolist())),
        "min_estimated_decision_margin_px": float(est_gap.min()),
        "max_error_of_per_light_minimum_distance_px": float(
            np.abs(measured.min(axis=0) - estimated.min(axis=0)).max()),
        "cells_closest_to_decision_boundary": [
            {"row": int(i // 15 + 1), "column": int(i % 15 + 1),
             "measured_color_id": int(colors[i]), "estimated_color_id": int(predicted[i]),
             "measured_last_hit": int(last[i]), "estimated_last_hit": int(pred_last[i]),
             "measured_margin_px": float(gap[i]), "estimated_margin_px": float(est_gap[i])}
            for i in np.argsort(gap)[:8]],
    }
    dump(args.output, facts)
    print(json.dumps(facts))
    assert result == ref


if __name__ == "__main__":
    main()
