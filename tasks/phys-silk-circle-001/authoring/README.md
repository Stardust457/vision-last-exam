# Light on silk

The camera sees a moving fabric. The answer is a pattern on the fabric itself. A mark that crosses two light disks remembers the second color even if it moves out of view of those lights. In this recording, adjacent marks (row 2, columns 14 and 15) both meet red and blue. One finishes blue and its neighbor finishes red. Rows and columns here are one-based.

## Task and evidence

The primary capability is **II. Hyper-Capacity**. The solver has to maintain material identities through nonrigid motion and combine many weak observations. The ordinary-light images also test fine perception. The source benchmark measures how accurately algorithms recover surface correspondences. This task asks for the final state of a virtual coloring process. It scores neither point trajectories nor the time of a contact.

The source is [GMU DOT v29](https://doi.org/10.13021/ORC2020/XXLVXM), C04, camera 02, exposures 301 through 450. The [capture paper](https://arxiv.org/abs/2308.13678) describes the fluorescent markers, paired lighting and correspondence estimation. See [NOTICE](../NOTICE) for attribution and licensing. All 150 JPEGs are byte-identical to the source. Their new names subtract 301 from the source frame numbers. No light or residual color was drawn on the fabric.

The public calibration contains the four circle centers and IDs, their radius and the 225 initial positions in source grid order. Each 2D annotation coordinate is divided by two to match the 1224 by 1024 raster. The initial centers are rounded to six decimals for distribution. No later positions are given. Camera 06's initial coordinate table checks the material-grid order during authoring only.

## Reference labels

[build.py](validation/build.py) uses all 150 full-precision camera-02 measurement tables. For each mark and disk it finds the greatest sampled frame index whose distance is at most 135 pixels. A missing hit has index −1. If all four indices are −1 the mark stays white. Otherwise the greatest index identifies the final color uniquely since the disks are disjoint.

The resulting counts are 46 white, 46 red, 14 blue, 72 green and 47 yellow. Exactly 23 marks encounter two different colors. Projecting DOT's 3D tracks with the supplied camera calibration agrees on every final color. The source tracks share a capture and reconstruction pipeline. This cross-check verifies coordinate consistency. It is not an independent recording. The two paths differ on 13 final exposure indices, which do not affect scoring.

## Why the answer is recoverable

Camera 02 retains faint brightness differences at the marked sites. On the initial interior lattice, the two alternating marker types have different contrast. The [reference solver](../solution/solve.py) predicts motion, searches locally for intensity peaks using a difference of Gaussians, and fits a smooth displacement field to the whole grid. It extrapolates the edges from the interior. The first grid fixes the identities. A forward pass updates a color vector whenever a mark enters a disk.

The solver receives only the public files. Its [comparison to DOT](validation/comparison.json) gives 225 correct colors. Excluding initialization, the median localization error is 1.86 pixels and the 95th percentile is 16.89 pixels. The estimated last contact frame differs for 21 marks. The eight individual [tracker parameter changes](validation/sensitivity.json) preserve the final matrix. These results describe this recording only.

## Selection and robustness

An earlier six-camera, single-disk version was solved in a separate trial. The current version removes the auxiliary views and replaces the single permanent stain with four persistent, overwritable colors. We examined candidate placements using DOT measurements, an existing ordinary-light tracker and simplified motion models. We selected disjoint disks with robust decisions, contacts in both color orders, and measurable errors from rigid or planar approximations. The geometry and labels were fixed before both blind trials of this version. The tracker check therefore establishes feasibility on a selected case. It does not estimate accuracy on unseen scenes.

A particular exposure can be as close as 0.0019 pixels to a circle boundary. A different contact often preserves the same final color. For a colored mark, shrink its winning disk and expand the other disks by the same amount. The color is protected while some winning sample remains inside and every competing disk stays clear from that sample onward. For a white mark, the closest approach to any disk determines the margin. Taking the least margin over all marks gives **3.2314 pixels** for the 2D labels. All 16 independent ±3 px radius combinations preserve them. The 3D projection has a smaller 2.4204 px margin. Eight of those perturbed configurations change one projected label. At the specified radius the two sets of labels agree.

| Diagnostic using source positions | Incorrect cells out of 225 |
| --- | ---: |
| Use the first exposure alone | 103 |
| Use the last exposure alone | 79 |
| Use both endpoints | 59 |
| Keep the first color | 10 |
| Choose the largest ID ever seen | 10 |
| Translate by the true centroid shift | 7 |
| Fit one affine transform to all points per frame | 8 |
| Fit a homography to the four true corners per frame | 10 |
| Interpolate between frames 000, 030, 060, 090, 120 and 149 | 22 |

These diagnostics use privileged coordinates to isolate specific simplifying assumptions. [Per-mark distances and final hits](validation/closest.csv) and [aggregate measurements](validation/measurements.json) are included.

## Blind trials

| Agent | Result | Evidence |
| --- | --- | --- |
| GPT-6.3 Astra xhigh | 1, all 225 colors correct | [Submitted matrix and intermediate results](astra-xhigh/README.md) |
| Claude Opus 5.6, xhigh requested | 0 at the 90-minute comparison cutoff, no submission | [Clock checks, interrupted run and conditional errors](opus-xhigh/README.md) |

The Opus tracker saved before the cutoff would have overwritten two marks with incorrect colors at the last frame if used unchanged.

## Reproduction

Set `T` to this task's absolute path and work in an empty scratch directory. Use Python 3.11 and the packages in the Dockerfile. Only the optional acquisition step needs network access and `requests`. Alternatively, extract C04 from the cited C01-10.zip archive. The helper uses byte ranges specific to release file 3425.

```bash
python -B "$T/authoring/validation/fetch.py"
python -B "$T/authoring/validation/build.py" C04 rebuilt
python -B "$T/authoring/validation/compare.py" C04 comparison.json
python -B "$T/authoring/validation/sensitivity.py" --output sensitivity.json
python -I -B "$T/authoring/validation/test_grader.py"
python -I -B "$T/solution/solve.py" --workspace "$T/environment/assets" --output answer.json
python -I -B "$T/tests/evaluate.py" --gt "$T/tests/gt.json" --pred answer.json --report report.json --reward reward.txt
```

The verifier accepts only the specified JSON object with 225 literal integer entries. Every cell must match. The local trajectory comparison and parameter sensitivity runs used Python 3.11.8, NumPy 1.24.2, SciPy 1.14.0 and Pillow 10.2.0. The Docker oracle ran with the versions in the task Dockerfile and independently scored 1. AI tools assisted with task design, implementation, validation and writing. All photographs and measurement tracks come from DOT. The virtual light rules and labels are deterministic.
