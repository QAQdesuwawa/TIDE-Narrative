"""Experimental system-side ranking. Does not confer character visibility."""
from collections import Counter
from math import log
from .role_retrieval import grams


def lexical_scores(query, documents):
    tokens = {k: grams(v) for k, v in documents.items()}
    df = Counter(g for values in tokens.values() for g in values)
    q = grams(query)
    return {k: sum(log(1 + len(tokens) / (1 + df[g])) for g in q & values)
            for k, values in tokens.items()}


def fuse(semantic, lexical, fields):
    """Trial weights, not probability or an asserted semantic relation."""
    total = {k: 0. for k in semantic}
    for weight, route in ((1., semantic), (.35, lexical), (.2, fields)):
        if not route or len(set(route.values())) < 2:
            continue
        for key, score in route.items():
            # Zero lexical/field match does not vote for every document.
            if route is not semantic and score <= 0:
                continue
            rank = 1 + sum(v > score for v in route.values())
            total[key] += weight / (10 + rank)
    return total


def expand(scores, edges, *, allowed=None, strength=.15, rounds=2):
    """Bounded weak diffusion over explicit edges; both ways for system lookup.

    allowed is an explicit eligible set, never inferred from chapter numbers.
    Direction on stored edges remains untouched. No returned text is delivered.
    """
    eligible = set(scores) if allowed is None else set(scores) & set(allowed)
    base = {k: max(0., scores[k]) for k in eligible}
    total = sum(base.values())
    if not total:
        return base
    base = {k: v / total for k, v in base.items()}
    adjacency = {k: set() for k in eligible}
    for edge in edges:
        a, b = edge['earlier'], edge['later']
        if a in eligible and b in eligible and a != b:
            adjacency[a].add(b); adjacency[b].add(a)
    current = dict(base)
    for _ in range(rounds):
        nxt = {k: (1 - strength) * v for k, v in base.items()}
        for k, v in current.items():
            neighbors = adjacency[k] or {k}
            for n in neighbors:
                nxt[n] += strength * v / len(neighbors)
        current = nxt
    return current


def ranked(scores):
    return sorted(scores, key=lambda k: (-scores[k], k))
