# iso-ssr-svg

Pure-Python 3.9+ standard-library **deterministic True 30° Isometric & 2:1 Pixel-Art Dimetric Scale-Shear-Rotate (SSR) SVG renderer** with **exact 3D overlap DAG topological depth sorting**, **Tarjan SCC cyclic occlusion detection**, and **semantic architecture diff styling** (MIT-licensed, free `$0`).

## Why Naive `x+y+z` Isometric Painters Fail

Most SVG isometric diagram generators sort 3D boxes by a single scalar key such as `x_min + y_min + z_min` or centroid `cx + cy + cz`. On mixed-aspect-ratio scenes (elongated slabs, platforms, and towers), scalar sorting routinely draws foreground objects *before* background objects—creating visible painter's occlusion bugs—and silently ignores impossible cyclic overlaps (like 3-bar Penrose pinwheels).

`iso-ssr-svg` solves all three problems deterministically in pure Python:

1. **Exact SVG `<g>` SSR Affine Face Transforms** (`max_err < 1e-6 px`):
   - **True 30° Isometric** ($\cos 30^\circ = 0.8660254$, $\sin 30^\circ = 0.5$):
     - Top plane (`+Z`): `matrix(0.8660254, 0.5, -0.8660254, 0.5, tx, ty)`
     - Left face (`+Y`): `matrix(0.8660254, 0.5, 0, 1, tx, ty)`
     - Right face (`+X`): `matrix(0.8660254, -0.5, 0, 1, tx, ty)`
   - **2:1 Pixel-Art Dimetric** ($\arctan(0.5) \approx 26.565^\circ$):
     - Top plane (`+Z`): `matrix(1, 0.5, -1, 0.5, tx, ty)`
     - Left face (`+Y`): `matrix(1, 0.5, 0, 1, tx, ty)`
     - Right face (`+X`): `matrix(1, -0.5, 0, 1, tx, ty)`
   - Every visible face is an exact local `<rect>` inside a transformed `<g>`, so selectable `<text>` labels on the top plane inherit true isometric skew automatically with zero rasterization.
2. **Exact 3-Axis SAT 3D Overlap DAG + Kahn Topological Sort**:
   - Under an isometric viewing ray parallel to `(+1, +1, +1)`, two axis-aligned 3D boxes share a screen-space viewing ray if and only if their three invariant intervals `u = [x0 - y1, x1 - y0]`, `v = [y0 - z1, y1 - z0]`, and `w = [z0 - x1, z1 - x0]` strictly overlap.
   - Sweep-and-prune on `u` eliminates **88.41%** of non-overlapping pairs before building the directed front/behind graph and running a deterministic min-heap Kahn topological sort (`0` occlusion inversions).
3. **Tarjan SCC Cyclic Occlusion & 3D Penetration Detection**:
   - Detects non-intersecting Penrose-style cyclic occlusion loops (`A -> C -> B -> A`) and either raises `CyclicOcclusionError` (`--cycle-policy raise`) or records exact SCC cycle IDs (`data-cycles="1"`) in `--cycle-policy fallback`.
4. **Standardized Semantic Diff Palette**:
   - `ADDED`: `#10b981` (Emerald)
   - `MODIFIED`: `#f59e0b` (Amber)
   - `REMOVED`: `#ef4444` (Rose ghost wireframe, `fill-opacity="0.14"`, `stroke-dasharray="5 3"`)
   - `ACTIVE`: `#06b6d4` (Cyan)

## Installation & Quickstart

Zero third-party dependencies (`Python >= 3.9` stdlib).

```bash
# Render a JSON block scene to deterministic True 30-deg Isometric or 2:1 Dimetric SVG
python3 -m iso_ssr_svg render scene.json -o diagram.svg --projection isometric --scale 24 --legend

# Compute semantic architecture diff (ADDED/MODIFIED/REMOVED/ACTIVE) between two JSON scenes
python3 -m iso_ssr_svg diff before.json after.json -o diff.svg --projection isometric --json-meta

# Run the live 1,000-block DAG sort, SVG emission, XML matrix parity, and Penrose cycle benchmark
python3 -m iso_ssr_svg bench --blocks 1000 --runs 5
```

Or install in editable mode for the `iso-ssr-svg` CLI binary:

```bash
pip install -e .
```

