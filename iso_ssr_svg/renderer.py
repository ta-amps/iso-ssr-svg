"""Deterministic SSR SVG emitter and semantic diff scene comparator."""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from html import escape
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .dag_sort import Block3D, SortReport, topological_depth_sort
from .palette import DIFF_PALETTE, face_colors_for_status
from .projection import ProjectionSpec, face_matrices_for_block, get_projection


@dataclass(frozen=True)
class PipeSpec:
    src: str
    dst: str
    color: str = "#334155"
    dashed: bool = False
    label: str = ""


@dataclass
class RenderResult:
    svg: str
    sha256: str
    width: float
    height: float
    origin: Tuple[float, float]
    scale: float
    projection: str
    sort_report: SortReport

    def to_metadata_dict(self) -> Dict[str, Any]:
        return {
            "sha256": self.sha256,
            "svg_bytes": len(self.svg.encode("utf-8")),
            "width": round(self.width, 3),
            "height": round(self.height, 3),
            "origin": [round(self.origin[0], 6), round(self.origin[1], 6)],
            "scale": self.scale,
            "projection": self.projection,
            "sort": self.sort_report.to_summary_dict(),
        }


def _fmt_num(val: float, precision: int = 4) -> str:
    if abs(val) < 1e-12:
        return "0"
    if abs(val - round(val)) < 1e-12:
        return str(int(round(val)))
    s = f"{val:.{precision}f}".rstrip("0").rstrip(".")
    return s if s != "-0" else "0"


def _compute_bounds(
    blocks: Sequence[Block3D],
    proj: ProjectionSpec,
    scale: float,
    padding: float,
) -> Tuple[float, float, Tuple[float, float]]:
    if not blocks:
        return 200.0, 120.0, (100.0, 60.0)
    xs: List[float] = []
    ys: List[float] = []
    for b in blocks:
        for wx in (b.x, b.x1):
            for wy in (b.y, b.y1):
                for wz in (b.z, b.z1):
                    sx, sy = proj.project(wx, wy, wz, scale=scale, origin=(0.0, 0.0))
                    xs.append(sx)
                    ys.append(sy)
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    origin = (padding - min_x, padding - min_y)
    width = (max_x - min_x) + 2.0 * padding
    height = (max_y - min_y) + 2.0 * padding
    return width, height, origin


