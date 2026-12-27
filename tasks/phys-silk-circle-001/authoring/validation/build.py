"""Rebuild the public inputs and hidden labels from GMU DOT v29, C04.

Only an empty output directory is accepted. No reference solver is involved.
"""
import argparse
import csv
from itertools import product
import json
from pathlib import Path
from shutil import copyfile

import numpy as np
from scipy.spatial.transform import Rotation

FRAMES = range(301, 451)
LIGHTS = [
    {"color": "red", "id": 1, "center_xy": [460, 375]},
    {"color": "blue", "id": 2, "center_xy": [430, 790]},
    {"color": "green", "id": 3, "center_xy": [885, 565]},
    {"color": "yellow", "id": 4, "center_xy": [705, 855]},
]
RADIUS = 135


def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(data, indent=2) + "\n").encode("utf-8"))


def positions(src, dim, camera):
    paths = (src / "coordinates" / dim / f"frame{t:06d}_cam{camera:03d}.txt"
             for t in FRAMES)
    data = np.stack([np.loadtxt(path, delimiter=",") for path in paths])
    # The 2D annotations are at twice the resolution of the delivered JPEGs.
    return data / 2 if dim == "2d" else data


def project(src):
    """Project the camera-01 world points into the camera-02 image raster."""
    lines = (src / "cam_info/calib_info.txt").read_text().splitlines()
    raw, = [line.split(":")[1] for line in lines if line.startswith("cam002:")]
    values = [float(x) for x in raw.split()]
    fx, cx, cy, aspect, skew = values[:5]
    assert values[5:10] == [0] * 5 and values[-2:] == [1224, 1024]
    intrinsics = np.array([[fx, skew, cx], [0, fx * aspect, cy], [0, 0, 1]])
    rotation = Rotation.from_quat(np.roll(values[10:14], -1)).as_matrix()
    xyz = positions(src, "3d", 1) @ rotation.T + values[14:17]
    assert (xyz[..., 2] > 0).all()
    pixel = xyz @ intrinsics.T
    return pixel[..., :2] / pixel[..., 2:]


def distances(xy, lights=LIGHTS):
    """Frame x material point x light, with lights in consecutive ID order."""
    assert [light["id"] for light in lights] == [1, 2, 3, 4]
    centers = np.asarray([light["center_xy"] for light in lights])
    return np.linalg.norm(xy[:, :, None, :] - centers, axis=-1)


def last_hits(d, radius=RADIUS):
    inside = d <= radius
    assert np.all(inside.sum(axis=2) <= 1)
    # -1 denotes no hit. Public frame indices are zero based.
    times = np.where(inside, np.arange(len(d))[:, None, None], -1).max(axis=0)
    last = times.max(axis=1)
    color = np.where(last < 0, 0, times.argmax(axis=1) + 1)
    return color, last, times


def margins(d, color, radius=RADIUS):
    """Infimum independent radius change (L-infinity, pixels) to flip a label.

    For each colored point the worst case shrinks its winning light and grows
    all rivals. A sample protects the label while it stays in the winning disk
    and every rival stays out from that sample onward. The best such sample
    sets the margin. For a white point the nearest disk at any time suffices.
    """
    winner = np.arange(1, d.shape[-1] + 1) == color[:, None]
    depth = np.where(winner, radius - d, -np.inf).max(axis=-1)
    rival_gap = np.where(winner, np.inf, d - radius).min(axis=-1)
    future_gap = np.minimum.accumulate(rival_gap[::-1], axis=0)[::-1]
    protected = np.minimum(depth, future_gap).max(axis=0)
    return np.where(color == 0, future_gap[0], protected)


def baseline_errors(xy, colors, times):
    """Simple motion and temporal rules with privileged access to annotations."""
    design = np.c_[xy[0], np.ones(225)]
    affine = design @ (np.linalg.pinv(design) @ xy)
    translated = xy[0] + (xy - xy[0]).mean(axis=1, keepdims=True)
    anchors = [0, 30, 60, 90, 120, 149]
    interp = np.stack([np.interp(np.arange(len(xy)), anchors, x[anchors])
                       for x in xy.reshape(len(xy), -1).T], axis=1).reshape(xy.shape)

    # Fit the eight homography parameters from the four true corners per frame.
    corners = [0, 14, 210, 224]
    a = (xy[0] - 640) / 200
    b = (xy[:, corners] - 640) / 200
    points = np.c_[a, np.ones(225)]
    matrix = np.zeros((len(xy), 4, 2, 8))
    matrix[:, :, 0, :3] = points[corners]
    matrix[:, :, 1, 3:6] = points[corners]
    matrix[:, :, :, 6:] = -b[..., None] * a[corners, None, :]
    h = np.linalg.solve(matrix.reshape(-1, 8, 8), b.reshape(-1, 8, 1))
    numerator = points @ h[:, :6].reshape(-1, 2, 3).transpose(0, 2, 1)
    planar = 640 + 200 * numerator / (1 + a @ h[:, 6:])
    assert np.allclose(planar[:, corners], xy[:, corners], atol=1e-6, rtol=0)

    paths = {"first_frame": xy[:1], "last_frame": xy[-1:], "endpoints": xy[[0, -1]],
             "first_hit": xy[::-1], "translation": translated, "affine": affine,
             "four_corner_homography": planar, "linear_six_anchors": interp}
    errors = {key: int(np.sum(last_hits(distances(path))[0] != colors))
              for key, path in paths.items()}
    by_id = np.where(times >= 0, np.arange(1, 5), 0).max(axis=1)
    errors["highest_id_ever_hit"] = int(np.sum(by_id != colors))
    return errors