## Verified Benchmarks & Test Results (2026-12-30)

All tests and benchmarks below were executed live on **2026-12-30** on **Python 3.9.6** with zero external dependencies:

```bash
python3 -B -m unittest discover -s tests -v
python3 -B -m iso_ssr_svg bench --blocks 1000 --runs 5
```

### Unit Test Suite
- **8/8 tests PASS** in **0.101 s** (`OK`): independent XML-parsed SVG `matrix(...)` vs analytic 3D vertex parity (`max_err < 1e-6 px` on both True 30° isometric and 2:1 dimetric), naive `x+y+z` and centroid counterexample resolution (`1` inversion → `0`), classic 3-block Penrose cyclic occlusion detection (`['A', 'B', 'C']`), 3D volume intersection flagging, semantic diff palette (`#10b981`, `#f59e0b`, `#ef4444` with `stroke-dasharray="5 3"`, `#06b6d4`) + byte-for-byte SHA-256 determinism, large-scene inversion elimination, input guards, and CLI end-to-end (`render`, `diff`, `bench`).

### Live 1,000-Block Benchmark (`bench --blocks 1000 --runs 5`, `seed=2026`, 2026-12-30)

| Metric | Measured Value | Notes |
| --- | --- | --- |
| **Naive `x+y+z` Min-Sum Sort Inversions** | **`476` inversions** | Foreground blocks wrongly drawn behind background slabs (`0` volume intersections) |
| **Naive Centroid Sort Inversions** | **`427` inversions** | Still produces `427` painter's occlusion bugs on mixed-aspect-ratio blocks |
| **Exact 3D Overlap DAG Sort Inversions** | **`0` inversions (`100%` eliminated)** | Exact Kahn topological order across **`5,874`** directed occlusion edges |
| **Sweep-and-Prune Pair Reduction** | **`88.41%` pruned** | Tested **`57,870`** of **`499,500`** possible pairs |
| **1,000-Block DAG Sort Median Latency** | **`26.994 ms`** | Pure Python 3.9.6 stdlib (`5` runs) |
| **1,000-Block Isometric SVG Render Median** | **`109.614 ms`** | **`798,484` bytes** XML (`3,000` SSR `<g transform="matrix(...)">` faces) |
| **Isometric XML Matrix vs Analytic Parity** | **`5.032e-07 px` max err** (`1.458e-07 px` RMSE) | Independently verified across **`12,000` vertices** (`< 1e-6 px` bound) |
| **2:1 Dimetric XML Matrix Parity** | **`0.0 px` max err** | Exact across **`12,000` vertices** (`26.565°` projection) |
| **3-Block Penrose Cyclic Occlusion Proof** | **`1` cycle caught (`['A', 'B', 'C']`)** | `3` disjoint blocks (`0` volume intersections, `3` edges), `CyclicOcclusionError` raised in strict mode |

## Architecture

- [`iso_ssr_svg/projection.py`](iso_ssr_svg/projection.py): True 30° isometric (`cos 30° = 0.8660254, sin 30° = 0.5`) and 2:1 dimetric (`26.565°`) projection math, SVG `matrix(...)` face generators, and independent XML matrix-vs-analytic parity verifier.
- [`iso_ssr_svg/dag_sort.py`](iso_ssr_svg/dag_sort.py): Exact 3-axis SAT isometric overlap check, sweep-and-prune `O(N log N + K)` DAG builder, Kahn topological sort, Tarjan SCC cycle detector, and occlusion inversion auditor.
- [`iso_ssr_svg/palette.py`](iso_ssr_svg/palette.py): Standardized semantic diff color palette (`ADDED`, `MODIFIED`, `REMOVED`, `ACTIVE`) and directional face luminance shading.
- [`iso_ssr_svg/renderer.py`](iso_ssr_svg/renderer.py): Deterministic SSR SVG XML emitter, pipes layer, top-plane selectable `<text>`, and `diff_scenes()` comparator.
- [`iso_ssr_svg/bench.py`](iso_ssr_svg/bench.py) & [`iso_ssr_svg/cli.py`](iso_ssr_svg/cli.py): Reproducible 1,000-block benchmark and `render`/`diff`/`bench` CLI.

## License

MIT License — Copyright (c) 2026 ta-amps.
