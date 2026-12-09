"""CLAUDE.md rule 5: docs/incidents/incidents.jsonl records follow the schema in docs/incidents/README.md."""

import json
import re

ID = re.compile(r"^RF-INC-\d{4}$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2})?Z?)?$")
STR_FIELDS = ("component", "symptom", "root_cause", "test_added")


def test_incident_records(repo):
    seen = set()
    for n, line in enumerate((repo / "docs/incidents/incidents.jsonl").read_text().splitlines(), 1):
        if not line.strip():
            continue
        rec = json.loads(line)
        where = f"incidents.jsonl:{n}"
        assert ID.match(rec.get("id", "")), f"{where}: bad id"
        assert rec["id"] not in seen, f"{where}: duplicate id"
        seen.add(rec["id"])
        assert DATE.match(rec.get("date", "")), f"{where}: bad date"
        for f in STR_FIELDS:
            assert isinstance(rec.get(f), str) and rec[f].strip(), f"{where}: {f} missing"
        assert isinstance(rec.get("logs"), list), f"{where}: logs must be a list"
        assert isinstance(rec.get("evidence"), list) and rec["evidence"], f"{where}: evidence must be a non-empty list"
        for ev in rec["evidence"]:
            assert {"file", "line", "commit", "text"} <= set(ev), f"{where}: evidence item needs file/line/commit/text"
        assert isinstance(rec.get("fix_commit"), (str, list)), f"{where}: fix_commit missing"
