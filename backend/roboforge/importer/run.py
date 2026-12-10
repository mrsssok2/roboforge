"""Import one project: commit tree -> classify -> read (PARSE only) -> parse -> replace the project's rows."""

from __future__ import annotations

import re
import time
from collections import Counter
from datetime import date

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from ..flags import is_on, load_flags
from ..models import Incident, Project, Result, Run, SourceFile, Threshold
from .config import ImportConfig, PathClass, ProjectCfg
from .dataset_split import TOOLTIP, decide_test_split, heldout_only_from_test_wording, rows_saying_test
from .gitreader import GitReader
from .parsers.incidents import parse_incidents
from .parsers.markdown import parse_results_md
from .parsers.summaries import is_summary_json, parse_summary_json, parse_thresholds_yaml
from .split_refs import decide, link_refs, no_split_reason, preamble_split

INCIDENTS_PATH = "docs/incidents/incidents.jsonl"
THRESHOLDS = re.compile(r"^docs/[^/]*_thresholds\.ya?ml$")
DATE_PREFIX = re.compile(r"^(\d{4}-\d{2}-\d{2})")
READ_BATCH = 200


def parser_for(path: str) -> str | None:
    if path == INCIDENTS_PATH:
        return "incidents"
    if path == "docs/RESULTS.md" or (path.startswith("docs/results/") and path.endswith(".md")):
        return "markdown"
    if is_summary_json(path):
        return "summary_json"
    if THRESHOLDS.match(path):
        return "thresholds_yaml"
    return None


def _run_date(path: str, last_commit_date: str | None) -> tuple[date | None, str | None]:
    m = DATE_PREFIX.match(path.rsplit("/", 1)[-1])
    if m:
        try:
            return date.fromisoformat(m.group(1)), "filename"
        except ValueError:
            pass
    if last_commit_date:
        return date.fromisoformat(last_commit_date[:10]), "commit"
    return None, None


def _totals(session: Session, project_id: int) -> dict:
    return {
        "results": session.scalar(select(func.count()).select_from(Result).where(Result.project_id == project_id)),
        "incidents": session.scalar(
            select(func.count())
            .select_from(Incident)
            .where(Incident.project_id == project_id, Incident.inherited_from_id.is_(None))
        ),
        "runs": session.scalar(select(func.count()).select_from(Run).where(Run.project_id == project_id)),
    }


