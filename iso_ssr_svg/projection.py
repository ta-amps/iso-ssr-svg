"""Exact True 30-degree Isometric and 2:1 Pixel-Art Dimetric projections and SVG SSR affine matrices."""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Dict, List, Tuple

COS30: float = math.sqrt(3.0) / 2.0  # 0.8660254037844386
SIN30: float = 0.5
DIMETRIC_ANGLE_DEG: float = math.degrees(math.atan(0.5))  # 26.56505117707799


@dataclass(frozen=True)
class ProjectionSpec:
    name: str
    kx: float  # cos(30 deg) = 0.8660254... for isometric, 1.0 for 2:1 dimetric
    ky: float  # 0.5 for both True 30-deg isometric and 2:1 dimetric
    angle_deg: float

    def project(
        self,
        x: float,
        y: float,
        z: float,
        scale: float = 24.0,
        origin: Tuple[float, float] = (0.0, 0.0),
    ) -> Tuple[float, float]:
        sx = (x - y) * self.kx * scale + origin[0]
        sy = (x + y) * self.ky * scale - z * scale + origin[1]
        return sx, sy


PROJECTIONS: Dict[str, ProjectionSpec] = {
    "isometric": ProjectionSpec(name="isometric", kx=COS30, ky=SIN30, angle_deg=30.0),
    "dimetric_2_1": ProjectionSpec(name="dimetric_2_1", kx=1.0, ky=0.5, angle_deg=DIMETRIC_ANGLE_DEG),
}


def get_projection(name: str) -> ProjectionSpec:
    key = name.strip().lower()
    if key not in PROJECTIONS:
        raise ValueError(f"Unsupported projection {name!r}; choose from {sorted(PROJECTIONS)}")
    return PROJECTIONS[key]


@dataclass(frozen=True)
class SSRMatrix:
    """2D SVG affine transform matrix(a, b, c, d, e, f) mapping (u, v) -> (a*u + c*v + e, b*u + d*v + f)."""

    a: float
    b: float
    c: float
    d: float
    e: float
    f: float

    def apply(self, u: float, v: float) -> Tuple[float, float]:
        return (self.a * u + self.c * v + self.e, self.b * u + self.d * v + self.f)

    def to_svg(self, precision: int = 7) -> str:
        vals = [self.a, self.b, self.c, self.d, self.e, self.f]
        parts = []
        for val in vals:
            if abs(val) < 1e-12:
                parts.append("0")
            elif abs(val - round(val)) < 1e-12:
                parts.append(str(int(round(val))))
            else:
                s = f"{val:.{precision}f}".rstrip("0").rstrip(".")
                parts.append(s if s != "-0" else "0")
        return f"matrix({', '.join(parts)})"


def face_matrices_for_block(
    x: float,
    y: float,
    z: float,
    dx: float,
    dy: float,
    dz: float,
    proj: ProjectionSpec,
    scale: float = 24.0,
    origin: Tuple[float, float] = (0.0, 0.0),
) -> Dict[str, Tuple[SSRMatrix, float, float]]:
    """Return exact SVG SSR matrix and local (width, height) for top (+Z), left (+Y), and right (+X) faces."""
    x1, y1, z1 = x + dx, y + dy, z + dz
    kx, ky = proj.kx, proj.ky

    tx_top, ty_top = proj.project(x, y, z1, scale=scale, origin=origin)
    m_top = SSRMatrix(kx, ky, -kx, ky, tx_top, ty_top)

    tx_left, ty_left = proj.project(x, y1, z1, scale=scale, origin=origin)
    m_left = SSRMatrix(kx, ky, 0.0, 1.0, tx_left, ty_left)

    tx_right, ty_right = proj.project(x1, y1, z1, scale=scale, origin=origin)
    m_right = SSRMatrix(kx, -ky, 0.0, 1.0, tx_right, ty_right)

    return {
        "top": (m_top, dx * scale, dy * scale),
        "left": (m_left, dx * scale, dz * scale),
        "right": (m_right, dy * scale, dz * scale),
    }


_RE_MATRIX = re.compile(
    r"matrix\(\s*([+-]?\d+(?:\.\d+)?)\s*,\s*([+-]?\d+(?:\.\d+)?)\s*,\s*([+-]?\d+(?:\.\d+)?)\s*,"
    r"\s*([+-]?\d+(?:\.\d+)?)\s*,\s*([+-]?\d+(?:\.\d+)?)\s*,\s*([+-]?\d+(?:\.\d+)?)\s*\)"
)


def parse_svg_matrix(transform: str) -> SSRMatrix:
    m = _RE_MATRIX.search(transform)
    if not m:
        raise ValueError(f"Could not parse SVG matrix(...) from {transform!r}")
    return SSRMatrix(*(float(m.group(i)) for i in range(1, 7)))


def verify_svg_matrix_parity(
    svg_text: str,
    blocks: List[object],
    proj: ProjectionSpec,
    scale: float,
    origin: Tuple[float, float],
) -> Dict[str, float]:
    """Independently parse emitted SVG XML matrix(...) face groups and verify corner parity vs analytic 3D projection."""
    root = ET.fromstring(svg_text)
    by_id = {b.id: b for b in blocks}
    max_err = 0.0
    sum_sq_err = 0.0
    vertices_checked = 0

    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        if tag != "g":
            continue
        bid = elem.attrib.get("data-block-id")
        face = elem.attrib.get("data-face")
        if not bid or not face or bid not in by_id:
            continue
        b = by_id[bid]
        mat = parse_svg_matrix(elem.attrib.get("transform", ""))

        rect = None
        for child in elem:
            if child.tag.split("}")[-1] == "rect":
                rect = child
                break
        if rect is None:
            continue
        w = float(rect.attrib["width"])
        h = float(rect.attrib["height"])
        local_corners = [(0.0, 0.0), (w, 0.0), (w, h), (0.0, h)]

        x0, y0, z0 = b.x, b.y, b.z
        x1, y1, z1 = b.x + b.dx, b.y + b.dy, b.z + b.dz
        if face == "top":
            world_corners = [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        elif face == "left":
            world_corners = [(x0, y1, z1), (x1, y1, z1), (x1, y1, z0), (x0, y1, z0)]
        elif face == "right":
            world_corners = [(x1, y1, z1), (x1, y0, z1), (x1, y0, z0), (x1, y1, z0)]
        else:
            continue

        for (u, v), (wx, wy, wz) in zip(local_corners, world_corners):
            mx, my = mat.apply(u, v)
            ax, ay = proj.project(wx, wy, wz, scale=scale, origin=origin)
            err = math.hypot(mx - ax, my - ay)
            if err > max_err:
                max_err = err
            sum_sq_err += err * err
            vertices_checked += 1

    rmse = math.sqrt(sum_sq_err / vertices_checked) if vertices_checked else 0.0
    return {
        "vertices_checked": float(vertices_checked),
        "max_err_px": max_err,
        "rmse_px": rmse,
    }
