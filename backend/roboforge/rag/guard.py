"""Deterministic answer guard (CLAUDE.md 4: never invent numbers).

Per sentence: it cites at least one source ([S1]); every cited id exists; every number or identifier it contains
(0.625, 72.5 %, 2 / 3, 27,547, INC-0093, 2026-11-29, det_v1_s, v3) appears in a source THAT SENTENCE cites. A number
also counts as present when a source number rounds to it at the precision written (0.63 <- 0.625); an integer must
equal a source value (12 <- 12.0, never 8 <- 8.2)."""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal

CITE = re.compile(r"\[S(\d+)\]")
# source labels the model writes INSIDE its text: "[S3, S7]", "(S6)", "(S1 and S2)", "(sources S1, S2)" (RF-INC-0015).
# Only a bracket that holds nothing but labels matches; "(S1 run)" or "room S2B" do not.
LABELS = re.compile(
    r"\s*[\[(]\s*(?:sources?\s*:?\s*)?S\d+(?:\s*(?:,|;|/|&|and)\s*S\d+)*\s*[\])]", re.I
)
# identifiers that contain a digit: INC-0093, RF-INC-0004, det_v1_s, phase4c_v2, v3, 2026-11-29
IDENT = re.compile(
    r"\b(?=[A-Za-z0-9_-]*\d)(?=[A-Za-z0-9_-]*[A-Za-z])[A-Za-z0-9]+(?:[_-][A-Za-z0-9]+)+\b"  # INC-0093, det_v1_s
    r"|\b[A-Za-z]+\d[A-Za-z0-9]*\b"  # v3, mAP50, yolo11s
)
FRAC = re.compile(r"(?<![\w.])(\d+)\s*/\s*(\d+)(?![\w.])")  # 2 / 3 -> "2/3", checked as one token
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
NUM = re.compile(r"(?<![\w.])\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\w])|(?<![\w.])\d+(?:\.\d+)?(?![\w])")
PLAIN = re.compile(r"\d+(?:\.\d+)?")
SENT = re.compile(r"(?<=[.!?])(?:\s*\[S\d+\])*\s+(?=\S)")


def sentences(text: str) -> list[str]:
    """Split after . ! ? followed by space (decimals and dotted names have no space after the dot). A citation that
    follows the end mark stays with its sentence."""
    out, start = [], 0
    for m in SENT.finditer(text):
        cut = m.start() + len(m.group(0).rstrip()) if CITE.search(m.group(0)) else m.start()
        out.append(text[start:cut].strip())
        start = m.end()
    out.append(text[start:].strip())
    return [s for s in out if s]


def numbers_in(text: str) -> list[str]:
    """Numbers and digit-bearing identifiers in text, citation markers removed. Dates / IDs are whole tokens; the
    numbers inside them are not checked again; thousands separators are dropped (27,547 -> 27547)."""
    text = CITE.sub(" ", text)
    out, spans = [], []
    for rx in (DATE, FRAC, IDENT):
        for m in rx.finditer(text):
            if any(a <= m.start() < b for a, b in spans):
                continue
            out.append(f"{m.group(1)}/{m.group(2)}" if rx is FRAC else m.group(0))
            spans.append((m.start(), m.end()))
    for m in NUM.finditer(text):
        if any(a <= m.start() < b for a, b in spans):
            continue
        out.append(m.group(0).replace(",", ""))
    return out


NAMED = re.compile(
    r"\b(?:phase|stage|run|round|step|section|part|version|suite|test|room|world|mission|session|seed|trial|"
    r"episode|batch|level|iteration|cycle)\s*#?\s*(\d+(?:\.\d+)?)\b",
    re.I,
)


def question_patterns(question: str) -> list[re.Pattern]:
    """Names the QUESTION gave that contain digits: identifiers (lab4, v4a, det_v1_s, INC-0093, dates) and named
    numbers ("Phase 4", "run 7"). An answer may repeat them without the cited passage repeating them (RF-INC-0010).
    Plain numbers from the question (94 %, 7 of 8) are NOT included: measured values stay strictly checked."""
    q = CITE.sub(" ", question)
    pats = []
    for tok in numbers_in(q):
        if not PLAIN.fullmatch(tok) and "/" not in tok:
            pats.append(re.compile(rf"(?<![\w-]){re.escape(tok)}(?![\w-])", re.I))
    for m in NAMED.finditer(q):
        word = m.group(0)[: m.start(1) - m.start(0)].rstrip(" #").strip()
        pats.append(re.compile(rf"\b{re.escape(word)}\s*#?\s*{re.escape(m.group(1))}\b", re.I))
    return pats


def _source_numbers(src: str) -> set[str]:
    return set(numbers_in(src))


def _present(tok: str, src_text: str, src_nums: set[str]) -> bool:
    if tok in src_nums:
        return True
    if not PLAIN.fullmatch(tok):
        return "/" not in tok and tok.lower() in src_text.lower()
    decimals = len(tok.split(".")[1]) if "." in tok else 0
    want = Decimal(tok)
    q = Decimal(1).scaleb(-decimals)
    for s in src_nums:
        # a source number written MORE precisely may be rounded (half up) to the answer's precision; never the reverse.
        # An integer is never a rounding: it must EQUAL a source value (12 <- 12.0), else "8" passes via "8.2"
        # (RF-INC-0017).
        if decimals == 0:
            if PLAIN.fullmatch(s) and Decimal(s) == want:
                return True
            continue
        if PLAIN.fullmatch(s) and (len(s.split(".")[1]) if "." in s else 0) >= decimals:
            if Decimal(s).quantize(q, rounding=ROUND_HALF_UP) == want:
                return True
    return False


def check(answer: str, sources: dict[int, str], ignore: list[re.Pattern] = ()) -> list[str]:
    """Violations (empty = the answer passes). `ignore`: patterns removed before the number check (project names such
    as "Gurdy 4.0", which are names, not measured numbers)."""
    violations = []
    nums = {i: _source_numbers(t) for i, t in sources.items()}
    for sent in sentences(answer):
        cited = [int(c) for c in CITE.findall(sent)]
        if not cited:
            violations.append(f"no citation: {sent!r}")
            continue
        bad = [c for c in cited if c not in sources]
        if bad:
            violations.append(f"cites unknown source(s) {', '.join(f'S{c}' for c in bad)}: {sent!r}")
            continue
        plain = sent
        for rx in ignore:
            plain = rx.sub(" ", plain)
        for tok in numbers_in(plain):
            if not any(_present(tok, sources[c], nums[c]) for c in cited):
                cs = ", ".join(f"S{c}" for c in cited)
                elsewhere = [f"S{i}" for i in sources if i not in cited and _present(tok, sources[i], nums[i])]
                where = f"it is in {', '.join(elsewhere)}" if elsewhere else "it is in none of the sources"
                violations.append(f"{tok!r} is not in the cited source(s) {cs} ({where}): {sent!r}")
    return violations