def import_project(session: Session, cfg: ImportConfig, pcfg: ProjectCfg, force: bool = False, progress=None) -> dict:
    """progress: optional callable(dict) told the phase and files done / total while the import runs."""
    t0 = time.monotonic()
    report = progress or (lambda d: None)
    reader = GitReader(pcfg.path, cfg)
    head = reader.resolve(pcfg.branch)
    existing = session.scalar(select(Project).where(Project.name == pcfg.name))
    if existing and existing.import_commit == head and not force:
        return {"project": pcfg.name, "skipped": "commit unchanged", "commit": head}

    report({"phase": "reading tree", "project": pcfg.name})
    entries = reader.tree(head)
    classes = {e.path: cfg.classify(e.path, e.size) for e in entries}
    counts: Counter = Counter(classes.values())
    kept = [e for e in entries if classes[e.path] in (PathClass.PARSE, PathClass.LIST_ONLY, PathClass.HELDOUT_DATA)]
    last = reader.last_commits(head, {e.path for e in kept}) if kept else {}
    t_git = time.monotonic()

    before = _totals(session, existing.id) if existing else {"results": 0, "incidents": 0, "runs": 0}
    previous_commit = existing.import_commit if existing else None
    if existing:
        session.execute(delete(Project).where(Project.id == existing.id))
        session.flush()
    project = Project(
        name=pcfg.name,
        repo_path=str(pcfg.path),
        branch=pcfg.branch,
        fork_of=pcfg.fork_of,
        import_commit=head,
        commit_time=reader.commit_time(head),
        counts={},
    )
    session.add(project)
    session.flush()

    stats: Counter = Counter()
    errors: list[dict] = []
    parse_entries = [e for e in kept if classes[e.path] is PathClass.PARSE]
    for e in kept:
        if classes[e.path] is PathClass.PARSE:
            continue
        lc = last.get(e.path, (None, None))
        session.add(
            SourceFile(
                project_id=project.id,
                path=e.path,
                blob_sha=e.blob_sha,
                size=e.size,
                path_class=str(classes[e.path]),
                import_commit=head,
                last_commit=lc[0],
                last_commit_date=lc[1],
                status="heldout_data" if classes[e.path] is PathClass.HELDOUT_DATA else "listed",
            )
        )

    report({"phase": "parsing", "project": pcfg.name, "files_done": 0, "files_total": len(parse_entries)})
    for i in range(0, len(parse_entries), READ_BATCH):
        report({"phase": "parsing", "project": pcfg.name, "files_done": i, "files_total": len(parse_entries)})
        batch = parse_entries[i : i + READ_BATCH]
        contents = reader.read_many(batch)
        for e in batch:
            raw = contents[e.path]
            lc = last.get(e.path, (None, None))
            try:
                text = raw.decode("utf-8")
                decode_err = None
            except UnicodeDecodeError:
                text, decode_err = None, "not UTF-8 text"
            if text is not None and "\x00" in text:
                text, decode_err = None, "binary content (NUL byte)"
            sf = SourceFile(
                project_id=project.id,
                path=e.path,
                blob_sha=e.blob_sha,
                size=e.size,
                path_class="parse",
                import_commit=head,
                last_commit=lc[0],
                last_commit_date=lc[1],
                text=text,
                n_lines=None if text is None else len(text.splitlines()),
                status="error" if decode_err else "stored",
                error=decode_err,
                parser=parser_for(e.path),
            )
            session.add(sf)
            session.flush()
            if text is None or sf.parser is None:
                continue
            try:
                n = _parse_into(session, project.id, sf, text)
                sf.status = "parsed"
                stats[f"files_{sf.parser}"] += 1
                stats[f"files_{sf.parser}_with_rows"] += 1 if n else 0
                stats[f"rows_{sf.parser}"] += n
            except Exception as exc:  # one bad file must not stop the import; it is reported
                sf.status, sf.error = "error", f"{type(exc).__name__}: {exc}"[:500]
                errors.append({"path": e.path, "error": sf.error})
                stats[f"files_{sf.parser}_error"] += 1
        session.flush()

    project.counts = {
        "files_in_tree": len(entries),
        "by_class": {str(k): v for k, v in counts.items()},
        "parsers": dict(stats),
        "errors": errors,
        "seconds_git": round(t_git - t0, 2),
        "seconds_total": round(time.monotonic() - t0, 2),
        "reads": len(reader.reads),
    }
    session.flush()
    if is_on("split_refs", load_flags()):
        project.counts = {**project.counts, "split_refs": apply_split_refs(session, project.id)}
    if (pcfg.dataset_test_split or pcfg.dataset_test_split_copies_of) and is_on("dataset_test_split", load_flags()):
        project.counts = {
            **project.counts,
            "dataset_test_split": apply_dataset_test_split(session, project.id, pcfg.dataset_test_split_copies_of),
        }
    link_forks(session, cfg, pcfg.name)
    after = _totals(session, project.id)
    project.counts = {
        **project.counts,
        "delta": {k: after[k] - before[k] for k in after},
        "totals": after,
        "previous_commit": previous_commit,
    }
    report(
        {"phase": "parsed", "project": pcfg.name, "files_done": len(parse_entries), "files_total": len(parse_entries)}
    )
    return {"project": pcfg.name, "commit": head, **project.counts}


