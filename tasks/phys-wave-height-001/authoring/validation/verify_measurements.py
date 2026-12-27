"""Recheck the published tables and image sensitivity. Writes no files."""
import argparse
import json
import runpy
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.signal import fftconvolve

HERE = Path(__file__).resolve().parent
TASK = HERE.parents[1]
ASSETS = TASK / "environment" / "assets"
SOLVER = runpy.run_path(str(TASK / "solution" / "solve.py"))
CAL = json.loads((ASSETS / "calibration.json").read_text(encoding="utf-8"))
GT = json.loads((TASK / "tests" / "gt.json").read_text(encoding="utf-8"))
ALIGN = json.loads((HERE / "alignment.json").read_text(encoding="utf-8"))
FRAMES = np.arange(1332, 1338)


def peak(levels):
    spans = np.ptp(levels, axis=1)
    i = int(spans.argmax())
    return (i, int(levels[i].argmax() + 1), int(levels[i].argmin() + 1)), spans[i]


def compare_peak(levels, record):
    ids, value = peak(levels)
    assert ids == tuple(record[k] for k in ("frame", "highest_point", "lowest_point"))
    np.testing.assert_allclose(value, record["height_difference_mm"], atol=1e-7, rtol=0)


def features(tiles, cal):
    return np.stack([SOLVER["sensor_features"](tile, cal) for tile in tiles])


def check_branch(observed):
    # Reconstruct the pose as in the solver. Both projected components
    # are affine in slope m, so the sign of the angle derivative is fixed.
    f = CAL["lens_mm"] * 1000 / CAL["pixel_pitch_um"]
    u, v = CAL["principal_point_px"]
    k = np.array([[f, 0, u], [0, f, v], [0, 0, 1]])
    e = np.linalg.solve(k, CAL["world_cm_to_pixel"])
    left, _, right = np.linalg.svd(e[:, :2], full_matrices=False)
    axes = left @ right
    rotation = np.column_stack([axes, -np.cross(*axes.T)])
    center = -rotation.T @ e[:, 2] / np.linalg.norm(e[:, :2], axis=0).mean()
    x, r = SOLVER["sampling"](CAL)
    transverse = r - center[1]
    a, c = (rotation[:2, :2] @ np.stack([transverse.ravel(), (center[0] - x).ravel()]))
    b, d = rotation[:2, 1:3] @ np.stack([np.full(x.size, center[2]), transverse.ravel()])
    assert np.all(a + 0.2 * np.abs(b) < 0)
    assert np.all(b * c - a * d > 0)
    response = SOLVER["angle_response"](CAL)
    target = observed - CAL["reference_rad"] + response(0)
    assert np.all((response(-0.2) < target) & (target < response(0.2)))


def image_checks(angles, recorded):
    tiles = []
    for i in range(6):
        with Image.open(ASSETS / "frames" / f"frame_{i:02}.tiff") as im:
            tiles.append(SOLVER["pool"](np.asarray(im)))
    observed = features(tiles, CAL)
    np.testing.assert_allclose(observed, angles, atol=1e-6, rtol=0)
    check_branch(observed)
    levels = SOLVER["estimate"](observed, CAL)
    ids, base = peak(levels)
    assert ids == peak(recorded)[0]
    for op in (np.argmax, np.argmin):
        np.testing.assert_array_equal(op(levels, axis=1), op(recorded, axis=1))
    print("Measured spans (mm)", np.ptp(recorded, axis=1))
    print("Estimated spans (mm)", np.ptp(levels, axis=1))
    print("Reference at peak", ids, round(base, 4))
    assert abs(round(base, 4) - GT["height_difference_mm"]) <= 1.0

    # Translate the projected points and recompute both sampling and camera pose.
    for length in (0.5, 1.57):
        for du, dv in ((length, 0), (-length, 0), (0, length), (0, -length)):
            hom = np.array(CAL["world_cm_to_pixel"])
            hom[:2] += np.array([[du], [dv]]) * hom[2]
            cal = dict(CAL, world_cm_to_pixel=hom.tolist())
            result = SOLVER["estimate"](features(tiles, cal), cal)
            labels, gap = peak(result)
            print(f"Shift ({du:+.2f},{dv:+.2f}) px", labels, f"{gap:.6f} mm")

    # Each channel mean uses 64 distinct 8-bit samples. Simulate the mean
    # quantization residual per block, without resizing or re-encoding the TIFFs.
    rng = np.random.default_rng(142)
    gaps = []
    for _ in range(16):
        simulated = []
        for tile in tiles:
            residual = rng.random((*tile.shape, 64), dtype=np.float32) - 0.5
            simulated.append(tile + residual.mean(axis=-1))
        labels, gap = peak(SOLVER["estimate"](features(simulated, CAL), CAL))
        assert labels == ids
        gaps.append(gap)
    print(f"16 quantization trials (mm) {min(gaps):.6f} to {max(gaps):.6f}")
    print(f"Largest change (mm) {max(abs(np.array(gaps) - base)):.6f}")


