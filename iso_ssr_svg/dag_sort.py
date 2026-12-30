"""Exact 3D axis-aligned isometric overlap DAG topological depth sort and Tarjan SCC cycle detector."""

from __future__ import annotations

import heapq
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

EPS = 1e-9


class CyclicOcclusionError(ValueError):
    """Raised when non-intersecting 3D blocks form a cyclic painter's occlusion loop (e.g., Penrose triangle)."""

    def __init__(self, cycles: List[List[str]]) -> None:
        self.cycles = cycles
        preview = ", ".join(" -> ".join(c + [c[0]]) for c in cycles[:3])
        super().__init__(f"Detected {len(cycles)} cyclic occlusion loop(s): {preview}")


@dataclass(frozen=True)
class Block3D:
    id: str
    x: float
    y: float
    z: float
    dx: float
    dy: float
    dz: float
    label: str = ""
    status: str = "ACTIVE"
    color: Optional[str] = None

    def __post_init__(self) -> None:
        if self.dx <= 0 or self.dy <= 0 or self.dz <= 0:
            raise ValueError(f"Block {self.id!r} dimensions must be positive, got ({self.dx}, {self.dy}, {self.dz})")

    @property
    def x1(self) -> float:
        return self.x + self.dx

    @property
    def y1(self) -> float:
        return self.y + self.dy

    @property
    def z1(self) -> float:
        return self.z + self.dz

    def tie_key(self) -> Tuple[float, float, float, float, str]:
        return (self.x + self.y + self.z, self.z, self.x, self.y, self.id)

    def centroid_key(self) -> Tuple[float, float, float, float, str]:
        cx = self.x + 0.5 * self.dx
        cy = self.y + 0.5 * self.dy
        cz = self.z + 0.5 * self.dz
        return (cx + cy + cz, cz, cx, cy, self.id)


@dataclass
class SortReport:
    ordered_blocks: List[Block3D]
    block_count: int
    candidate_pairs_tested: int
    dag_edge_count: int
    cycles: List[List[str]] = field(default_factory=list)
    volume_intersections: List[Tuple[str, str]] = field(default_factory=list)
    cycle_policy: str = "raise"

    def to_summary_dict(self) -> Dict[str, object]:
        return {
            "block_count": self.block_count,
            "candidate_pairs_tested": self.candidate_pairs_tested,
            "dag_edge_count": self.dag_edge_count,
            "cycle_count": len(self.cycles),
            "cycles": self.cycles,
            "volume_intersection_count": len(self.volume_intersections),
            "volume_intersections": [list(p) for p in self.volume_intersections],
            "cycle_policy": self.cycle_policy,
        }


def boxes_overlap_in_isometric_2d(a: Block3D, b: Block3D, eps: float = EPS) -> bool:
    """Necessary and sufficient 3-axis SAT check for strict 2D isometric/dimetric screen-footprint overlap.

    A viewing ray parallel to (+1, +1, +1) has invariant (x - y, y - z, z - x). Two axis-aligned boxes
    share an interior viewing ray iff all three projected intervals strictly intersect.
    """
    # Axis 1: u = x - y in [x0 - y1, x1 - y0]
    if (a.x1 - a.y) <= (b.x - b.y1) + eps or (b.x1 - b.y) <= (a.x - a.y1) + eps:
        return False
    # Axis 2: v = y - z in [y0 - z1, y1 - z0]
    if (a.y1 - a.z) <= (b.y - b.z1) + eps or (b.y1 - b.z) <= (a.y - a.z1) + eps:
        return False
    # Axis 3: w = z - x in [z0 - x1, z1 - x0]
    if (a.z1 - a.x) <= (b.z - b.x1) + eps or (b.z1 - b.x) <= (a.z - a.x1) + eps:
        return False
    return True


def boxes_intersect_3d(a: Block3D, b: Block3D, eps: float = EPS) -> bool:
    return (
        (a.x < b.x1 - eps and b.x < a.x1 - eps)
        and (a.y < b.y1 - eps and b.y < a.y1 - eps)
        and (a.z < b.z1 - eps and b.z < a.z1 - eps)
    )


def occlusion_relation(a: Block3D, b: Block3D, eps: float = EPS) -> int:
    """Return -1 if a is strictly behind b (draw a before b), +1 if b behind a, 0 if disjoint/penetrating."""
    if not boxes_overlap_in_isometric_2d(a, b, eps=eps):
        return 0
    a_behind = (a.x1 <= b.x + eps) or (a.y1 <= b.y + eps) or (a.z1 <= b.z + eps)
    b_behind = (b.x1 <= a.x + eps) or (b.y1 <= a.y + eps) or (b.z1 <= a.z + eps)
    if a_behind and not b_behind:
        return -1
    if b_behind and not a_behind:
        return 1
    return 0