def _parse_into(session: Session, project_id: int, sf: SourceFile, text: str) -> int:
    if sf.parser == "incidents":
        incs, errs = parse_incidents(text)
        for line, msg in errs:
            raise ValueError(f"line {line}: {msg}")
        for p in incs:
            session.add(
                Incident(
                    project_id=project_id,
                    source_file_id=sf.id,
                    ext_id=p.ext_id,
                    line=p.line,
                    date=p.date,
                    date_raw=p.date_raw,
                    robot=None if p.robot is None else str(p.robot),
                    env=None if p.env is None else str(p.env),
                    symptom=p.symptom,
                    root_cause=p.root_cause,
                    root_cause_status=p.root_cause_status,
                    evidence=p.evidence,
                    fix_commits=p.fix_commits,
                    test_added=p.test_added,
                    logs=p.logs,
                    extra_keys=p.extra_keys,
                    raw=p.raw,
                    raw_line=p.raw_line,
                )
            )
        return len(incs)
    if sf.parser == "thresholds_yaml":
        rows = parse_thresholds_yaml(text)
        for key, val, tok, line, qcol, quote in rows:
            session.add(
                Threshold(
                    project_id=project_id,
                    source_file_id=sf.id,
                    key=key,
                    value=val,
                    value_text=tok,
                    line=line,
                    quote=quote,
                    quote_col=qcol,
                )
            )
        return len(rows)
    if sf.parser == "markdown":
        parsed = parse_results_md(text, sf.path)
        kind = "md"
    else:
        parsed = parse_summary_json(text, sf.path)
        kind = "json"
    d, dsrc = _run_date(sf.path, sf.last_commit_date)
    run = Run(
        project_id=project_id,
        source_file_id=sf.id,
        kind=kind,
        name=sf.path,
        title=parsed.title,
        date=d,
        date_source=dsrc,
        split=parsed.split,
        split_source=parsed.split_source,
        split_reason=parsed.split_reason,
        verdict=parsed.verdict,
        verdict_line=parsed.verdict_line,
        n_results=len(parsed.results),
        truncated=parsed.truncated,
    )
    session.add(run)
    session.flush()
    session.add_all(
        Result(
            run_id=run.id,
            project_id=project_id,
            source_file_id=sf.id,
            kind=r.kind,
            name=r.name,
            value=r.value,
            value_text=r.value_text[:64],
            unit=(r.unit or None) and r.unit[:32],
            threshold=r.threshold,
            threshold_text=r.threshold_text,
            ok=r.ok,
            comparator=r.comparator,
            split=r.split or "unknown",
            context=r.context,
            line=r.line,
            quote=r.quote,
            quote_col=r.quote_col,
        )
        for r in parsed.results
    )
    return len(parsed.results)


def link_forks(session: Session, cfg: ImportConfig, name: str) -> None:
    """Mark rows of a fork (humanoid2) that are byte-identical to its parent's (humanoid) as inherited."""
    pairs = [(c.name, c.fork_of) for c in cfg.projects.values() if c.fork_of and name in (c.name, c.fork_of)]
    for child_name, parent_name in pairs:
        child = session.scalar(select(Project).where(Project.name == child_name))
        parent = session.scalar(select(Project).where(Project.name == parent_name))
        if not child or not parent:
            continue
        psf = {
            (p, s): i
            for i, p, s in session.execute(
                select(SourceFile.id, SourceFile.path, SourceFile.blob_sha).where(SourceFile.project_id == parent.id)
            )
        }
        for cid, path, sha in session.execute(
            select(SourceFile.id, SourceFile.path, SourceFile.blob_sha).where(SourceFile.project_id == child.id)
        ):
            session.execute(
                update(SourceFile).where(SourceFile.id == cid).values(inherited_from_id=psf.get((path, sha)))
            )
        pinc = {
            raw: i
            for i, raw in session.execute(
                select(Incident.id, Incident.raw_line).where(Incident.project_id == parent.id)
            )
        }
        for cid, raw in session.execute(select(Incident.id, Incident.raw_line).where(Incident.project_id == child.id)):
            session.execute(update(Incident).where(Incident.id == cid).values(inherited_from_id=pinc.get(raw)))
        if is_on("split_refs", load_flags()):
            inherit_splits(session, child.id, parent_name)
    session.flush()


def _set_split(session: Session, run: Run, split: str, source: str, reason: str) -> None:
    run.split, run.split_source, run.split_reason = split, source, reason[:1000]
    if split != "mixed":
        session.execute(update(Result).where(Result.run_id == run.id, Result.split == "unknown").values(split=split))


def apply_split_refs(session: Session, project_id: int) -> dict:
    """Flag `split_refs`: unknown runs take a split only from an explicit committed statement (split_refs.py)."""
    runs = list(session.scalars(select(Run).where(Run.project_id == project_id, Run.split == "unknown")))
    files = {
        sf.id: sf
        for sf in session.scalars(
            select(SourceFile).where(SourceFile.project_id == project_id, SourceFile.text.is_not(None))
        )
    }
    out: Counter = Counter()
    for run in runs:
        sf = files.get(run.source_file_id)
        if sf is not None and sf.path.endswith(".md") and (p := preamble_split(sf.text)):
            s, line, stmt = p
            _set_split(session, run, s, "preamble", f"this document's preamble, line {line}: '{stmt[:200]}'")
            out["preamble"] += 1
    docs = {sf.path: sf.text for sf in files.values() if sf.path.endswith(".md")}
    left = [r for r in runs if r.split == "unknown"]
    refs = link_refs(docs, {r.name for r in left})
    for run in left:
        rs = refs.get(run.name)
        if not rs:
            continue
        if d := decide(rs):
            _set_split(session, run, d[0], "link", d[1])
            out["link"] += 1
        else:
            run.split_reason = no_split_reason(rs)[:1000]
            out["linked_no_split"] += 1
    session.flush()
    return dict(out)