def offset_curve(ref, gauges):
    """Mean signed Pearson correlation over seven intervals for every lag."""
    n = len(ref)
    z = (ref - ref.mean(axis=0)) / ref.std(axis=0)
    diffs = np.diff(gauges, axis=1)

    def sums(x):
        cs = np.vstack([np.zeros((1, 7)), x.cumsum(axis=0)])
        return cs[n:] - cs[:-n]

    # For each phase, compute four-reading means and slide the reference
    # over the resulting 32 Hz signal. Retain lags covering all 6,400 frames.
    phases = []
    for phase in range(4):
        count = (len(diffs) - phase) // 4
        a = diffs[phase:phase + 4 * count].reshape(count, 4, 7).mean(axis=1)
        cross = fftconvolve(a, z[::-1], mode="valid", axes=0)
        norms = np.sqrt(n * sums(a * a) - sums(a) ** 2)
        phases.append((cross / norms).mean(axis=1))
    start = 225 * 4
    return np.column_stack(phases).ravel()[start:start + len(gauges) - 6400 * 4 + 1]


def gauge_checks(path, angles, recorded):
    gauges = 1000 * np.loadtxt(path, skiprows=5, usecols=range(1, 9))
    assert gauges.shape == (41695, 8) and np.isfinite(gauges).all()
    scores = offset_curve(angles[:482, 1:], gauges)
    d = int(scores.argmin())
    assert len(scores) == 16096 and d == ALIGN["offset_samples"]
    np.testing.assert_allclose(scores[d], ALIGN["mean_correlation"], atol=1e-9)

    def means(frames, lag):
        return gauges[4 * frames[:, None] + lag + np.arange(4)].mean(axis=1)

    np.testing.assert_allclose(means(FRAMES, d), recorded, atol=1e-7, rtol=0)
    for row in ALIGN["sensitivity"]:
        lag = row["offset"]
        levels = means(FRAMES, lag)
        compare_peak(levels, row)
        np.testing.assert_allclose(scores[lag], row["correlation"], atol=1e-9)
        best = np.sort(np.ptp(levels, axis=1))
        print(f"Lag {lag:5d} r={scores[lag]:.6f}", peak(levels),
              f"lead={best[-1] - best[-2]:.7f} mm")

    # Use the published nonlinear solver on the first six frames of each
    # screened ten-frame window. Exclude the entire selected window.
    pool = angles[482:].reshape(70, 10, 8)
    others = pool[pool[:, 0, 0] != FRAMES[0], :6].reshape(-1, 8)
    assert len(others) == 69 * 6
    predictions = SOLVER["estimate"](others[:, 1:].astype(np.float32), CAL)
    measurements = means(others[:, 0].astype(int), d)
    exact, errors = [], []
    for pred, truth in zip(predictions.reshape(-1, 6, 8), measurements.reshape(-1, 6, 8)):
        ids, gap = peak(pred)
        target, measured = peak(truth)
        exact.append(ids == target)
        errors.append(abs(round(gap, 4) - measured))
    within = np.array(errors) <= 1.0
    print("Other windows", len(exact), "exact labels", sum(exact),
          "gap within 1 mm", int(within.sum()), "both", int((within & exact).sum()))
    print(f"Gap MAE {np.mean(errors):.6f} mm, median {np.median(errors):.6f} mm")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gauges", type=Path, help="Original 128 Hz gauge text file")
    args = parser.parse_args()
    angles = np.loadtxt(HERE / "angles.csv", delimiter=",", skiprows=1)
    expected = np.r_[225:707, 1022:1722]
    np.testing.assert_array_equal(angles[:, 0], expected)
    reference = angles[:482, 1:].astype(np.float32).mean(axis=0)
    np.testing.assert_allclose(reference, CAL["reference_rad"], rtol=0, atol=1e-6)
    table = np.loadtxt(HERE / "gauge_check.csv", delimiter=",", skiprows=1)
    np.testing.assert_array_equal(table[:, 0], np.arange(6))
    np.testing.assert_array_equal(table[:, 1], FRAMES)
    np.testing.assert_array_equal(table[:, 2], 4 * FRAMES + ALIGN["offset_samples"])
    assert table[0, 2] == ALIGN["first_zero_based_data_row"]
    recorded = table[:, 3:11]
    np.testing.assert_array_equal(table[:, 11], recorded.argmax(axis=1) + 1)
    np.testing.assert_array_equal(table[:, 12], recorded.argmin(axis=1) + 1)
    np.testing.assert_allclose(table[:, 13], np.ptp(recorded, axis=1), rtol=0, atol=1e-7)
    compare_peak(recorded, GT)
    image_checks(angles[np.isin(angles[:, 0], FRAMES), 1:], recorded)
    if args.gauges:
        gauge_checks(args.gauges, angles, recorded)


if __name__ == "__main__":
    main()
