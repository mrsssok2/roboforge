"""Average-linkage agglomerative clustering on cosine similarity (no LLM, no labels).

Average linkage = the similarity of two groups is the mean similarity over all their member pairs; the two most
similar groups are merged until no pair reaches the threshold."""

from __future__ import annotations

import numpy as np


def average_linkage_groups(vectors: np.ndarray, threshold: float) -> list[list[int]]:
    """-> groups (lists of row indices) of size >= 2, each with average pairwise similarity >= threshold."""
    n = len(vectors)
    if n < 2:
        return []
    sim = (vectors @ vectors.T).astype(np.float64)
    clusters: dict[int, list[int]] = {i: [i] for i in range(n)}
    link = sim.copy()
    np.fill_diagonal(link, -np.inf)
    active = np.ones(n, dtype=bool)
    while True:
        masked = np.where(active[:, None] & active[None, :], link, -np.inf)
        a, b = np.unravel_index(np.argmax(masked), masked.shape)
        if masked[a, b] < threshold:
            break
        na, nb = len(clusters[a]), len(clusters[b])
        new = (link[a] * na + link[b] * nb) / (na + nb)  # UPGMA update
        link[a, :] = new
        link[:, a] = new
        link[a, a] = -np.inf
        active[b] = False
        link[b, :] = -np.inf
        link[:, b] = -np.inf
        clusters[a] += clusters.pop(b)
    return sorted((sorted(m) for m in clusters.values() if len(m) >= 2), key=lambda g: (-len(g), g[0]))


def member_scores(vectors: np.ndarray, members: list[int]) -> list[float]:
    """Mean cosine similarity of each member to the other members."""
    sub = vectors[members] @ vectors[members].T
    k = len(members)
    return [float((sub[i].sum() - sub[i, i]) / (k - 1)) for i in range(k)]
