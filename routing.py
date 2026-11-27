"""Топологічно орієнтовані алгоритми маршрутизації."""
from __future__ import annotations
from dataclasses import dataclass
import networkx as nx
Node = tuple[int, int]

def neighbors_order(graph: nx.Graph, current: Node, target: Node) -> list[Node]:
    """Сусіди впорядковані за близькістю до цілі й за типом переходу.
    Не використовує відстані в графі чи готовий пошук маршруту.
    """
    def key(candidate: Node):
        dr = abs(target[0]-candidate[0])
        dc = abs(target[1]-candidate[1])
        return (dr+dc, max(dr,dc), 0 if graph[current][candidate].get("kind") == "diagonal" else 1,
                candidate)
    return sorted(graph.neighbors(current), key=key)


def one_to_one(graph: nx.Graph, source: Node, target: Node,
               failed_nodes: set[Node] | None = None,
               failed_edges: set[frozenset[Node]] | None = None) -> list[Node] | None:
    """Координатно-пріоритетна пошарова маршрутизація (КППМ).

    На такті k розглядаються *всі* досяжні за k переходів вершини.
    Для кожної з них кандидати впорядковуються за координатною близькістю
    до цілі, а при рівності перевага надається діагоналі у блоці 2×2.
    Нову вершину закріплюємо за найранішим шаром і запам'ятовуємо її попередника.
    Це гарантує мінімальну кількість переходів для незважених каналів, навіть
    за відмов вузлів/ребер. Не використовує Дейкстру або готові функції
    пошуку маршруту NetworkX. За принципом шарів має спорідненість із BFS,
    але вибір сусіда спирається на координати та структуру топології.
    """
    bad = failed_nodes if failed_nodes is not None else set()
    broken = failed_edges if failed_edges is not None else set()
    if source not in graph or target not in graph or source in bad or target in bad:
        return None
    if source == target:
        return [source]

    parents: dict[Node, Node | None] = {source: None}
    frontier = [source]
    while frontier:
        next_frontier: list[Node] = []
        for current in frontier:
            for candidate in neighbors_order(graph, current, target):
                if (candidate in parents or candidate in bad or
                        frozenset((current, candidate)) in broken):
                    continue
                parents[candidate] = current
                if candidate == target:
                    path = [target]
                    while path[-1] != source:
                        parent = parents[path[-1]]
                        assert parent is not None
                        path.append(parent)
                    return list(reversed(path))
                next_frontier.append(candidate)
        frontier = next_frontier
    return None


@dataclass
class BroadcastResult:
    reached: set[Node]
    parents: dict[Node, Node | None]
    rounds: dict[Node, int]
    transmissions: int


def one_to_all(graph: nx.Graph, source: Node, failed_nodes: set[Node] | None = None,
               failed_edges: set[frozenset[Node]] | None = None) -> BroadcastResult:
    """Власний топологічний broadcast через фронт хвиль.

    За такт вузол може надсилати копії по всіх вільних суміжних каналах.
    Підраховуємо лише пересилання до раніше неохопленого вузла.
    """
    bad = failed_nodes or set()
    broken = failed_edges or set()
    if source not in graph or source in bad:
        return BroadcastResult(set(), {}, {}, 0)
    parents: dict[Node, Node | None] = {source: None}
    rounds = {source: 0}
    frontier = [source]
    time = 0
    while frontier:
        time += 1
        following = []
        for node in sorted(frontier):
            for neighbor in sorted(graph.neighbors(node)):
                if neighbor in bad or neighbor in parents or frozenset((node, neighbor)) in broken:
                    continue
                parents[neighbor] = node
                rounds[neighbor] = time
                following.append(neighbor)
        frontier = following
    return BroadcastResult(set(parents), parents, rounds, len(parents)-1)


def all_to_all(graph: nx.Graph, failed_nodes: set[Node] | None = None,
               failed_edges: set[frozenset[Node]] | None = None) -> dict:
    """Власне ALL-TO-ALL: послідовні топологічні broadcast для кожного джерела.

    Тривалість — сума тактів розсилань. Це послідовна, не одночасна модель,
    тому не претендуємо на імітацію конкурентного обміну чи пропускної здатності.
    """
    bad = failed_nodes or set()
    sources = [v for v in graph.nodes if v not in bad]
    total_rounds = 0
    total_transmissions = 0
    delivered = 0
    for source in sources:
        result = one_to_all(graph, source, bad, failed_edges)
        total_rounds += max(result.rounds.values(), default=0)
        total_transmissions += result.transmissions
        delivered += len(result.reached)-1
    required = len(sources) * (len(sources)-1)
    return {"sources": len(sources), "delivered": delivered, "required": required,
            "transmissions": total_transmissions, "rounds": total_rounds,
            "complete": delivered == required}
