# What the 1.00 mm tolerance covers

For each frame, average four readings at each gauge and subtract the lowest mean from the highest. The target is the largest of those six spans. It does not require interpolating an instantaneous crest between exposures. The reference solver uses only the images and calibration. The recorded gauge levels supply the comparison values.

## Timing and peak selection

The [dataset paper](https://arxiv.org/pdf/2410.22849#page=8) describes synchronized acquisition and the 128 Hz to 32 Hz sampling relationship. We estimated the starting row in the stored gauge file by comparing signed angle changes and neighboring gauge differences on source frames 225–706. None of the six task frames enter that fit.

The most negative mean correlation over 16,096 eligible offsets occurred at seven gauge samples. Each row below uses four consecutive readings per gauge per frame and the same six frames. The lead is the gap between the two largest spans. Gauge 4 was highest and gauge 8 lowest at every listed peak.

| Offset in samples | Mean correlation | Peak frame | Span (mm) | Lead (mm) |
| ---: | ---: | ---: | ---: | ---: |
| 6 | −0.974917 | 4 | 18.0769175 | 0.2298200 |
| **7** | **−0.975915** | **4** | **18.0950100** | **0.3641650** |
| 8 | −0.974039 | 4 | 18.1075625 | 0.3470275 |
| 16006 | −0.970165 | 5 | 17.8734600 | 0.0229425 |
| 16007 | −0.971389 | 4 | 17.9472825 | 0.1566675 |
| 16008 | −0.969779 | 4 | 17.9713900 | 0.3642200 |

Moving the selected alignment by one gauge sample (7.8125 ms) changes the measured peak by at most **0.0180925 mm**. The second correlation peak lies 125 s later. At that alternative alignment the reference error would be 1.0145175 mm, and moving it back one sample changes the winner. The scoring label uses the global minimum of the calibration correlation, fixed before comparing submissions. The recording does not independently establish the trigger delay.

## Image resolution and model sensitivity

The solver averages 64 pixels per polarization channel in each 16 × 16 block, then samples 200 positions per interval. For each test below we kept the published reference angles fixed. The unperturbed peak estimate is 18.961810 mm. All these tests returned the same frame and ordered gauge pair.

| Change from the supplied calibration or samples | Minimum peak (mm) | Maximum peak (mm) | Within 1.00 mm of the measured peak |
| --- | ---: | ---: | ---: |
| Translate the projection by ±0.5 px on one axis at a time | 18.886446 | 19.037311 | 4/4 |
| Add independent uniform residuals of ±0.5 intensity unit before block averaging | 18.953658 | 18.974939 | 16/16 |
| Translate by ±1.57 px on one axis at a time | 18.725500 | 19.198156 | 2/4 |

A half-pixel shift changed the peak estimate by at most 0.07551 mm. The 8-bit quantization simulation changed it by at most 0.01313 mm in 16 draws (NumPy seed 142). These are separate local sensitivity tests. The quantization model assumes independent rounding within one intensity bin. It does not capture optical distortion or correlated sensor noise.

The 1.00 mm tolerance exceeds these observed changes and the reference error of **0.86679 mm** on the supplied inputs. Even pairing the largest half-pixel estimate with the smallest measured peak over offsets 6–8 gives an error below 0.961 mm. The reference has **0.13321 mm** of margin under the actual scoring rule.

The larger displacement is a stress test based on the checkerboard RMS residual. Translating the entire projection left or down by 1.57 px makes the estimate fail. A uniform translation and a collection of individual corner residuals describe different calibration errors. This test cannot supply a bound on the true camera pose error or gauge accuracy.

## Uniqueness under the optical model

For each sampling point, the two projected components in the solver have the form `X = a + bm` and `Y = c + dm` for slope `m`. The derivative of `−2 atan(Y/X)` is `2(bc − ad)/(X² + Y²)`. The [check](verify_measurements.py) verifies that `X` stays negative on [−0.2, 0.2] and that `bc − ad` is positive at all 1,400 points. Each interval mean is therefore strictly increasing on this branch. All 42 observed angle changes fall between the corresponding modeled endpoints.

The seven inferred height changes fix all eight levels up to a common additive constant. That constant cancels when taking the range. The estimated peak leads the runner-up by about 0.246 mm. The measured peak leads by 0.364165 mm, and the two methods select the same ordered pair.

## Other windows from this recording

For a check on selection effects, we excluded the selected ten-frame window and took the **first six** frames of each of the other 69 windows in the original screening pool. We applied the published nonlinear solver, rounded its peak to four decimal places and used the fixed offset of seven samples. The discrete labels matched in 37 windows, the peak error was at most 1.00 mm in 20, and **11 met both conditions**. Mean absolute peak error was 1.9640 mm and median absolute error was 1.6952 mm.

The 69 windows share the same recording and were screened during task construction. These numbers describe the reference algorithm on that pool. The evidence for the scoring tolerance is specific to the six supplied frames.

## Reproduction

Run these commands from the task root with the versions in the [Dockerfile](../../environment/Dockerfile). No step writes to the task directory. The first command checks the six original images against the stored features, the calibration mean, the [per-frame readings](gauge_check.csv), the label, the inversion branch and the image perturbations.

```sh
python3 -B authoring/validation/verify_measurements.py
```

For a full offset search and the other 69 windows, supply the original gauge file from [ScienceDB experiment 30](https://doi.org/10.57760/sciencedb.13968). The script reads columns 2–9 after five header lines and checks the [alignment record](alignment.json) and the per-frame table.

```sh
python3 -B authoring/validation/verify_measurements.py \
  --gauges "/path/to/locA SW 3 (Fp08 Hs0035) L.txt"
```

[angles.csv](angles.csv) stores the seven interval means in radians for each of the 482 calibration frames and 700 screening frames. To regenerate a row, apply `sensor_features(pool(np.asarray(im)), cal)` from [solve.py](../../solution/solve.py) to the corresponding original TIFF using the supplied calibration. The row index is the source frame number. Recomputing all 700 screening rows from the source TIFFs gave a maximum absolute difference below 5 × 10⁻¹¹ rad after decimal serialization.
