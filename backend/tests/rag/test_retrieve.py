"""S5 hybrid retrieval over the chunk table (test embedder), and the BM25 baseline."""

from roboforge.embed.embedder import HashEmbedder
from roboforge.models import Chunk, Project, Run, SourceFile
from roboforge.rag.baseline import baseline_answer
from roboforge.rag.retrieve import ChunkIndex, retrieve

E = HashEmbedder()


def add(session, project, path, text, *, kind="md", lines=(1, 3), heading=None, split=None, inherited_from=None):
    p = session.query(Project).filter_by(name=project).one_or_none()
    if p is None:
        p = Project(name=project, repo_path="/x", branch="main", import_commit=f"{project[:4]}commit")
        session.add(p)
        session.flush()
    sf = SourceFile(
        project_id=p.id,
        path=path,
        blob_sha="b" * 40,
        size=1,
        path_class="parse",
        status="parsed",
        import_commit=p.import_commit,
        text=text,
        inherited_from_id=inherited_from,
    )
    session.add(sf)
    session.flush()
    if split:
        session.add(Run(project_id=p.id, source_file_id=sf.id, kind="md", name=path, split=split))
    if inherited_from is None:
        vec = E.embed([f"{project} | {path}\n{text}"])[0]
        session.add(
            Chunk(
                project_id=p.id,
                source_file_id=sf.id,
                kind=kind,
                line_start=lines[0],
                line_end=lines[1],
                heading=heading,
                text=text,
                embedding=vec,
            )
        )
    session.flush()
    return sf


def corpus(session):
    add(
        session,
        "gurdy4",
        "docs/results/claw_v3.md",
        "Held-out v3: 2 / 3 PASS, the claw slipped at takeoff",
        heading="Held-out v3",
        split="heldout",
        lines=(13, 15),
    )
    add(session, "gurdy4", "docs/results/flight.md", "first flight hovered for 30 s at 1.0 m", split="dev")
    add(session, "gurdy3", "docs/results/lab4.md", "held-out lab4 mean success 80 % over 3 runs", split="heldout")
    walk = add(session, "humanoid", "docs/results/walk.md", "walk policy fall rate 0.625 on randomised pushes")
    add(
        session,
        "humanoid2",
        "docs/results/walk.md",
        "walk policy fall rate 0.625 on randomised pushes",
        inherited_from=walk.id,
    )
    add(session, "humanoid2", "docs/results/practice.md", "practice run 1 calibrating the whole session")
    session.commit()


def test_hybrid_finds_the_right_chunk_with_provenance(session):
    corpus(session)
    idx = ChunkIndex.load(session)
    res = retrieve(session, idx, "Why did the claw slip at takeoff in Gurdy 4.0?", E, k=3)
    top = res.sources[0]
    assert (top.project, top.path, top.line_start, top.line_end) == ("gurdy4", "docs/results/claw_v3.md", 13, 15)
    assert top.split == "heldout" and top.commit == "gurdcommit" and top.heading == "Held-out v3"
    assert res.projects == {"gurdy4"} and all(s.project == "gurdy4" for s in res.sources)
    assert res.top_bm25 > 0 and 0 < res.top_cosine <= 1 and top.score > 0


def test_no_project_named_searches_all(session):
    corpus(session)
    res = retrieve(session, ChunkIndex.load(session), "held-out mean success over 3 runs", E, k=5)
    assert res.projects is None and res.sources[0].project == "gurdy3"


def test_humanoid2_question_includes_inherited_humanoid_files_only_then(session):
    corpus(session)
    idx = ChunkIndex.load(session)
    r2 = retrieve(session, idx, "humanoid2 walk policy fall rate", E, k=5)
    walk = [s for s in r2.sources if s.path == "docs/results/walk.md"]
    assert walk and walk[0].project == "humanoid" and walk[0].also_in == ["humanoid2"]
    r1 = retrieve(session, idx, "gurdy3 walk policy fall rate", E, k=5)
    assert all(s.project == "gurdy3" for s in r1.sources)


def test_index_reloads_when_chunks_change(session):
    corpus(session)
    idx = ChunkIndex.load(session)
    assert not idx.stale(session)
    add(session, "gurdy4", "docs/results/new.md", "new text")
    session.commit()
    assert idx.stale(session)


def test_baseline_returns_top3_or_refuses(session):
    corpus(session)
    idx = ChunkIndex.load(session)
    out = baseline_answer(session, idx, "claw slipped at takeoff", threshold=0.5)
    assert out["found"] and len(out["sources"]) <= 3 and out["sources"][0]["path"] == "docs/results/claw_v3.md"
    assert out["answer"].startswith("[S1]")
    none = baseline_answer(session, idx, "zebra giraffe", threshold=0.5)
    assert none == {"found": False, "answer": "not found in the sources", "sources": [], "top_bm25": 0.0}


def test_field_boost_lifts_a_chunk_whose_heading_matches(session):
    add(
        session,
        "gurdy4",
        "docs/results/a.md",
        "general notes about many things and other things",
        heading="Selection: det_v9",
    )
    for i in range(6):
        add(session, "gurdy4", f"docs/results/n{i}.md", f"selection selection notes {i} about det_v9 maybe")
    session.commit()
    idx = ChunkIndex.load(session)
    plain = [s.path for s in retrieve(session, idx, "gurdy4 Selection det_v9", E, k=8).sources]
    boosted = [s.path for s in retrieve(session, idx, "gurdy4 Selection det_v9", E, k=8, field_boost=True).sources]
    assert boosted.index("docs/results/a.md") < plain.index("docs/results/a.md")
