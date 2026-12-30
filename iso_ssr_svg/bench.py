"""Live reproducible benchmark for iso-ssr-svg (1,000-block DAG sort, SVG emit, Penrose cycle, matrix parity)."""

from __future__ import annotations

import platform
import random
import statistics
import time
from typing import Any, Dict, List

from .dag_sort import (
    Block3D,
    CyclicOcclusionError,
    count_occlusion_inversions,
    naive_centroid_sort,
    naive_min_sum_sort,
    topological_depth_sort,
)
from .projection import get_projection, verify_svg_matrix_parity
from .renderer import render_svg


def generate_mixed_architecture_scene(block_count: int = 1000, seed: int = 2026) -> List[Block3D]:
    """Generate a deterministic, non-intersecting 3D architectural scene of mixed-aspect-ratio slabs & towers.

    Uses a 2D occupancy grid per Z-layer so blocks never interpenetrate in 3D, while elongated
    slabs and towers deliberately stress naive x+y+z and centroid painter's sorting.
    """
    rng = random.Random(seed)
    blocks: List[Block3D] = []
    statuses = ("ACTIVE", "ADDED", "MODIFIED", "REMOVED")
    grid_w, grid_h = 40, 40
    z_layer = 0
    bid = 0

    while len(blocks) < block_count:
        occ = [[False] * grid_h for _ in range(grid_w)]
        placed_in_layer = 0
        attempts = 0
        while len(blocks) < block_count and attempts < 4000:
            attempts += 1
            # Mix elongated horizontal slabs, vertical slabs, and compact cubes
            shape_kind = rng.random()
            if shape_kind < 0.30:
                dx, dy = rng.randint(3, 6), 1
            elif shape_kind < 0.60:
                dx, dy = 1, rng.randint(3, 6)
            elif shape_kind < 0.80:
                dx, dy = rng.randint(2, 3), rng.randint(2, 3)
            else:
                dx, dy = 1, 1

            x = rng.randint(0, grid_w - dx)
            y = rng.randint(0, grid_h - dy)
            # Check occupancy
            free = True
            for ix in range(x, x + dx):
                for iy in range(y, y + dy):
                    if occ[ix][iy]:
                        free = False
                        break
                if not free:
                    break
            if not free:
                continue
            for ix in range(x, x + dx):
                for iy in range(y, y + dy):
                    occ[ix][iy] = True

            dz = 1.0
            blocks.append(
                Block3D(
                    id=f"b{bid:04d}",
                    x=float(x),
                    y=float(y),
                    z=float(z_layer),
                    dx=float(dx),
                    dy=float(dy),
                    dz=dz,
                    label=f"N{bid}" if bid % 10 == 0 else "",
                    status=statuses[bid % len(statuses)],
                )
            )
            bid += 1
            placed_in_layer += 1
            if placed_in_layer >= 260:
                break
        z_layer += 1

    return blocks


def build_penrose_cycle_scene() -> List[Block3D]:
    """Classic 3-block non-intersecting Penrose / pinwheel cyclic isometric occlusion loop (A -> C -> B -> A)."""
    return [
        Block3D(id="A", x=0.0, y=1.0, z=2.0, dx=4.0, dy=1.0, dz=1.0, label="Bar-A", status="ADDED"),
        Block3D(id="B", x=2.0, y=0.0, z=1.0, dx=1.0, dy=4.0, dz=1.0, label="Bar-B", status="MODIFIED"),
        Block3D(id="C", x=1.0, y=2.0, z=0.0, dx=1.0, dy=1.0, dz=4.0, label="Bar-C", status="ACTIVE"),
    ]


