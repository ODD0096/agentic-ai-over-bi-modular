"""The graph assembler: deduplicated nodes and edges, bounded traversal, stable serialisation.

No network or model call happens here and no edge is ever added to fill a gap. Traversal is breadth-first with a
visited set (cycles are safe) and a depth cap; the certainty of a reached node is the weakest edge on its best path,
so an impact path through one possible link is possible, not confirmed.
"""

from __future__ import annotations

import hashlib
import json
from collections import deque
from typing import Any, Iterable

from .model import KINDS, STAGES, Edge, Node

RANK = {"confirmed": 2, "possible": 1, "unknown": 0}
MAX_DEPTH = 6
MAX_NODES = 200
MAX_EDGES = 400


class Graph:
    def __init__(self) -> None:
        self.nodes: dict[str, Node] = {}
        self.edges: dict[str, Edge] = {}

    # ------------------------------------------------------------------ building (idempotent)

    def add(self, node: Node) -> Node:
        """Add a node once; adding the same object again returns the first one (a replayed event is not a new node)."""
        return self.nodes.setdefault(node.id, node)

    def link(self, e: Edge) -> Edge | None:
        """Add an edge once, only between nodes the graph holds (an edge to a hidden node is dropped, never kept as a
        dangling reference)."""
        if e.src not in self.nodes or e.dst not in self.nodes or e.src == e.dst:
            return None
        return self.edges.setdefault(e.id, e)

    def out_edges(self, nid: str) -> list[Edge]:
        return [e for e in self.edges.values() if e.src == nid]

    def in_edges(self, nid: str) -> list[Edge]:
        return [e for e in self.edges.values() if e.dst == nid]

    # ------------------------------------------------------------------ traversal

    def walk(
        self, start: str, direction: str, max_depth: int = 3, *, cap: int = MAX_DEPTH
    ) -> dict[str, dict[str, Any]]:
        """Nodes reached from ``start`` (``downstream`` follows edges forward, ``upstream`` backward) within
        ``max_depth`` hops: {node id: {depth, certainty, via}}. The start node itself is not in the result."""
        if start not in self.nodes:
            return {}
        depth_cap = max(1, min(int(max_depth), cap))
        fwd = direction != "upstream"
        adj: dict[str, list[Edge]] = {}
        for e in self.edges.values():
            adj.setdefault(e.src if fwd else e.dst, []).append(e)
        best: dict[str, dict[str, Any]] = {}
        queue: deque[tuple[str, int, str]] = deque([(start, 0, "confirmed")])
        seen = {start: (0, RANK["confirmed"])}
        while queue:
            nid, d, cert = queue.popleft()
            if d >= depth_cap:
                continue
            for e in sorted(adj.get(nid, []), key=lambda x: x.id):
                nxt = e.dst if fwd else e.src
                c = min((cert, e.certainty), key=lambda k: RANK[k])
                prev = seen.get(nxt)
                if prev is not None and prev[1] >= RANK[c]:
                    continue
                seen[nxt] = (d + 1, RANK[c])
                if nxt != start:
                    best[nxt] = {"depth": d + 1, "certainty": c, "via": e.id}
                queue.append((nxt, d + 1, c))
        return best

    def subgraph(self, ids: Iterable[str]) -> "Graph":
        keep = set(ids)
        g = Graph()
        for nid in keep:
            if nid in self.nodes:
                g.nodes[nid] = self.nodes[nid]
        for e in self.edges.values():
            if e.src in g.nodes and e.dst in g.nodes:
                g.edges[e.id] = e
        return g

    # ------------------------------------------------------------------ output

    def ordered_nodes(self, view: str) -> list[Node]:
        order = {s: i for i, s in enumerate(STAGES.get(view, STAGES["module"]))}
        kinds = {
            k: i for i, k in enumerate(KINDS)
        }  # within a stage, in flow order (a system before its tables)
        return sorted(
            self.nodes.values(),
            key=lambda n: (
                order.get(n.stage, 99),
                kinds.get(n.kind, 99),
                n.label.lower(),
                n.id,
            ),
        )

    def serialise(
        self, view: str, *, limit: int = MAX_NODES, pinned: Iterable[str] = ()
    ) -> dict[str, Any]:
        """Nodes in stage order and edges between them, cut to ``limit`` nodes (pinned ones kept first) and
        ``2 × limit`` edges; ``truncated`` says when anything was left out."""
        limit = max(1, min(int(limit), MAX_NODES))
        nodes = self.ordered_nodes(view)
        pin = [n for n in nodes if n.id in set(pinned)]
        rest = [n for n in nodes if n.id not in set(pinned)]
        kept = (pin + rest)[:limit]
        ids = {n.id for n in kept}
        kept = [n for n in nodes if n.id in ids]  # back in stage order
        edges = sorted(
            (e for e in self.edges.values() if e.src in ids and e.dst in ids),
            key=lambda e: (e.src, e.dst, e.relation, e.evidence_class),
        )
        cap = min(MAX_EDGES, 2 * limit)
        truncated = len(nodes) > len(kept) or len(edges) > cap
        edges = edges[:cap]
        body = {
            "nodes": [n.public() for n in kept],
            "edges": [e.public() for e in edges],
        }
        version = hashlib.sha256(
            json.dumps(body, sort_keys=True, default=str).encode()
        ).hexdigest()[:20]
        observed = [n.last_observed_at for n in kept if n.last_observed_at]
        return {
            **body,
            "graph_version": version,
            "data_as_of": max(observed) if observed else None,
            "truncated": truncated,
            "total_nodes": len(nodes),
            "total_edges": len(self.edges),
        }
