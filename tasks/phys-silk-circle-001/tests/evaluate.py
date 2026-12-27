"""Offline exact-match verifier for the silk's 15 by 15 dye pattern."""

import argparse
import json
import os
from pathlib import Path
import stat

SIDE = 15
MAX_BYTES = 16 * 1024


class InvalidAnswer(ValueError):
    """A diagnostic safe to include in the verification report."""


def unique_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key != key.strip() or key in obj:
            raise InvalidAnswer("Duplicate or whitespace-padded key.")
        obj[key] = value
    return obj


def dye_value(token):
    if token not in ("0", "1", "2", "3", "4"):
        raise InvalidAnswer("Use only the integer literals 0, 1, 2, 3 and 4.")
    return int(token)


def open_input(path, flags):
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    return os.open(path, flags)


def read_matrix(path):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise InvalidAnswer("Expected a regular file.")
    with open(path, "rb", opener=open_input) as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise InvalidAnswer("Expected a regular file.")
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise InvalidAnswer("File exceeds 16 KiB.")
    obj = json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=unique_keys,
        parse_int=dye_value,
        parse_float=dye_value,
        parse_constant=dye_value,
    )
    if type(obj) is not dict or set(obj) != {"dyed"}:
        raise InvalidAnswer("Expected exactly one key named dyed.")
    matrix = obj["dyed"]
    if type(matrix) is not list or len(matrix) != SIDE:
        raise InvalidAnswer("Expected 15 rows.")
    for row in matrix:
        if type(row) is not list or len(row) != SIDE:
            raise InvalidAnswer("Expected 15 entries in each row.")
        if any(type(value) is not int for value in row):
            raise InvalidAnswer("Each entry must be an integer from 0 to 4.")
    return matrix


def evaluate(gt_path, pred_path):
    try:
        gt = read_matrix(gt_path)
    except (OSError, ValueError, RecursionError):
        return {"reward": 0, "error": "Cannot load reference."}
    try:
        pred = read_matrix(pred_path)
    except InvalidAnswer as exc:
        return {"reward": 0, "error": str(exc)}
    except OSError:
        return {"reward": 0, "error": "Missing or unreadable answer file."}
    except (ValueError, RecursionError):
        return {"reward": 0, "error": "Invalid UTF-8 JSON."}
    wrong = sum(a != b for g, p in zip(gt, pred) for a, b in zip(g, p))
    return {"reward": int(wrong == 0), "incorrect_cells": wrong}


def main():
    parser = argparse.ArgumentParser()
    for name in ("gt", "pred", "reward", "report"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    report = evaluate(args.gt, args.pred)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    args.reward.write_text(str(report["reward"]) + "\n", encoding="ascii")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
