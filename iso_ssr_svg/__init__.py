"""iso-ssr-svg: Deterministic True 30-deg Isometric & 2:1 Dimetric SSR SVG renderer with exact 3D overlap DAG sorting."""

from .bench import run_benchmark
from .dag_sort import (
    Block3D,
    CyclicOcclusionError,
    SortReport,
    count_occlusion_inversions,
    naive_centroid_sort,
    naive_min_sum_sort,
    topological_depth_sort,
)
from .palette import DIFF_PALETTE, FaceColors, face_colors_for_status
from .projection import (
    COS30,
    DIMETRIC_ANGLE_DEG,
    SIN30,
    ProjectionSpec,
    SSRMatrix,
    face_matrices_for_block,
    get_projection,
    verify_svg_matrix_parity,
)
from .renderer import PipeSpec, RenderResult, diff_scenes, render_svg

__all__ = [
    "Block3D",
    "COS30",
    "CyclicOcclusionError",
    "DIFF_PALETTE",
    "DIMETRIC_ANGLE_DEG",
    "FaceColors",
    "PipeSpec",
    "ProjectionSpec",
    "RenderResult",
    "SIN30",
    "SSRMatrix",
    "SortReport",
    "count_occlusion_inversions",
    "diff_scenes",
    "face_colors_for_status",
    "face_matrices_for_block",
    "get_projection",
    "naive_centroid_sort",
    "naive_min_sum_sort",
    "render_svg",
    "run_benchmark",
    "topological_depth_sort",
    "verify_svg_matrix_parity",
]

__version__ = "0.1.0"