def run_benchmark(block_count: int = 1000, runs: int = 5, seed: int = 2026) -> Dict[str, Any]:
    blocks = generate_mixed_architecture_scene(block_count=block_count, seed=seed)

    # 1. Compare occlusion inversions: naive x+y+z vs naive centroid vs exact 3D overlap DAG
    naive_min_order = naive_min_sum_sort(blocks)
    naive_cen_order = naive_centroid_sort(blocks)
    naive_min_inversions = count_occlusion_inversions(naive_min_order)
    naive_cen_inversions = count_occlusion_inversions(naive_cen_order)

    dag_times_ms: List[float] = []
    sort_rep = None
    for _ in range(runs):
        t0 = time.perf_counter()
        sort_rep = topological_depth_sort(blocks, cycle_policy="raise")
        dag_times_ms.append((time.perf_counter() - t0) * 1000.0)
    dag_inversions = count_occlusion_inversions(sort_rep.ordered_blocks)

    # 2. SVG emission latency + independent XML matrix-vs-analytic parity (isometric & 2:1 dimetric)
    iso_render_times_ms: List[float] = []
    iso_res = None
    for _ in range(runs):
        t0 = time.perf_counter()
        iso_res = render_svg(blocks, projection="isometric", scale=20.0, title="1000-Block Isometric Benchmark")
        iso_render_times_ms.append((time.perf_counter() - t0) * 1000.0)

    iso_parity = verify_svg_matrix_parity(
        iso_res.svg, blocks, get_projection("isometric"), scale=iso_res.scale, origin=iso_res.origin
    )

    dim_res = render_svg(blocks, projection="dimetric_2_1", scale=20.0, title="1000-Block Dimetric Benchmark")
    dim_parity = verify_svg_matrix_parity(
        dim_res.svg, blocks, get_projection("dimetric_2_1"), scale=dim_res.scale, origin=dim_res.origin
    )

    # 3. Classic 3-block Penrose cyclic occlusion proof
    penrose_blocks = build_penrose_cycle_scene()
    strict_caught = False
    strict_cycles: List[List[str]] = []
    try:
        topological_depth_sort(penrose_blocks, cycle_policy="raise")
    except CyclicOcclusionError as exc:
        strict_caught = True
        strict_cycles = exc.cycles

    fb_rep = topological_depth_sort(penrose_blocks, cycle_policy="fallback")

    return {
        "python_version": platform.python_version(),
        "scene_blocks": block_count,
        "seed": seed,
        "runs": runs,
        "dag_sort_benchmark": {
            "candidate_pairs_tested": sort_rep.candidate_pairs_tested,
            "total_possible_pairs": block_count * (block_count - 1) // 2,
            "prune_ratio_pct": round(
                (1.0 - sort_rep.candidate_pairs_tested / (block_count * (block_count - 1) / 2)) * 100.0, 2
            ),
            "dag_edge_count": sort_rep.dag_edge_count,
            "volume_intersections": len(sort_rep.volume_intersections),
            "dag_sort_median_ms": round(statistics.median(dag_times_ms), 3),
            "naive_min_sum_inversions": naive_min_inversions,
            "naive_centroid_inversions": naive_cen_inversions,
            "dag_sort_inversions": dag_inversions,
        },
        "svg_emission_benchmark": {
            "isometric_render_median_ms": round(statistics.median(iso_render_times_ms), 3),
            "isometric_svg_bytes": len(iso_res.svg.encode("utf-8")),
            "isometric_vertices_checked": int(iso_parity["vertices_checked"]),
            "isometric_max_err_px": float(f"{iso_parity['max_err_px']:.3e}"),
            "isometric_rmse_px": float(f"{iso_parity['rmse_px']:.3e}"),
            "dimetric_vertices_checked": int(dim_parity["vertices_checked"]),
            "dimetric_max_err_px": float(f"{dim_parity['max_err_px']:.3e}"),
        },
        "penrose_cycle_detection": {
            "blocks": len(penrose_blocks),
            "volume_intersections": len(fb_rep.volume_intersections),
            "dag_edges": fb_rep.dag_edge_count,
            "strict_mode_raised": strict_caught,
            "detected_cycles": strict_cycles,
        },
    }