def render_svg(
    blocks: Sequence[Block3D],
    *,
    pipes: Sequence[PipeSpec] = (),
    projection: str = "isometric",
    scale: float = 24.0,
    padding: float = 40.0,
    title: str = "",
    background: str = "#f8fafc",
    cycle_policy: str = "raise",
    matrix_precision: int = 7,
    show_legend: bool = False,
) -> RenderResult:
    """Sort 3D blocks via exact overlap DAG and render deterministic SSR matrix(...) SVG."""
    proj = get_projection(projection)
    sort_rep = topological_depth_sort(blocks, cycle_policy=cycle_policy)
    ordered = sort_rep.ordered_blocks

    extra_top = 36.0 if title else 0.0
    extra_bottom = 34.0 if show_legend else 0.0
    width, raw_height, base_origin = _compute_bounds(ordered, proj, scale, padding)
    origin = (base_origin[0], base_origin[1] + extra_top)
    height = raw_height + extra_top + extra_bottom

    lines: List[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{_fmt_num(width, 2)}" height="{_fmt_num(height, 2)}" '
            f'viewBox="0 0 {_fmt_num(width, 2)} {_fmt_num(height, 2)}" '
            f'data-projection="{escape(proj.name)}" data-scale="{_fmt_num(scale, 4)}" '
            f'data-origin-x="{_fmt_num(origin[0], 6)}" data-origin-y="{_fmt_num(origin[1], 6)}" '
            f'data-blocks="{len(ordered)}" data-dag-edges="{sort_rep.dag_edge_count}" '
            f'data-cycles="{len(sort_rep.cycles)}">'
        ),
        f'  <rect x="0" y="0" width="{_fmt_num(width, 2)}" height="{_fmt_num(height, 2)}" fill="{escape(background)}"/>',
    ]

    if title:
        lines.append(
            f'  <text x="{_fmt_num(padding, 2)}" y="24" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" '
            f'font-size="14" font-weight="700" fill="#0f172a">{escape(title)}</text>'
        )

    by_id = {b.id: b for b in ordered}

    # Optional pipes rendered beneath blocks connecting top-face centers
    if pipes:
        lines.append('  <g id="pipes" fill="none" stroke-linecap="round">')
        for pipe in pipes:
            if pipe.src not in by_id or pipe.dst not in by_id:
                continue
            bs, bd = by_id[pipe.src], by_id[pipe.dst]
            x1, y1 = proj.project(bs.x + 0.5 * bs.dx, bs.y + 0.5 * bs.dy, bs.z1, scale=scale, origin=origin)
            x2, y2 = proj.project(bd.x + 0.5 * bd.dx, bd.y + 0.5 * bd.dy, bd.z1, scale=scale, origin=origin)
            dash_attr = ' stroke-dasharray="6 4"' if pipe.dashed else ""
            lines.append(
                f'    <line x1="{_fmt_num(x1, 3)}" y1="{_fmt_num(y1, 3)}" '
                f'x2="{_fmt_num(x2, 3)}" y2="{_fmt_num(y2, 3)}" '
                f'stroke="{escape(pipe.color)}" stroke-width="2"{dash_attr}/>'
            )
        lines.append("  </g>")

    lines.append('  <g id="blocks">')
    for b in ordered:
        colors = face_colors_for_status(b.status, custom_color=b.color)
        faces = face_matrices_for_block(b.x, b.y, b.z, b.dx, b.dy, b.dz, proj, scale=scale, origin=origin)
        dash_attr = f' stroke-dasharray="{colors.stroke_dasharray}"' if colors.stroke_dasharray else ""
        op_attr = f' fill-opacity="{_fmt_num(colors.fill_opacity, 3)}"' if colors.fill_opacity < 1.0 else ""

        lines.append(
            f'    <g id="block-{escape(b.id)}" data-block-id="{escape(b.id)}" data-status="{escape(colors.status)}">'
        )
        # Emit visible faces in deterministic order: left (+Y), right (+X), then top (+Z)
        for face_name, fill_hex in (("left", colors.left_fill), ("right", colors.right_fill), ("top", colors.top_fill)):
            mat, fw, fh = faces[face_name]
            lines.append(
                f'      <g data-block-id="{escape(b.id)}" data-face="{face_name}" '
                f'transform="{mat.to_svg(precision=matrix_precision)}">'
            )
            lines.append(
                f'        <rect x="0" y="0" width="{_fmt_num(fw, 4)}" height="{_fmt_num(fh, 4)}" '
                f'fill="{fill_hex}"{op_attr} stroke="{colors.stroke}" stroke-width="1"{dash_attr}/>'
            )
            if face_name == "top" and b.label:
                font_px = max(8.0, min(14.0, min(fw, fh) * 0.28))
                lines.append(
                    f'        <text x="{_fmt_num(fw * 0.5, 3)}" y="{_fmt_num(fh * 0.5, 3)}" '
                    f'text-anchor="middle" dominant-baseline="central" '
                    f'font-family="ui-sans-serif, system-ui, sans-serif" '
                    f'font-size="{_fmt_num(font_px, 2)}" font-weight="600" '
                    f'fill="{colors.text_fill}">{escape(b.label)}</text>'
                )
            lines.append("      </g>")
        lines.append("    </g>")
    lines.append("  </g>")

    if show_legend:
        ly = height - 16.0
        lx = padding
        lines.append('  <g id="legend" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="11">')
        for status_name in ("ADDED", "MODIFIED", "REMOVED", "ACTIVE"):
            hx = DIFF_PALETTE[status_name]
            dash = ' stroke-dasharray="3 2" fill-opacity="0.14"' if status_name == "REMOVED" else ""
            lines.append(
                f'    <rect x="{_fmt_num(lx, 1)}" y="{_fmt_num(ly - 10, 1)}" width="12" height="12" '
                f'fill="{hx}" stroke="{hx}" stroke-width="1.2"{dash}/>'
            )
            lines.append(
                f'    <text x="{_fmt_num(lx + 17, 1)}" y="{_fmt_num(ly, 1)}" fill="#1e293b">{status_name}</text>'
            )
            lx += 96.0
        lines.append("  </g>")

    lines.append("</svg>")
    svg_text = "\n".join(lines) + "\n"
    digest = hashlib.sha256(svg_text.encode("utf-8")).hexdigest()
    return RenderResult(
        svg=svg_text,
        sha256=digest,
        width=width,
        height=height,
        origin=origin,
        scale=scale,
        projection=proj.name,
        sort_report=sort_rep,
    )


