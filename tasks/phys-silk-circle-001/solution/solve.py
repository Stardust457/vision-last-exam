"""Fit a deforming lattice to weak intensity traces in the side camera."""
import argparse
import json
import os
from pathlib import Path

# Avoid parallel BLAS overhead for small 225-by-225 normal equations.
for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"

import numpy as np
from PIL import Image
from scipy.linalg import solve
from scipy.ndimage import gaussian_filter, map_coordinates, minimum_filter


def bending_matrix(n):
    """Thin-plate bending energy for a square grid with free boundaries."""
    eye = np.eye(n)
    d1 = np.diff(eye, axis=0)
    d2 = np.diff(eye, n=2, axis=0)
    h = np.vstack((np.kron(d2, eye), np.kron(eye, d2),
                   np.sqrt(2) * np.kron(d1, d1)))
    return h.T @ h


def point_response(rgb):
    # The fluorescent material leaves weak traces in ordinary light. The
    # fabric is brighter than its background. Exclude the high-contrast rim.
    y = (0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] +
         0.114 * rgb[:, :, 2]).astype(np.float32)
    band = gaussian_filter(y, 1.5) - gaussian_filter(y, 5.0)
    return np.maximum(band, 0) * (minimum_filter(y, size=17) > 50)


def local_centers(xy, response, prior, sigma, temperature):
    """Soft maximum in a 21-pixel window with a Gaussian spatial prior."""
    yy, xx = np.mgrid[-10:11, -10:11]
    offsets = np.stack([xx, yy], axis=-1).reshape(-1, 2)
    q = xy[:, None, :] + offsets[None, :, :]
    value = map_coordinates(response, np.moveaxis(q[..., ::-1], 2, 0),
                            order=1, mode="constant")
    weight = np.expm1(np.clip(value / temperature, 0, 8))
    weight *= np.exp(-np.sum(offsets**2, axis=1) / (2 * sigma**2))
    mass = weight.sum(axis=1)
    center = xy + (weight @ offsets) / (mass[:, None] + 1e-12)
    confidence = np.clip(mass / (6 * np.pi * sigma**2), 0.01, 1.0)
    return center, confidence * prior


def track(initial, images, *, temperature=0.66, inertia=0.03, bending=1.5,
          shape=0.25):
    """Track the material in side-image coordinates using only public inputs."""
    n = 15
    p0 = np.asarray(initial, dtype=float).reshape(n * n, 2)
    penalty = bending_matrix(n)
    rows, cols = np.indices((n, n)).reshape(2, -1)
    # The two alternating dyes have unequal contrast, measurable at frame 1.
    prior = np.where((rows + cols) % 2 == 0, 1.0, 0.2)
    # The thin edge points are inferred from the deformation of the interior.
    prior[(rows == 0) | (cols == 0) | (rows == n - 1) | (cols == n - 1)] = 0
    velocity = np.zeros_like(p0)
    history = [p0]
    for path in images[1:]:
        with Image.open(path) as image:
            response = point_response(np.asarray(image.convert("RGB")))
        previous = history[-1]
        prediction = previous + velocity
        xy = prediction.copy()
        # Penalize bending of the velocity correction and of the displacement
        # from the first grid. Both penalties leave global affine motion free.
        for sigma in [5.5, 4.0, 3.5, 3.0]:
            centers, w = local_centers(xy, response, prior, sigma, temperature)
            matrix = (bending + shape) * penalty + np.diag(w + inertia)
            right = (w[:, None] * (centers - prediction) -
                     shape * penalty @ (prediction - p0))
            xy = prediction + solve(matrix, right, assume_a="pos")
        velocity = solve(np.eye(n * n) + 1.5 * penalty, xy - previous,
                         assume_a="pos")
        history.append(xy)
    return np.stack(history)


def render(trajectory, lights, radius):
    """Accumulate the most recent exposure of each fixed material identity."""
    centers = np.array([light["center_xy"] for light in lights])
    codes = np.array([light["id"] for light in lights], dtype=int)
    state = np.zeros(225, dtype=int)
    for points in trajectory:
        squared = np.sum((points[:, None, :] - centers[None, :, :])**2, axis=2)
        dots, lamps = np.nonzero(squared <= radius**2)
        state[dots] = codes[lamps]
    return {"dyed": state.reshape(15, 15).tolist()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    calibration = json.loads((args.workspace / "calibration.json").read_text())
    frames = [args.workspace / "cam02" / f"{i:03d}.jpg" for i in range(150)]
    if not all(path.is_file() for path in frames):
        raise ValueError("Expected 150 side frames")
    trajectory = track(calibration["first_frame_xy"], frames)
    answer = render(trajectory, calibration["lights"], calibration["radius_px"])
    args.output.write_text(json.dumps(answer) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