def measurements(xy, projected, folder):
    assert xy.shape == projected.shape == (150, 225, 2)
    assert np.isfinite(xy).all() and np.isfinite(projected).all()
    d, p = distances(xy), distances(projected)
    color, last, times = last_hits(d)
    recolor, relast, retimes = last_hits(p)
    assert np.array_equal(color, recolor)
    gap, regap = margins(d, color), margins(p, recolor)
    hits = (times >= 0).sum(axis=1)
    perturbations = []
    for deltas in product([-3, 3], repeat=4):
        radii = RADIUS + np.asarray(deltas)
        perturbed, _, _ = last_hits(d, radii)
        reprojected, _, _ = last_hits(p, radii)
        perturbations.append({
            "radii_px_by_id": radii.tolist(),
            "changed_cells_2d": int(np.sum(perturbed != color)),
            "changed_cells_reprojected": int(np.sum(reprojected != recolor)),
        })

    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "closest.csv").open("w", encoding="ascii", newline="") as f:
        table = csv.writer(f, lineterminator="\n")
        columns = ("closest_frame", "min_px", "last_hit", "reprojected_min_px",
                   "reprojected_last_hit")
        table.writerow(["row", "column", "color_id", "last_hit", "reprojected_color_id",
                        "reprojected_last_hit", "decision_margin_px", "reprojected_margin_px",
                        *[f"{name}_{field}" for name in (light["color"] for light in LIGHTS)
                          for field in columns]])
        for i in range(len(color)):
            row = [i // 15 + 1, i % 15 + 1, color[i], last[i], recolor[i], relast[i],
                   f"{gap[i]:.6f}", f"{regap[i]:.6f}"]
            for j in range(len(LIGHTS)):
                row.extend([d[:, i, j].argmin(), f"{d[:, i, j].min():.6f}", times[i, j],
                            f"{p[:, i, j].min():.6f}", retimes[i, j]])
            table.writerow(row)

    facts = {
        "n_frames": len(xy), "dots": len(color),
        "final_counts": dict(zip(["white"] + [light["color"] for light in LIGHTS],
                                 np.bincount(color, minlength=5).tolist())),
        "ever_hit": int(np.sum(hits > 0)),
        "distinct_lights_per_point_histogram_0_to_4": np.bincount(hits, minlength=5).tolist(),
        "last_hit_on_final_frame": int(np.sum(last == len(xy) - 1)),
        "last_hit_on_interior_frame": int(np.sum((last > 0) & (last < len(xy) - 1))),
        "last_hit_on_first_frame": int(np.sum(last == 0)),
        "min_single_exposure_gap_px": float(abs(d - RADIUS).min()),
        "min_per_light_ever_hit_margin_px": float(abs(d.min(axis=0) - RADIUS).min()),
        "min_decision_margin_px": float(gap.min()),
        "min_reprojected_single_exposure_gap_px": float(abs(p - RADIUS).min()),
        "min_reprojected_per_light_ever_hit_margin_px": float(abs(p.min(axis=0) - RADIUS).min()),
        "min_reprojected_decision_margin_px": float(regap.min()),
        "reprojection_disagreements": int(np.sum(recolor != color)),
        "reprojection_last_hit_frame_disagreements": int(np.sum(relast != last)),
        "errors": baseline_errors(xy, color, times),
        "radius_perturbations": perturbations,
    }
    return {"dyed": color.reshape(15, 15).tolist()}, facts


def materialize(src, output):
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise FileExistsError(f"Expected an empty destination: {output}")
    assets = output / "environment/assets"
    images = assets / "cam02"
    images.mkdir(parents=True)
    for idx, t in enumerate(FRAMES):
        raw = src / "images/normal_view" / f"frame{t:06d}_cam002.jpg"
        copyfile(raw, images / f"{idx:03d}.jpg")
    xy = positions(src, "2d", 2)
    dump(assets / "calibration.json", {"lights": LIGHTS, "radius_px": RADIUS,
                                       "first_frame_xy": xy[0].round(6).tolist()})

    folder = output / "authoring/validation"
    labels, facts = measurements(xy, project(src), folder)
    dump(output / "tests/gt.json", labels)
    facts["assets_bytes"] = sum(f.stat().st_size for f in assets.rglob("*") if f.is_file())
    assert facts["assets_bytes"] <= 30_000_000
    dump(folder / "measurements.json", facts)
    print(json.dumps(facts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path, help="Extracted C04 directory")
    parser.add_argument("output", type=Path, help="Empty scratch directory")
    options = parser.parse_args()
    materialize(options.source, options.output)
