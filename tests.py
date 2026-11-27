"""Автоматичні перевірки модулів курсового проєкту."""
import networkx as nx
from topology import make_graph, map_to_mesh
from metrics import cost_metrics
from routing import one_to_one, one_to_all, all_to_all
from simulation import parallel_all_to_all, matrix_multiplication_experiment

def validate_graph(m: int) -> None:
    graph = make_graph(m)
    expected_edges = 2*m*(m-1)+m*m//2
    assert graph.number_of_edges() == expected_edges
    assert nx.is_connected(graph)
    assert max(dict(graph.degree()).values()) == (5 if m >= 4 else 3)
    for a, b in graph.edges:
        assert a != b
        assert abs(a[0]-b[0]) <= 1 and abs(a[1]-b[1]) <= 1


def run_tests():
    for m in (2, 4, 6, 8, 16):
        validate_graph(m)
        graph = make_graph(m)
        a, b = (0, 0), (m-1, m-1)
        path = one_to_one(graph, a, b)
        assert path is not None and path[0] == a and path[-1] == b
        assert all(graph.has_edge(x, y) for x, y in zip(path, path[1:]))
        result = one_to_all(graph, a)
        assert len(result.reached) == m*m
        assert result.transmissions == m*m-1
    g = make_graph(4)
    for source in g.nodes:
        for target in g.nodes:
            path = one_to_one(g, source, target)
            assert path and path[0] == source and path[-1] == target
            assert all(g.has_edge(x, y) for x, y in zip(path, path[1:]))
            for failed in (set(), {(1,1)}, {(1,1),(2,2)}):
                if source in failed or target in failed:
                    continue
                reduced = g.copy()
                reduced.remove_nodes_from(failed)
                routed = one_to_one(g, source, target, failed)
                assert (routed is not None) == nx.has_path(reduced, source, target)
                if routed:
                    assert all(p not in failed for p in routed)
    full = all_to_all(g)
    assert full['complete'] and full['delivered'] == 16*15
    m = cost_metrics(g)
    assert m['E'] == 32 and m['S'] == 5 and m['D'] == 4
    print('Усі тести успішні: структура, ONE-TO-ONE, відмови, ONE-TO-ALL, ALL-TO-ALL, метрики.')


def new_feature_tests():
    for m in (2,4,6,8):
        g=make_graph(m)
        mapping=map_to_mesh(g)
        assert len(mapping['routes']) == g.number_of_edges()
        assert mapping['max_dilation'] == 2
        assert mapping['max_load'] >= 1
        for path in mapping['routes'].values():
            base=make_graph(m,'mesh')
            assert all(base.has_edge(a,b) for a,b in zip(path,path[1:]))
    for kind in ('mesh','modified','torus'):
        g=make_graph(4,kind)
        data=parallel_all_to_all(g)
        assert data['complete'] and data['delivered']==16*15, (kind, data)
        assert data['transmissions']==data['required']
        test=matrix_multiplication_experiment(g)
        assert test['verified'], (kind,test)
        assert test['communication_rounds']==data['rounds']
    g=make_graph(4)
    result=parallel_all_to_all(g,failed_nodes={(1,1)})
    assert result['complete'] and result['required']==15*14
    broken={frozenset((a,b)) for a,b in g.edges if (0,0) in (a,b)}
    fail=parallel_all_to_all(g,failed_edges=broken)
    assert not fail['complete']
    print('Додаткові тести успішні: відображення, тактовий ALL-TO-ALL, відмови, множення матриць.')


def shortest_route_regression_tests():
    """Еталон shortest_path_length використовується ЛИШЕ в тестах."""
    from random import Random
    rng = Random(20261126)
    count = 0
    for m in (4, 6, 8):
        for kind in ("modified", "mesh", "torus"):
            graph = make_graph(m, kind)
            nodes = list(graph.nodes)
            edges = list(graph.edges)
            for _ in range(120):
                source, target = rng.sample(nodes, 2)
                failed = set(rng.sample(nodes, rng.randrange(min(9, m*m))))
                failed.discard(source)
                failed.discard(target)
                broken_edges = {frozenset(edge) for edge in rng.sample(edges, rng.randrange(min(9, len(edges))))}
                actual = one_to_one(graph, source, target, failed, broken_edges)
                reference_graph = graph.copy()
                reference_graph.remove_nodes_from(failed)
                reference_graph.remove_edges_from([tuple(x) for x in broken_edges])
                if nx.has_path(reference_graph, source, target):
                    distance = nx.shortest_path_length(reference_graph, source, target)
                    assert actual is not None, (m, kind, source, target, failed)
                    assert len(actual)-1 == distance, (m, kind, actual, distance)
                    assert all(reference_graph.has_edge(a,b) for a,b in zip(actual, actual[1:]))
                else:
                    assert actual is None
                count += 1
    bad = {(1,1), (1,3), (2,1), (2,2)}
    example = one_to_one(make_graph(4), (0,0), (3,3), bad)
    assert example is not None and len(example)-1 == 5, example
    print(f"Перевірка найкоротших маршрутів пройдена: {count} випадкових сценаріїв + регресійний випадок (5 переходів).")
