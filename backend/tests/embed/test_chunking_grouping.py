import numpy as np

from roboforge.embed.chunking import chunk_json_summary, chunk_markdown, chunk_plain, incident_text
from roboforge.embed.embedder import HashEmbedder
from roboforge.embed.grouping import average_linkage_groups, member_scores

MD = """# Claw mission
intro line

## Held-out v3
| try | result |
|---|---|
| 1 | PASS |

## Try 3 failure
""" + "\n".join(f"detail line {i} " + "x" * 80 for i in range(40))


def test_markdown_sections_keep_exact_lines_and_headings():
    chunks = chunk_markdown(MD, max_chars=600)
    lines = MD.splitlines()
    for c in chunks:
        assert c.text == "\n".join(lines[c.line_start - 1 : c.line_end])  # exact line ranges
        assert len(c.text) <= 600 or c.line_start == c.line_end
    assert chunks[0].heading == "Claw mission" and chunks[0].line_start == 1
    held = [c for c in chunks if c.heading == "Claw mission > Held-out v3"]
    assert held and held[0].line_start == 4 and "| 1 | PASS |" in held[0].text
    tail = [c for c in chunks if c.heading == "Claw mission > Try 3 failure"]
    assert len(tail) > 1 and tail[1].line_start == tail[0].line_end - 1  # 2 overlap lines


def test_plain_and_json_chunks():
    assert chunk_plain("a\nb\n")[0].line_start == 1
    text = '{\n "can": {"tries": 3, "success": 2},\n "time_s": 17.7\n}'
    [c] = chunk_json_summary(text, "docs/results/data/x/summary.json")
    assert c.text == "can.tries = 3\ncan.success = 2\ntime_s = 17.7" and (c.line_start, c.line_end) == (2, 3)


def test_incident_text():
    t = incident_text("gurdy4", "INC-1", "2026-11-29", "gurdy4", None, "box lost", "pad creep", "partial", ["abc"])
    assert "Symptom: box lost" in t and "Root cause: pad creep" in t and "Environment" not in t


def test_hash_embedder_unit_vectors_and_similarity():
    v = HashEmbedder().embed(
        ["claw dropped the box at takeoff", "box dropped by the claw during takeoff", "reward ema filter velocity"]
    )
    assert np.allclose(np.linalg.norm(v, axis=1), 1.0, atol=1e-5)
    assert v[0] @ v[1] > v[0] @ v[2]


def test_average_linkage_two_clusters_and_an_outlier():
    rng = np.random.default_rng(0)
    a, b, c = rng.normal(size=(3, 16))
    pts = np.vstack([a + 0.05 * rng.normal(size=(4, 16)), b + 0.05 * rng.normal(size=(3, 16)), c[None]])
    pts /= np.linalg.norm(pts, axis=1, keepdims=True)
    groups = average_linkage_groups(pts, threshold=0.9)
    assert groups == [[0, 1, 2, 3], [4, 5, 6]]  # the outlier (7) is in no group
    assert all(s > 0.9 for s in member_scores(pts, groups[0]))
    assert average_linkage_groups(pts, threshold=1.01) == []


def test_embed_batch_size_is_small_and_configurable(monkeypatch):
    """RF-INC-0002: batch 32 x ~512 tokens drove ONNX Runtime past the worker's 1 GiB limit."""
    from roboforge.embed import embedder

    assert embedder.batch_size() == 8
    monkeypatch.setenv("ROBOFORGE_EMBED_BATCH", "4")
    assert embedder.batch_size() == 4
