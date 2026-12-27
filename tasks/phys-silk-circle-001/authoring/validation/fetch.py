"""Recover the C04 files needed for reconstruction from GMU DOT v29 file 3425.

Run from a scratch directory. Byte ranges are specific to this ZIP release.
Archives interleave cameras, but only camera 02 JPEGs are extracted. The first
camera 06 coordinate table serves solely as a private grid orientation check.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import struct
import time
import zlib

import requests

URL = "https://dataverse.orc.gmu.edu/api/access/datafile/3425"
HEADER = struct.Struct("<4s5H3I2H")
WANTED = {"C04/cam_info/calib_info.txt", "C04/coordinates/2d/frame000301_cam006.txt"}
for frame in range(301, 451):
    WANTED.update({
        f"C04/coordinates/2d/frame{frame:06d}_cam002.txt",
        f"C04/coordinates/3d/frame{frame:06d}_cam001.txt",
        f"C04/images/normal_view/frame{frame:06d}_cam002.jpg",
    })


def read_range(bounds):
    a, b = bounds
    for attempt in range(5):
        try:
            headers = {"Range": f"bytes={a}-{b}", "Accept-Encoding": "identity"}
            with requests.get(URL, headers=headers, stream=True, timeout=(20, 75)) as response:
                span = response.headers.get("Content-Range", "")
                if response.status_code != 206 or not span.startswith(f"bytes {a}-{b}/"):
                    raise IOError(f"Expected a ZIP byte range, got {response.status_code} {span}")
                data = response.content
                if len(data) != b - a + 1:
                    raise IOError("Truncated ZIP range")
                return data
        except (requests.RequestException, OSError):
            if attempt == 4:
                raise
            time.sleep(3 * (attempt + 1))


def extract(buf, remaining):
    offset = buf.find(b"PK\x03\x04")
    while 0 <= offset <= len(buf) - HEADER.size:
        header = HEADER.unpack_from(buf, offset)
        if header[0] != b"PK\x03\x04":
            break
        start = offset + HEADER.size
        name = buf[start:start + header[-2]].decode()
        start += header[-2] + header[-1]
        offset = start + header[7]
        if offset > len(buf):
            break  # A subsequent overlapping range contains this entry in full.
        if name not in remaining:
            continue
        if header[3] not in (0, 8):
            raise IOError(f"Unknown ZIP compression for {name}")
        data = buf[start:offset]
        if header[3] == 8:
            data = zlib.decompress(data, -15)
        if len(data) != header[8] or zlib.crc32(data) != header[6]:
            raise IOError(f"ZIP integrity check failed for {name}")
        path = Path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            if path.read_bytes() != data:
                raise FileExistsError(f"Refusing to overwrite {path}")
        else:
            path.write_bytes(data)
        remaining.remove(name)


def main():
    jobs = [(338865589, 338866153), (345170000, 348700000), (353348000, 354230000)]
    # Include enough overlap to recover a JPEG crossing a range boundary.
    jobs.extend((a, min(a + 2_399_999, 400625000))
                for a in range(385371382, 400625000, 2_300_000))
    remaining = WANTED.copy()
    with ThreadPoolExecutor(4) as pool:
        for buf in pool.map(read_range, jobs):
            extract(buf, remaining)
    if remaining:
        raise IOError(f"{len(remaining)} missing entries, including {min(remaining)}")
    print(f"Verified {len(WANTED)} C04 files")


if __name__ == "__main__":
    main()
