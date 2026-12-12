"""Okapi BM25, own implementation (decision 2026-12-12): the keyword side of hybrid retrieval AND the baseline.

BM25 score of a passage for a query = sum over query terms of idf(term) * tf * (k1 + 1) / (tf + k1 * (1 - b + b * len /
avg_len)): rare terms count more (idf), repeating a term helps less and less (k1), long passages are discounted (b)."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

TOKEN = re.compile(r"[a-z0-9]+(?:[._/-][a-z0-9]+)*")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
STOP = set(
    "a an and are as at be been but by did do does for from had has have how i in is it its of on or so than that the "
    "their then there these this those to was were what when where which who why will with".split()
)


def tokenize(text: str) -> list[str]:
    """Lower-case words, numbers and identifiers (det_v1_s, 0.916, inc-0093, 3/3); compounds also add their parts,
    except plain numbers (0.916 stays one token)."""
    out = []
    for m in TOKEN.finditer(text.lower()):
        t = m.group(0)
        if t in STOP:
            continue
        out.append(t)
        if not NUMBER.fullmatch(t) and re.search(r"[._/-]", t):
            out += [p for p in re.split(r"[._/-]", t) if p and p not in STOP]
    return out


class BM25:
    def __init__(self, docs: list[str], k1: float = 1.2, b: float = 0.75):
        self.k1, self.b = k1, b
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self.dl: list[int] = []
        for i, d in enumerate(docs):
            toks = tokenize(d)
            self.dl.append(len(toks))
            for t, c in Counter(toks).items():
                self.postings[t].append((i, c))
        n = len(docs)
        self.avg = (sum(self.dl) / n) if n else 0.0
        self.idf = {t: math.log(1 + (n - len(p) + 0.5) / (len(p) + 0.5)) for t, p in self.postings.items()}

    def search(self, query: str, k: int, allowed: set[int] | None = None) -> list[tuple[int, float]]:
        scores: dict[int, float] = defaultdict(float)
        for t in set(tokenize(query)):
            idf = self.idf.get(t)
            if idf is None:
                continue
            for i, tf in self.postings[t]:
                if allowed is not None and i not in allowed:
                    continue
                norm = 1 - self.b + self.b * self.dl[i] / self.avg
                scores[i] += idf * tf * (self.k1 + 1) / (tf + self.k1 * norm)
        return sorted(scores.items(), key=lambda x: (-x[1], x[0]))[:k]
