"""Comprehensive unittest suite for iso-ssr-svg."""

from __future__ import annotations

import io
import json
import math
import tempfile
import unittest
import xml.etree.ElementTree as ET
from contextlib import redirect_stdout
from pathlib import Path

from iso_ssr_svg.bench import build_penrose_cycle_scene, generate_mixed_architecture_scene, run_benchmark
from iso_ssr_svg.cli import main as cli_main
from iso_ssr_svg.dag_sort import (
    Block3D,
    CyclicOcclusionError,
    count_occlusion_inversions,
    naive_centroid_sort,
    naive_min_sum_sort,
    topological_depth_sort,
)
from iso_ssr_svg.palette import DIFF_PALETTE
from iso_ssr_svg.projection import COS30, DIMETRIC_ANGLE_DEG, SIN30, get_projection, verify_svg_matrix_parity
from iso_ssr_svg.renderer import PipeSpec, diff_scenes, render_svg


class TestIsoSSRSVG(unittest.TestCase):
    def test_exact_isometric_and_dimetric_svg_matrix_parity(self) -> None:
        blocks = [
            Block3D(id="base", x=0, y=0, z=0, dx=4, dy=3, dz=1, label="Base", status="ACTIVE"),
            Block3D(id="tower", x=1, y=1, z=1, dx=2, dy=2, dz=3, label="Tower", status="ADDED"),
            Block3D(id="wing", x=4, y=0, z=0, dx=2, dy=4, dz=2, label="Wing", status="MODIFIED"),
        ]
        self.assertAlmostEqual(COS30, 0.8660254037844386, places=12)
        self.assertEqual(SIN30, 0.5)
        self.assertAlmostEqual(DIMETRIC_ANGLE_DEG, 26.565051, places=5)

        for proj_name in ("isometric", "dimetric_2_1"):
            res = render_svg(blocks, projection=proj_name, scale=24.0, title=f"Parity {proj_name}")
            # Verify emitted SVG parses cleanly as XML
            root = ET.fromstring(res.svg)
            self.assertEqual(root.attrib["data-projection"], proj_name)
            if proj_name == "isometric":
                self.assertIn("matrix(0.8660254, 0.5, -0.8660254, 0.5,", res.svg)
                self.assertIn("matrix(0.8660254, 0.5, 0, 1,", res.svg)
                self.assertIn("matrix(0.8660254, -0.5, 0, 1,", res.svg)
            else:
                self.assertIn("matrix(1, 0.5, -1, 0.5,", res.svg)
                self.assertIn("matrix(1, 0.5, 0, 1,", res.svg)
                self.assertIn("matrix(1, -0.5, 0, 1,", res.svg)

            parity = verify_svg_matrix_parity(res.svg, blocks, get_projection(proj_name), res.scale, res.origin)
            self.assertEqual(int(parity["vertices_checked"]), len(blocks) * 3 * 4)
            self.assertLess(parity["max_err_px"], 1e-6)

    def test_naive_sort_counterexample_resolved_by_overlap_dag(self) -> None:
        # Block A is strictly behind B (x_A^1 = 1 <= x_B^0 = 1), yet both naive min-sum and centroid sort B before A!
        a = Block3D(id="A", x=0.0, y=5.0, z=0.0, dx=1.0, dy=1.0, dz=1.0)
        b = Block3D(id="B", x=1.0, y=0.0, z=0.0, dx=1.0, dy=6.0, dz=1.0)
        scene = [a, b]

        self.assertEqual([x.id for x in naive_min_sum_sort(scene)], ["B", "A"])
        self.assertEqual(count_occlusion_inversions(naive_min_sum_sort(scene)), 1)
        self.assertEqual([x.id for x in naive_centroid_sort(scene)], ["B", "A"])
        self.assertEqual(count_occlusion_inversions(naive_centroid_sort(scene)), 1)

        rep = topological_depth_sort(scene)
        self.assertEqual([x.id for x in rep.ordered_blocks], ["A", "B"])
        self.assertEqual(count_occlusion_inversions(rep.ordered_blocks), 0)
        self.assertEqual(rep.dag_edge_count, 1)

    def test_penrose_three_block_cyclic_occlusion_detected(self) -> None:
        penrose = build_penrose_cycle_scene()
        with self.assertRaises(CyclicOcclusionError) as ctx:
            topological_depth_sort(penrose, cycle_policy="raise")
        self.assertEqual(ctx.exception.cycles, [["A", "B", "C"]])

        fb = topological_depth_sort(penrose, cycle_policy="fallback")
        self.assertEqual(fb.cycles, [["A", "B", "C"]])
        self.assertEqual(fb.volume_intersections, [])
        self.assertEqual(fb.dag_edge_count, 3)

        svg_res = render_svg(penrose, cycle_policy="fallback")
        root = ET.fromstring(svg_res.svg)
        self.assertEqual(root.attrib["data-cycles"], "1")

    def test_3d_volume_intersection_flagged(self) -> None:
        a = Block3D(id="p1", x=0, y=0, z=0, dx=2, dy=2, dz=2)
        b = Block3D(id="p2", x=1, y=1, z=1, dx=2, dy=2, dz=2)
        rep = topological_depth_sort([a, b])
        self.assertEqual(rep.volume_intersections, [("p1", "p2")])

    def test_semantic_diff_palette_and_ghost_wireframe(self) -> None:
        before = [
            Block3D(id="db", x=0, y=0, z=0, dx=2, dy=2, dz=1, label="DB"),
            Block3D(id="api", x=3, y=0, z=0, dx=2, dy=2, dz=1, label="API v1"),
            Block3D(id="legacy", x=0, y=3, z=0, dx=2, dy=2, dz=1, label="Legacy"),
        ]
        after = [
            Block3D(id="db", x=0, y=0, z=0, dx=2, dy=2, dz=1, label="DB"),
            Block3D(id="api", x=3, y=0, z=0, dx=2, dy=2, dz=2, label="API v2"),
            Block3D(id="cache", x=3, y=3, z=0, dx=2, dy=2, dz=1, label="Redis"),
        ]
        merged, counts = diff_scenes(before, after)
        self.assertEqual(counts, {"ADDED": 1, "MODIFIED": 1, "REMOVED": 1, "ACTIVE": 1})

        res = render_svg(
            merged,
            pipes=[PipeSpec(src="api", dst="db"), PipeSpec(src="api", dst="cache", dashed=True)],
            show_legend=True,
        )
        for hx in (DIFF_PALETTE["ADDED"], DIFF_PALETTE["MODIFIED"], DIFF_PALETTE["REMOVED"], DIFF_PALETTE["ACTIVE"]):
            self.assertIn(hx, res.svg)
        self.assertIn('stroke-dasharray="5 3"', res.svg)
        self.assertIn("<text ", res.svg)
        self.assertIn(">Redis</text>", res.svg)

        # Deterministic byte-for-byte reproducibility
        res2 = render_svg(
            merged,
            pipes=[PipeSpec(src="api", dst="db"), PipeSpec(src="api", dst="cache", dashed=True)],
            show_legend=True,
        )
        self.assertEqual(res.sha256, res2.sha256)

    def test_large_scene_dag_eliminates_all_inversions(self) -> None:
        blocks = generate_mixed_architecture_scene(block_count=250, seed=2026)
        naive_inv = count_occlusion_inversions(naive_min_sum_sort(blocks))
        self.assertGreater(naive_inv, 0)
        rep = topological_depth_sort(blocks)
        self.assertEqual(count_occlusion_inversions(rep.ordered_blocks), 0)
        self.assertEqual(rep.volume_intersections, [])

    def test_input_validation_guards(self) -> None:
        with self.assertRaises(ValueError):
            Block3D(id="bad", x=0, y=0, z=0, dx=0, dy=1, dz=1)
        with self.assertRaises(ValueError):
            get_projection("cabinet")
        dup = [
            Block3D(id="same", x=0, y=0, z=0, dx=1, dy=1, dz=1),
            Block3D(id="same", x=2, y=0, z=0, dx=1, dy=1, dz=1),
        ]
        with self.assertRaises(ValueError):
            topological_depth_sort(dup)
        with self.assertRaises(ValueError):
            topological_depth_sort(dup[:1], cycle_policy="ignore")

    def test_cli_render_diff_and_bench(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            b_json = tmp / "before.json"
            a_json = tmp / "after.json"
            out_render = tmp / "rendered.svg"
            out_diff = tmp / "diff.svg"

            b_json.write_text(
                json.dumps({"blocks": [{"id": "n1", "x": 0, "y": 0, "z": 0, "dx": 2, "dy": 2, "dz": 1, "label": "N1"}]}),
                encoding="utf-8",
            )
            a_json.write_text(
                json.dumps(
                    {
                        "blocks": [
                            {"id": "n1", "x": 0, "y": 0, "z": 0, "dx": 2, "dy": 2, "dz": 1, "label": "N1"},
                            {"id": "n2", "x": 3, "y": 0, "z": 0, "dx": 2, "dy": 2, "dz": 2, "label": "N2"},
                        ],
                        "pipes": [{"src": "n1", "dst": "n2"}],
                    }
                ),
                encoding="utf-8",
            )

            self.assertEqual(cli_main(["render", str(a_json), "-o", str(out_render), "--projection", "isometric"]), 0)
            self.assertTrue(out_render.is_file())
            ET.fromstring(out_render.read_text(encoding="utf-8"))

            self.assertEqual(cli_main(["diff", str(b_json), str(a_json), "-o", str(out_diff)]), 0)
            diff_svg = out_diff.read_text(encoding="utf-8")
            self.assertIn("#10b981", diff_svg)
            self.assertIn("#06b6d4", diff_svg)

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main(["bench", "--blocks", "120", "--runs", "2"])
            self.assertEqual(rc, 0)
            bench_data = json.loads(buf.getvalue())
            self.assertEqual(bench_data["dag_sort_benchmark"]["dag_sort_inversions"], 0)
            self.assertTrue(bench_data["penrose_cycle_detection"]["strict_mode_raised"])


if __name__ == "__main__":
    unittest.main()