def build_occlusion_dag(
    blocks: Sequence[Block3D],
) -> Tuple[List[List[int]], List[int], int, int, List[Tuple[str, str]]]:
    """Build exact directed painter's-order graph (u -> v means u must draw before v) via sweep-and-prune."""
    n = len(blocks)
    adj: List[List[int]] = [[] for _ in range(n)]
    indeg: List[int] = [0] * n
    intersections: List[Tuple[str, str]] = []
    candidate_pairs = 0
    edge_count = 0

    # Precompute 1D intervals for fast 3-axis SAT + sweep-and-prune
    u0 = [b.x - b.y1 for b in blocks]
    u1 = [b.x1 - b.y for b in blocks]
    v0 = [b.y - b.z1 for b in blocks]
    v1 = [b.y1 - b.z for b in blocks]
    w0 = [b.z - b.x1 for b in blocks]
    w1 = [b.z1 - b.x for b in blocks]
    x0 = [b.x for b in blocks]
    x1 = [b.x1 for b in blocks]
    y0 = [b.y for b in blocks]
    y1 = [b.y1 for b in blocks]
    z0 = [b.z for b in blocks]
    z1 = [b.z1 for b in blocks]

    order_by_u = sorted(range(n), key=lambda i: u0[i])
    active: List[Tuple[float, int]] = []  # min-heap by u1

    for idx in order_by_u:
        cur_u0 = u0[idx]
        cur_u1 = u1[idx]
        while active and active[0][0] <= cur_u0 + EPS:
            heapq.heappop(active)

        cur_v0, cur_v1 = v0[idx], v1[idx]
        cur_w0, cur_w1 = w0[idx], w1[idx]
        cur_x0, cur_x1 = x0[idx], x1[idx]
        cur_y0, cur_y1 = y0[idx], y1[idx]
        cur_z0, cur_z1 = z0[idx], z1[idx]

        for _, other in active:
            candidate_pairs += 1
            # Axis 1 (u) already guaranteed to overlap strictly by active sweep window
            if cur_v1 <= v0[other] + EPS or v1[other] <= cur_v0 + EPS:
                continue
            if cur_w1 <= w0[other] + EPS or w1[other] <= cur_w0 + EPS:
                continue

            a_behind = (cur_x1 <= x0[other] + EPS) or (cur_y1 <= y0[other] + EPS) or (cur_z1 <= z0[other] + EPS)
            b_behind = (x1[other] <= cur_x0 + EPS) or (y1[other] <= cur_y0 + EPS) or (z1[other] <= cur_z0 + EPS)
            if a_behind and not b_behind:
                adj[idx].append(other)
                indeg[other] += 1
                edge_count += 1
            elif b_behind and not a_behind:
                adj[other].append(idx)
                indeg[idx] += 1
                edge_count += 1
            elif (
                cur_x0 < x1[other] - EPS
                and x0[other] < cur_x1 - EPS
                and cur_y0 < y1[other] - EPS
                and y0[other] < cur_y1 - EPS
                and cur_z0 < z1[other] - EPS
                and z0[other] < cur_z1 - EPS
            ):
                pair = tuple(sorted((blocks[idx].id, blocks[other].id)))
                intersections.append((pair[0], pair[1]))

        heapq.heappush(active, (cur_u1, idx))

    return adj, indeg, candidate_pairs, edge_count, intersections


def _tarjan_scc_cycles(adj: List[List[int]], subset: List[int], blocks: Sequence[Block3D]) -> List[List[str]]:
    """Find all strongly connected components of size >= 2 within subset (exact cyclic occlusion loops)."""
    allowed = set(subset)
    index_counter = 0
    indices: Dict[int, int] = {}
    lowlink: Dict[int, int] = {}
    stack: List[int] = []
    on_stack: set = set()
    cycles: List[List[str]] = []

    def strongconnect(v: int) -> None:
        nonlocal index_counter
        indices[v] = index_counter
        lowlink[v] = index_counter
        index_counter += 1
        stack.append(v)
        on_stack.add(v)

        for w in adj[v]:
            if w not in allowed:
                continue
            if w not in indices:
                strongconnect(w)
                if lowlink[w] < lowlink[v]:
                    lowlink[v] = lowlink[w]
            elif w in on_stack:
                if indices[w] < lowlink[v]:
                    lowlink[v] = indices[w]

        if lowlink[v] == indices[v]:
            comp: List[int] = []
            while True:
                w = stack.pop()
                on_stack.remove(w)
                comp.append(w)
                if w == v:
                    break
            if len(comp) >= 2:
                cycles.append(sorted(blocks[i].id for i in comp))

    for v in sorted(subset):
        if v not in indices:
            strongconnect(v)

    cycles.sort()
    return cycles


