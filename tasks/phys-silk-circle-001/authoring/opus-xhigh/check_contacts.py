"""Check the color implications of the printed frame-149 estimates, offline."""
import csv
import json
import math
import re
from pathlib import Path

here = Path(__file__).resolve().parent
task = here.parents[1]


def rows(path):
    return list(csv.DictReader(path.read_text("utf8").splitlines()))


def main():
    calibration = json.loads((task / "environment/assets/calibration.json").read_bytes())
    gold = json.loads((task / "tests/gt.json").read_bytes())["dyed"]
    lights = calibration["lights"]
    radius = calibration["radius_px"]
    names = {0: "white", **{lamp["id"]: lamp["color"] for lamp in lights}}
    # Round-to-nearest tenth on each coordinate implies at most this much radial error.
    error = math.hypot(0.05, 0.05)
    measured = {(int(r["row_1based"]), int(r["column_1based"])):
                (float(r["raw_x"]) / 2, float(r["raw_y"]) / 2) for r in rows(here / "dot149.csv")}
    hits = {(int(r["row"]), int(r["column"])): r for r in rows(here.parent / "validation/closest.csv")}
    lines = (here / "frame149.txt").read_text("ascii").splitlines()
    assert lines[0] == "frame 149 bad edges 30" and len(lines) == 11
    printed = {}
    for line in lines[1:]:
        pairs = re.findall(r"\((\d+), (\d+)\)", line)
        positions = re.findall(r"p[12] \[([^\]]+)\]", line)
        assert len(pairs) == len(positions) == 2
        for (row, col), raw in zip(pairs, positions):
            cell = (int(row)+1, int(col)+1)
            point = tuple(map(float, raw.split()))
            prior = printed.setdefault(cell, point)
            assert len(point) == 2 and prior == point
    assert set(printed) == set(measured) and len(measured) == 16
    differences = []
    for (row, col), point in sorted(printed.items()):
        cell = row, col
        ref = measured[cell]
        expected = gold[row-1][col-1]
        last = int(hits[cell]["last_hit"])
        assert int(hits[cell]["color_id"]) == expected
        contact = [s["id"] for s in lights if math.dist(ref, s["center_xy"]) <= radius]
        assert contact == ([expected] if last == 149 else [])
        # Outside every disk, the color depends on earlier frames. Make no prediction there.
        for lamp in lights:
            distance = math.dist(point, lamp["center_xy"])
            if distance + error <= radius and lamp["id"] != expected:
                differences.append(dict(
                    row=row, column=col, printed_xy=point, distance_px=round(distance, 3),
                    forced_if_unchanged=lamp["color"], reference_xy=[round(z, 3) for z in ref],
                    reference_contact_at_149=names[expected] if contact else None,
                    reference_last_hit=last, reference_color=names[expected]))
    assert [(x["row"], x["column"]) for x in differences] == [(1, 7), (8, 2)]
    print(json.dumps(dict(frame=149, printed_marks=len(printed), one_based=True,
                          conditional_mismatches=differences), indent=2))


if __name__ == "__main__":
    main()
