"""Exercise the verifier on a temporary fixture, without reading the task's GT."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TASK = Path(__file__).resolve().parents[2]
GRADER = TASK / "tests" / "evaluate.py"
GRID = [[(r + 2 * c) % 5 for c in range(15)] for r in range(15)]
VALID = json.dumps({"dyed": GRID}, separators=(",", ":")).encode("ascii")


class VerifierTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.gt = self.root / "gt.json"
        self.pred = self.root / "answer.json"
        self.gt.write_bytes(VALID)

    def check(self, data=None, reward=0, wrong=None):
        if data is not None:
            self.pred.write_bytes(data)
        reward_path = self.root / "reward.txt"
        report_path = self.root / "report.json"
        reward_path.write_text("stale", encoding="ascii")
        report_path.write_text("stale", encoding="ascii")
        run = subprocess.run(
            [
                sys.executable, "-I", "-B", GRADER,
                "--gt", self.gt, "--pred", self.pred,
                "--reward", reward_path, "--report", report_path,
            ],
            capture_output=True, timeout=10,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(reward_path.read_text(encoding="ascii"), f"{reward}\n")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertEqual(report, json.loads(run.stdout))
        self.assertIs(type(report["reward"]), int)
        self.assertEqual(report["reward"], reward)
        if wrong is None:
            self.assertEqual(set(report), {"reward", "error"})
        else:
            self.assertEqual(report, {"reward": reward, "incorrect_cells": wrong})
        self.assertFalse((self.root / "reward.json").exists())

    def test_exact(self):
        self.check(VALID, 1, 0)
        self.check(json.dumps({"dyed": GRID}, indent=2).encode(), 1, 0)
        self.check(VALID.ljust(16384), 1, 0)
        self.check(VALID.ljust(16385))

    def test_mismatch(self):
        for old, new in ((b"0", b"1"), (b"1", b"2"), (b"2", b"3"),
                         (b"3", b"4"), (b"4", b"0")):
            with self.subTest(old=old, new=new):
                self.check(VALID.replace(old, new, 1), wrong=1)
        self.check(VALID.translate(bytes.maketrans(b"01234", b"12340")), wrong=225)
        self.check(VALID.replace(b"4", b"3"), wrong=45)
        self.check(VALID.translate(bytes.maketrans(b"234", b"111")), wrong=135)

    def test_shape(self):
        for value in (
            None, "0", {}, [], GRID[:-1], GRID + GRID[:1],
            GRID[:-1] + [GRID[-1][:-1]], GRID[:-1] + [GRID[-1] + [0]],
            GRID[:-1] + ["0" * 15], sum(GRID, []),
        ):
            with self.subTest(shape=str(value)[-70:]):
                self.check(json.dumps({"dyed": value}).encode())

    def test_bad_entry(self):
        for bad in (
            b"-0", b"-1", b"5", b"10", b"04", b"+3", b"0.0", b"0e0",
            b"0.0001", b"1e999", b"4.0", b"4e0", b'"4"',
            b"false", b"null", b'"0"', b"[]", b"{}", b"NaN", b"Infinity",
            b"-Infinity", b"7" * 5000,
        ):
            with self.subTest(token=bad[:20]):
                self.check(VALID.replace(b"0", bad, 1))
        self.check(VALID.replace(b"1", b"true", 1))
        self.check(VALID.replace(b"1", b"1.0", 1))

    def test_invalid_json_and_keys(self):
        for raw in (
            b"", b"not json", b"[]", b"{}", b"null", b"\xff",
            b"\xef\xbb\xbf" + VALID, VALID + b"{}", b"[" * 4000 + b"]" * 4000,
            VALID.replace(b"dyed", b" dyed "), VALID.replace(b"dyed", b"Dyed"),
            b'{"dyed":0,' + VALID[1:], b'{"dyed ":0,' + VALID[1:],
            b'{"dy\\u0065d":0,' + VALID[1:], b'{"extra":1,' + VALID[1:],
            VALID[:-1] + b"," + VALID[1:],
        ):
            with self.subTest(raw=raw[:30]):
                self.check(raw)

    def test_missing_or_directory(self):
        self.check()
        self.pred.mkdir()
        self.check()

    def test_symlink(self):
        try:
            self.pred.symlink_to(self.gt)
        except OSError as exc:
            self.skipTest(str(exc))
        self.check()

    @unittest.skipUnless(hasattr(os, "mkfifo"), "POSIX only")
    def test_fifo(self):
        os.mkfifo(self.pred)
        self.check()

    def test_missing_reference(self):
        self.gt.unlink()
        self.check(VALID)

    def test_invalid_reference(self):
        invalid = VALID.replace(b"4", b"5", 1)
        self.gt.write_bytes(invalid)
        self.check(invalid)


if __name__ == "__main__":
    unittest.main(verbosity=2)
