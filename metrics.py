"""Метрики топологій (бібліотечний пошук використано лише для вимірювання)."""
import networkx as nx

def cost_metrics(graph: nx.Graph) -> dict:
    """Топологічні характеристики для зв'язного графа; без перебільшень щодо реальної затримки."""
    n = len(graph)
    e = graph.number_of_edges()
    s = max(dict(graph.degree()).values()) if n else 0
    if not nx.is_connected(graph):
        raise ValueError("Характеристики D та Dсер для незв'язного графа не визначено")
    total = 0
    diameter = 0
    for _, distances in nx.all_pairs_shortest_path_length(graph):
        total += sum(distances.values())
        diameter = max(diameter, max(distances.values()))
    d_avg = total / (n*(n-1))
    return {"N": n, "E": e, "S": s, "D": diameter,
            "D_avg": d_avg, "C": n*s, "T": n*d_avg/e}
