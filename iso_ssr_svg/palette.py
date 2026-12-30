"""Standardized semantic diff color palette and deterministic directional face shading."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Tuple


@dataclass(frozen=True)
class FaceColors:
    status: str
    base_hex: str
    top_fill: str
    left_fill: str
    right_fill: str
    stroke: str
    fill_opacity: float = 1.0
    stroke_dasharray: Optional[str] = None
    text_fill: str = "#0f172a"


DIFF_PALETTE: Dict[str, str] = {
    "ADDED": "#10b981",     # Emerald
    "MODIFIED": "#f59e0b",  # Amber
    "REMOVED": "#ef4444",   # Rose (ghost wireframe)
    "ACTIVE": "#06b6d4",    # Cyan
    "NEUTRAL": "#64748b",   # Slate
}


def _hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        raise ValueError(f"Expected 6-digit hex color, got {hex_color!r}")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _scale_hex(hex_color: str, factor: float) -> str:
    r, g, b = _hex_to_rgb(hex_color)
    rr = max(0, min(255, int(round(r * factor))))
    gg = max(0, min(255, int(round(g * factor))))
    bb = max(0, min(255, int(round(b * factor))))
    return f"#{rr:02x}{gg:02x}{bb:02x}"


def face_colors_for_status(status: str, custom_color: Optional[str] = None) -> FaceColors:
    key = (status or "ACTIVE").strip().upper()
    base = custom_color or DIFF_PALETTE.get(key, DIFF_PALETTE["ACTIVE"])

    if key == "REMOVED":
        return FaceColors(
            status="REMOVED",
            base_hex=base,
            top_fill=base,
            left_fill=_scale_hex(base, 0.85),
            right_fill=_scale_hex(base, 0.72),
            stroke=base,
            fill_opacity=0.14,
            stroke_dasharray="5 3",
            text_fill="#991b1b",
        )

    return FaceColors(
        status=key,
        base_hex=base,
        top_fill=base,
        left_fill=_scale_hex(base, 0.82),
        right_fill=_scale_hex(base, 0.66),
        stroke=_scale_hex(base, 0.45),
        fill_opacity=1.0,
        stroke_dasharray=None,
        text_fill="#0f172a",
    )
