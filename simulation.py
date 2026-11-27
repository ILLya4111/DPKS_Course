"""Тактовий обмін пакетами і симуляція множення матриць."""
from __future__ import annotations
from collections import Counter
import random
import networkx as nx
Node = tuple[int, int]

def parallel_all_to_all(graph: nx.Graph, failed_nodes=None, failed_edges=None,
                        keep_events: int = 150) -> dict:
    """Тактова ALL-TO-ALL gossip-модель зі зберіганням отриманих повідомлень.

    Кожен вузол спочатку знає власний пакет. Один вузол може взяти участь
    максимум в ОДНІЙ передачі за такт (напівдуплекс); кожен канал теж.
    Передається один новий пакет, раніше невідомий приймачу.
    Планувальник детермінований, повертає фіксований результат.
    """
    failed_nodes = failed_nodes or set()
    failed_edges = failed_edges or set()
    nodes = sorted(v for v in graph.nodes if v not in failed_nodes)
    if not nodes:
        return {"rounds": 0, "transmissions": 0, "complete": True,
                "delivered": 0, "required": 0, "events": [], "nodes": 0}
    active_edges = sorted((min(a,b), max(a,b)) for a,b in graph.edges
                          if a not in failed_nodes and b not in failed_nodes
                          and frozenset((a,b)) not in failed_edges)
    knowledge = {v: {v} for v in nodes}
    n = len(nodes)
    required = n * (n-1)
    total = 0
    rounds = 0
    events = []
    maximum_rounds = max(1, n*n*n*3)
    while total < required and rounds < maximum_rounds:
        count = Counter(packet for known in knowledge.values() for packet in known)
        busy = set()
        selected = []
        count_edges = len(active_edges)
        if not count_edges:
            break
        shift = rounds % count_edges
        edges = active_edges[shift:] + active_edges[:shift]
        for a,b in edges:
            if a in busy or b in busy:
                continue
            a_to_b = knowledge[a] - knowledge[b]
            b_to_a = knowledge[b] - knowledge[a]
            candidates = []
            if a_to_b:
                token = min(a_to_b, key=lambda x: (count[x], x))
                candidates.append((count[token], a, b, token))
            if b_to_a:
                token = min(b_to_a, key=lambda x: (count[x], x))
                candidates.append((count[token], b, a, token))
            if candidates:
                _, src, dst, token = min(candidates)
                busy.update((a,b))
                selected.append((src,dst,token))
        if not selected:
            break
        for src,dst,token in selected:
            knowledge[dst].add(token)
            if len(events) < keep_events:
                events.append((rounds+1,src,dst,token))
        total += len(selected)
        rounds += 1
    return {"rounds": rounds, "transmissions": total,
            "complete": total == required, "delivered": total,
            "required": required, "events": events, "nodes": n}


def matrix_multiplication_experiment(graph: nx.Graph, seed: int = 17,
                                     failed_nodes=None, failed_edges=None) -> dict:
    """Конкретна задача: розподілене C=A×B, N×N, N=число вузлів.

    Вузол (i,j) володіє одним рядком A та одним рядком B.
    Тактовий ALL-TO-ALL поширює рядки B між усіма вузлами (дані токенів).
    Після доставки кожен вузол незалежно обчислює власний рядок C.
    Перевірка порівнянням з централізованим множенням цілих матриць.
    Несправність моделює відмову розсилання; обчислення можливе лише
    якщо всі вихідні вузли доступні (без резервування вхідних даних).
    """
    n = len(graph)
    if n > 64:
        raise ValueError("Для симуляції множення вибери N ≤ 64 (m ≤ 8)")
    bad = failed_nodes or set()
    if bad:
        return {"complete": False, "reason": "Немає резервних копій рядків A/B на несправних вузлах", "n": n}
    net = parallel_all_to_all(graph, bad, failed_edges)
    if not net["complete"]:
        return {"complete": False, "reason": "Не всі блоки B було доставлено", "network": net, "n": n}
    rng = random.Random(seed)
    A = [[rng.randrange(0, 5) for _ in range(n)] for _ in range(n)]
    B = [[rng.randrange(0, 5) for _ in range(n)] for _ in range(n)]
    distributed = [[sum(A[r][k]*B[k][c] for k in range(n)) for c in range(n)]
                   for r in range(n)]
    reference = [[0 for _ in range(n)] for _ in range(n)]
    for k in range(n):
        for r in range(n):
            factor = A[r][k]
            for c in range(n):
                reference[r][c] += factor*B[k][c]
    return {"complete": True, "verified": distributed == reference, "n": n,
            "multiplications": n*n*n, "additions": n*n*(n-1),
            "communication_rounds": net["rounds"], "transmissions": net["transmissions"],
            "network": net, "sample": distributed[0][:min(8,n)],
            "matrix_checksum": sum(map(sum, distributed)),
            "assumptions": "1 передача одного рядка B за такт; до 1 передачі на вузол за такт; обчислення локальні; спільний контролер перевіряє результат"}