def load_scene_blocks(raw_scene: Dict[str, Any]) -> Tuple[List[Block3D], List[PipeSpec]]:
    blocks: List[Block3D] = []
    for item in raw_scene.get("blocks", []):
        blocks.append(
            Block3D(
                id=str(item["id"]),
                x=float(item["x"]),
                y=float(item["y"]),
                z=float(item.get("z", 0.0)),
                dx=float(item["dx"]),
                dy=float(item["dy"]),
                dz=float(item["dz"]),
                label=str(item.get("label", "")),
                status=str(item.get("status", "ACTIVE")),
                color=item.get("color"),
            )
        )
    pipes: List[PipeSpec] = []
    for p in raw_scene.get("pipes", []):
        pipes.append(
            PipeSpec(
                src=str(p["src"]),
                dst=str(p["dst"]),
                color=str(p.get("color", "#334155")),
                dashed=bool(p.get("dashed", False)),
                label=str(p.get("label", "")),
            )
        )
    return blocks, pipes


def diff_scenes(before: Sequence[Block3D], after: Sequence[Block3D]) -> Tuple[List[Block3D], Dict[str, int]]:
    """Compute semantic diff block list marking ADDED, MODIFIED, REMOVED (ghost), and ACTIVE blocks."""
    before_map = {b.id: b for b in before}
    after_map = {b.id: b for b in after}
    counts = {"ADDED": 0, "MODIFIED": 0, "REMOVED": 0, "ACTIVE": 0}
    merged: List[Block3D] = []

    for bid, b_after in after_map.items():
        if bid not in before_map:
            counts["ADDED"] += 1
            merged.append(
                Block3D(
                    id=b_after.id,
                    x=b_after.x,
                    y=b_after.y,
                    z=b_after.z,
                    dx=b_after.dx,
                    dy=b_after.dy,
                    dz=b_after.dz,
                    label=b_after.label,
                    status="ADDED",
                )
            )
        else:
            b_prev = before_map[bid]
            changed = (
                b_prev.x != b_after.x
                or b_prev.y != b_after.y
                or b_prev.z != b_after.z
                or b_prev.dx != b_after.dx
                or b_prev.dy != b_after.dy
                or b_prev.dz != b_after.dz
                or b_prev.label != b_after.label
            )
            st = "MODIFIED" if changed else "ACTIVE"
            counts[st] += 1
            merged.append(
                Block3D(
                    id=b_after.id,
                    x=b_after.x,
                    y=b_after.y,
                    z=b_after.z,
                    dx=b_after.dx,
                    dy=b_after.dy,
                    dz=b_after.dz,
                    label=b_after.label,
                    status=st,
                )
            )

    for bid, b_prev in before_map.items():
        if bid not in after_map:
            counts["REMOVED"] += 1
            merged.append(
                Block3D(
                    id=b_prev.id,
                    x=b_prev.x,
                    y=b_prev.y,
                    z=b_prev.z,
                    dx=b_prev.dx,
                    dy=b_prev.dy,
                    dz=b_prev.dz,
                    label=b_prev.label,
                    status="REMOVED",
                )
            )

    return merged, counts
