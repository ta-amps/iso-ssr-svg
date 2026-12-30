"""CLI entry point for iso-ssr-svg (render, diff, bench)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from .bench import run_benchmark
from .renderer import diff_scenes, load_scene_blocks, render_svg


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="iso-ssr-svg",
        description="Deterministic True 30-deg Isometric & 2:1 Dimetric SSR SVG renderer with exact 3D overlap DAG depth sort.",
    )
    sub = p.add_subparsers(dest="command", required=True)

    sp_r = sub.add_parser("render", help="Render a JSON block scene to deterministic SSR SVG")
    sp_r.add_argument("scene_json", type=Path, help="Input JSON scene file with 'blocks' (and optional 'pipes')")
    sp_r.add_argument("-o", "--out", type=Path, default=None, help="Output SVG path (default: stdout)")
    sp_r.add_argument("--projection", default="isometric", choices=["isometric", "dimetric_2_1"])
    sp_r.add_argument("--scale", type=float, default=24.0, help="Pixels per world unit (default: 24.0)")
    sp_r.add_argument("--title", default="", help="Optional diagram title")
    sp_r.add_argument("--cycle-policy", default="raise", choices=["raise", "fallback"])
    sp_r.add_argument("--legend", action="store_true", help="Include semantic diff legend")
    sp_r.add_argument("--json-meta", action="store_true", help="Print render metadata JSON to stderr")

    sp_d = sub.add_parser("diff", help="Compute semantic diff (ADDED/MODIFIED/REMOVED/ACTIVE) between two JSON scenes")
    sp_d.add_argument("before_json", type=Path, help="Baseline JSON scene")
    sp_d.add_argument("after_json", type=Path, help="Updated JSON scene")
    sp_d.add_argument("-o", "--out", type=Path, default=None, help="Output diff SVG path (default: stdout)")
    sp_d.add_argument("--projection", default="isometric", choices=["isometric", "dimetric_2_1"])
    sp_d.add_argument("--scale", type=float, default=24.0)
    sp_d.add_argument("--title", default="Architecture Diff", help="Diagram title")
    sp_d.add_argument("--cycle-policy", default="fallback", choices=["raise", "fallback"])
    sp_d.add_argument("--json-meta", action="store_true", help="Print diff counts and metadata JSON to stderr")

    sp_b = sub.add_parser("bench", help="Run 1,000-block DAG sort, SVG emit, matrix parity, and Penrose cycle benchmark")
    sp_b.add_argument("--blocks", type=int, default=1000, help="Number of 3D blocks (default: 1000)")
    sp_b.add_argument("--runs", type=int, default=5, help="Timing iterations (default: 5)")
    sp_b.add_argument("--seed", type=int, default=2026, help="Deterministic scene seed (default: 2026)")

    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "render":
            raw = json.loads(args.scene_json.read_text(encoding="utf-8"))
            blocks, pipes = load_scene_blocks(raw)
            res = render_svg(
                blocks,
                pipes=pipes,
                projection=args.projection,
                scale=args.scale,
                title=args.title,
                cycle_policy=args.cycle_policy,
                show_legend=args.legend,
            )
            if args.out is not None:
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_text(res.svg, encoding="utf-8")
            else:
                sys.stdout.write(res.svg)
            if args.json_meta:
                print(json.dumps(res.to_metadata_dict(), indent=2), file=sys.stderr)
            return 0

        if args.command == "diff":
            before_blocks, _ = load_scene_blocks(json.loads(args.before_json.read_text(encoding="utf-8")))
            after_raw = json.loads(args.after_json.read_text(encoding="utf-8"))
            after_blocks, after_pipes = load_scene_blocks(after_raw)
            merged, counts = diff_scenes(before_blocks, after_blocks)
            res = render_svg(
                merged,
                pipes=after_pipes,
                projection=args.projection,
                scale=args.scale,
                title=args.title,
                cycle_policy=args.cycle_policy,
                show_legend=True,
            )
            if args.out is not None:
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_text(res.svg, encoding="utf-8")
            else:
                sys.stdout.write(res.svg)
            if args.json_meta:
                meta = res.to_metadata_dict()
                meta["diff_counts"] = counts
                print(json.dumps(meta, indent=2), file=sys.stderr)
            return 0

        if args.command == "bench":
            rep = run_benchmark(block_count=args.blocks, runs=args.runs, seed=args.seed)
            print(json.dumps(rep, indent=2))
            return 0

    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    return 0