def _relabel(session: Session, run: Run, split: str, source: str, reason: str) -> None:
    """Replace a run's split; its results that carried the old run split (or none) follow it."""
    old = run.split
    run.split, run.split_source, run.split_reason = split, source, reason[:1000]
    session.execute(
        update(Result).where(Result.run_id == run.id, Result.split.in_({old, "unknown"})).values(split=split)
    )


def apply_dataset_test_split(session: Session, project_id: int, copies_of: str | None = None) -> dict:
    """Flag `dataset_test_split` + project option: explicit 'test split / test set' statements -> split test_split;
    held-out labels that rest only on test-set wording are withdrawn (dataset_split.py).

    copies_of (gurdy3 -> gurdy2): only runs whose file is a byte-identical copy of that project's file (same path,
    same git blob) are looked at, and only rows in such copied docs count as link statements. Everything written in
    this project itself (under its held-out rule) is never touched."""
    runs = list(session.scalars(select(Run).where(Run.project_id == project_id)))
    files = {
        sf.id: sf
        for sf in session.scalars(
            select(SourceFile).where(SourceFile.project_id == project_id, SourceFile.text.is_not(None))
        )
    }
    out: Counter = Counter()
    note = ""
    if copies_of:
        parent = session.scalar(select(Project).where(Project.name == copies_of))
        if parent is None:
            return {"skipped": f"{copies_of} not imported"}
        same = set(
            session.execute(select(SourceFile.path, SourceFile.blob_sha).where(SourceFile.project_id == parent.id))
        )
        files = {k: sf for k, sf in files.items() if (sf.path, sf.blob_sha) in same}
        eligible = [r for r in runs if r.source_file_id in files]
        out["copies"], out["not_copies"] = len(eligible), len(runs) - len(eligible)
        runs = eligible
        note = f"; byte-identical copy of {copies_of}'s file (written before this project's held-out rule)"
    docs = {sf.path: sf.text for sf in files.values() if sf.path.endswith(".md")}
    rows = rows_saying_test(docs, {r.name for r in runs})
    for run in runs:
        sf = files.get(run.source_file_id)
        text = sf.text if sf is not None and sf.path.endswith(".md") else None
        if d := decide_test_split(text, rows.get(run.name, [])):
            _relabel(session, run, "test_split", d[0], f"{d[1]} ({TOOLTIP}){note}")
            out[d[0]] += 1
        elif run.split == "heldout" and run.split_source == "heading" and text:
            if h := heldout_only_from_test_wording(text):
                _relabel(
                    session,
                    run,
                    "unknown",
                    "none",
                    f"the only held-out wording is the heading '{h[:120]}', which speaks of the dataset test set; "
                    "in this project a test set is not held-out (user decision 2026-12-10) and no other statement "
                    f"gives the split{note}",
                )
                out["withdrawn"] += 1
    session.flush()
    return dict(out)


def inherit_splits(session: Session, child_id: int, parent_name: str) -> int:
    """A fork's byte-identical copy of a parent run file takes the parent run's split, with the parent's reason."""
    n = 0
    rows = session.execute(
        select(Run, SourceFile.inherited_from_id)
        .join(SourceFile, SourceFile.id == Run.source_file_id)
        .where(Run.project_id == child_id, Run.split == "unknown", SourceFile.inherited_from_id.is_not(None))
    ).all()
    for run, parent_sf in rows:
        parent = session.scalar(select(Run).where(Run.source_file_id == parent_sf))
        if parent is None or parent.split == "unknown":
            continue
        _set_split(
            session,
            run,
            parent.split,
            "inherited",
            f"byte-identical copy of {parent_name}'s file; {parent_name}: {parent.split_reason}",
        )
        n += 1
    return n