def topological_depth_sort(
    blocks: Sequence[Block3D],
    *,
    cycle_policy: str = "raise",
) -> SortReport:
    """Order 3D blocks strictly back-to-front via exact 3D overlap DAG + Kahn topological sort.

    cycle_policy:
      - "raise": raise CyclicOcclusionError when cyclic overlap loops exist (default).
      - "fallback": record exact Tarjan SCC cycles in SortReport and break cycles deterministically by tie_key.
    """
    if cycle_policy not in {"raise", "fallback"}:
        raise ValueError(f"Unsupported cycle_policy {cycle_policy!r}; expected 'raise' or 'fallback'")

    seen_ids = set()
    for b in blocks:
        if b.id in seen_ids:
            raise ValueError(f"Duplicate block id {b.id!r}")
        seen_ids.add(b.id)

    n = len(blocks)
    adj, indeg, cand_pairs, edge_count, intersections = build_occlusion_dag(blocks)

    # Kahn's topological sort with deterministic tie_key min-heap
    heap: List[Tuple[Tuple[float, float, float, float, str], int]] = []
    for i in range(n):
        if indeg[i] == 0:
            heapq.heappush(heap, (blocks[i].tie_key(), i))

    order_indices: List[int] = []
    emitted = [False] * n

    def drain_heap() -> None:
        while heap:
            _, u = heapq.heappop(heap)
            if emitted[u]:
                continue
            emitted[u] = True
            order_indices.append(u)
            for v in adj[u]:
                indeg[v] -= 1
                if indeg[v] == 0 and not emitted[v]:
                    heapq.heappush(heap, (blocks[v].tie_key(), v))

    drain_heap()

    cycles: List[List[str]] = []
    if len(order_indices) < n:
        remaining = [i for i in range(n) if not emitted[i]]
        cycles = _tarjan_scc_cycles(adj, remaining, blocks)
        if cycle_policy == "raise":
            raise CyclicOcclusionError(cycles)
        # Fallback: break remaining cycles deterministically by smallest tie_key
        while len(order_indices) < n:
            rem = [i for i in range(n) if not emitted[i]]
            pick = min(rem, key=lambda idx: (indeg[idx], blocks[idx].tie_key()))
            emitted[pick] = True
            order_indices.append(pick)
            for v in adj[pick]:
                indeg[v] -= 1
                if indeg[v] == 0 and not emitted[v]:
                    heapq.heappush(heap, (blocks[v].tie_key(), v))
            drain_heap()

    ordered = [blocks[i] for i in order_indices]
    return SortReport(
        ordered_blocks=ordered,
        block_count=n,
        candidate_pairs_tested=cand_pairs,
        dag_edge_count=edge_count,
        cycles=cycles,
        volume_intersections=intersections,
        cycle_policy=cycle_policy,
    )


def naive_min_sum_sort(blocks: Sequence[Block3D]) -> List[Block3D]:
    """Baseline naive painter's sort using only (x_min + y_min + z_min, z_min, x_min, y_min)."""
    return sorted(blocks, key=lambda b: b.tie_key())


def naive_centroid_sort(blocks: Sequence[Block3D]) -> List[Block3D]:
    """Baseline naive painter's sort using box centroids (cx + cy + cz)."""
    return sorted(blocks, key=lambda b: b.centroid_key())


def count_occlusion_inversions(ordered_blocks: Sequence[Block3D]) -> int:
    """Count exact directed occlusion violations (pairs where a front block is drawn BEFORE a back block)."""
    n = len(ordered_blocks)
    pos_of = {ordered_blocks[i].id: i for i in range(n)}
    adj, _, _, _, _ = build_occlusion_dag(ordered_blocks)
    inversions = 0
    for u in range(n):
        pos_u = pos_of[ordered_blocks[u].id]
        for v in adj[u]:
            # Edge u -> v means u MUST be drawn BEFORE v (pos_u < pos_v)
            if pos_u > pos_of[ordered_blocks[v].id]:
                inversions += 1
    return inversions
