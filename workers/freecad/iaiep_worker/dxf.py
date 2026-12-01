"""Minimal DXF (AutoCAD R12) writer for plate flat patterns (pure Python, no FreeCAD).

Each contour is written as one closed POLYLINE on layer CUT, so cutting software (plasma, laser)
receives closed outlines. Labels go on layer MARK. Units are millimetres. Output is deterministic.
"""

from collections.abc import Sequence

Point = tuple[float, float]
Vertex = tuple[float, float] | tuple[float, float, float]  # x, y and optional bulge


def write_flat_pattern(
    path: str,
    contours: Sequence[Sequence[Vertex]],
    labels: Sequence[tuple[Point, float, str]],
    circles: Sequence[tuple[Point, float]] = (),
    bend_lines: Sequence[tuple[Point, Point]] = (),
) -> None:
    """``circles`` (centre, radius) are holes on layer CUT; ``bend_lines`` go on layer BEND. A contour vertex may
    carry a bulge (tan of a quarter of the arc's angle) for an arc to the next vertex."""
    lines: list[str] = ["0", "SECTION", "2", "ENTITIES"]
    for contour in contours:
        lines += ["0", "POLYLINE", "8", "CUT", "66", "1", "70", "1", "10", "0.0", "20", "0.0", "30", "0.0"]
        for vertex in contour:
            lines += ["0", "VERTEX", "8", "CUT", "10", _num(vertex[0]), "20", _num(vertex[1]), "30", "0.0"]
            if len(vertex) > 2 and vertex[2]:
                lines += ["42", _num(vertex[2])]  # bulge: the segment to the next vertex is an arc
        lines += ["0", "SEQEND", "8", "CUT"]
    for (x, y), r in circles:
        lines += ["0", "CIRCLE", "8", "CUT", "10", _num(x), "20", _num(y), "30", "0.0", "40", _num(r)]
    for (x0, y0), (x1, y1) in bend_lines:
        lines += ["0", "LINE", "8", "BEND", "10", _num(x0), "20", _num(y0), "30", "0.0"]
        lines += ["11", _num(x1), "21", _num(y1), "31", "0.0"]
    for (x, y), height, text in labels:
        lines += ["0", "TEXT", "8", "MARK", "10", _num(x), "20", _num(y), "30", "0.0", "40", _num(height), "1", text]
    lines += ["0", "ENDSEC", "0", "EOF"]
    with open(path, "w", encoding="ascii", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")


def _num(value: float) -> str:
    text = f"{value:.4f}"
    return "0.0000" if text == "-0.0000" else text
