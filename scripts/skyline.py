#!/usr/bin/env python3
"""Turn a year of GitHub contributions into a 3D printable skyline.

Reads a contribution calendar, either the GraphQL answer
(data.user.contributionsCollection.contributionCalendar.weeks[].contributionDays[])
or a plain list of {"date": "YYYY-MM-DD", "count": n}, and writes:

  skyline-2026.stl   binary STL for printing (one closed box per active day on a base plate)
  README.md          the model again as ASCII STL between the skyline markers,
                     which GitHub shows as a 3D viewer you can rotate

Usage: python3 scripts/skyline.py data/contributions-2026.json skyline-2026.stl README.md
Standard library only.
"""

import datetime
import json
import math
import struct
import sys

PITCH = 3.0  # mm between day columns
BOX = 2.6  # mm side of a day column
MARGIN = 3.0  # mm of base plate around the grid
BASE = 3.0  # mm base plate thickness
MIN_H = 1.0  # mm height of a day with one contribution
MAX_EXTRA = 14.0  # mm added for the busiest day

START = "<!-- skyline:start -->"
END = "<!-- skyline:end -->"


def load_days(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, list):
        return [(d["date"], int(d["count"])) for d in data]
    cal = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    return [
        (d["date"], int(d["contributionCount"]))
        for week in cal["weeks"]
        for d in week["contributionDays"]
    ]


def box(x0, y0, z0, x1, y1, z1, bottom=True):
    """Triangles of an axis-aligned box, wound counterclockwise seen from outside."""
    p = [
        (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
    ]
    quads = [
        ((0, 0, 1), (4, 5, 6, 7)),  # top
        ((0, -1, 0), (0, 1, 5, 4)),  # front
        ((1, 0, 0), (1, 2, 6, 5)),  # right
        ((0, 1, 0), (2, 3, 7, 6)),  # back
        ((-1, 0, 0), (3, 0, 4, 7)),  # left
    ]
    if bottom:
        quads.append(((0, 0, -1), (0, 3, 2, 1)))
    tris = []
    for normal, (a, b, c, d) in quads:
        tris.append((normal, p[a], p[b], p[c]))
        tris.append((normal, p[a], p[c], p[d]))
    return tris


def build(days, bottom_faces=True):
    first = datetime.date.fromisoformat(days[0][0])
    # GitHub's grid starts each week on Sunday.
    first_sunday = first - datetime.timedelta(days=first.isoweekday() % 7)
    peak = max(count for _, count in days) or 1
    weeks = 0
    tris = []
    for date_str, count in days:
        date = datetime.date.fromisoformat(date_str)
        week = (date - first_sunday).days // 7
        weekday = date.isoweekday() % 7  # 0 = Sunday, top row like on GitHub
        weeks = max(weeks, week + 1)
        if count <= 0:
            continue
        height = MIN_H + MAX_EXTRA * math.sqrt(count / peak)
        x = MARGIN + week * PITCH
        y = MARGIN + (6 - weekday) * PITCH
        tris += box(x, y, BASE, x + BOX, y + BOX, BASE + height, bottom_faces)
    width = 2 * MARGIN + (weeks - 1) * PITCH + BOX
    depth = 2 * MARGIN + 6 * PITCH + BOX
    tris = box(0, 0, 0, width, depth, BASE) + tris
    return tris, (width, depth)


def num(v):
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def ascii_stl(tris, name="skyline"):
    out = [f"solid {name}"]
    for normal, *verts in tris:
        out.append("facet normal " + " ".join(str(n) for n in normal))
        out.append("outer loop")
        for v in verts:
            out.append("vertex " + " ".join(num(c) for c in v))
        out.append("endloop")
        out.append("endfacet")
    out.append(f"endsolid {name}")
    return "\n".join(out) + "\n"


def binary_stl(tris, path):
    with open(path, "wb") as f:
        f.write(b"GitHub contribution skyline".ljust(80, b" "))
        f.write(struct.pack("<I", len(tris)))
        for normal, *verts in tris:
            f.write(struct.pack("<3f", *normal))
            for v in verts:
                f.write(struct.pack("<3f", *v))
            f.write(b"\x00\x00")


def check(tris):
    for t in tris:
        assert len(t) == 4 and all(len(v) == 3 for v in t[1:]), t
        assert all(math.isfinite(c) for v in t[1:] for c in v), t


def main():
    src, stl_path = sys.argv[1], sys.argv[2]
    readme = sys.argv[3] if len(sys.argv) > 3 else None
    days = load_days(src)

    full, size = build(days, bottom_faces=True)
    check(full)
    binary_stl(full, stl_path)
    print(f"{stl_path}: {len(full)} triangles, {size[0]:.1f} x {size[1]:.1f} mm")

    if readme:
        # The day columns stand on the plate, so the inline copy skips their bottoms.
        light, _ = build(days, bottom_faces=False)
        check(light)
        text = ascii_stl(light)
        with open(readme, encoding="utf-8") as f:
            doc = f.read()
        a, b = doc.index(START) + len(START), doc.index(END)
        doc = doc[:a] + "\n```stl\n" + text + "```\n" + doc[b:]
        with open(readme, "w", encoding="utf-8") as f:
            f.write(doc)
        print(f"{readme}: inline model {len(light)} triangles, {len(text.encode()) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
