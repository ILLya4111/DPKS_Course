"""Побудова графів і відображення модифікованої топології."""
from __future__ import annotations
from collections import Counter
import networkx as nx
Node = tuple[int, int]

def make_graph(m: int, kind: str = "modified") -> nx.Graph:
    if m < 2 or (kind == "modified" and m % 2):
        raise ValueError("Для модифікованої решітки потрібне парне m ≥ 2")
    if kind in ("mesh", "modified"):
        graph = nx.grid_2d_graph(m, m)
        if kind == "modified":
            for i in range(0, m, 2):
                for j in range(0, m, 2):
                    graph.add_edge((i, j), (i + 1, j + 1), kind="diagonal")
                    graph.add_edge((i, j + 1), (i + 1, j), kind="diagonal")
    elif kind == "torus":
        graph = nx.grid_2d_graph(m, m, periodic=True)
    elif kind == "hypercube":
        n = m*m
        if n & (n-1):
            raise ValueError("Для гіперкуба кількість процесорів мусить бути 2^k")
        graph = nx.hypercube_graph(n.bit_length()-1)
    else:
        raise ValueError(f"Невідомий тип топології: {kind}")
    graph.graph.update(m=m, kind=kind)
    return graph


def map_to_mesh(graph: nx.Graph) -> dict:
    """Відображення модифікованої решітки на базову m×m решітку.

    Відображення вузлів тотожне; кожне діагональне ребро проектується
    на два горизонтально-вертикальні переходи. Умовна метрика навантаження
    позначає кількість віртуальних ребер, відображених на одне фізичне.
    """
    if graph.graph.get("kind") != "modified":
        raise ValueError("Відображення реалізоване для модифікованої решітки")
    m = graph.graph["m"]
    base = make_graph(m, "mesh")
    mapping = {}
    loads = Counter()
    for a, b in graph.edges:
        if base.has_edge(a, b):
            route = [a, b]
        else:
            middle = (a[0], b[1])
            route = [a, middle, b]
            assert base.has_edge(a, middle) and base.has_edge(middle, b)
        mapping[frozenset((a, b))] = route
        for x, y in zip(route, route[1:]):
            loads[frozenset((x, y))] += 1
    return {"routes": mapping, "load": loads, "max_dilation": max(map(len, mapping.values()))-1,
            "mean_dilation": sum(len(v)-1 for v in mapping.values())/len(mapping),
            "max_load": max(loads.values(), default=0), "base_edges": base.number_of_edges()}
