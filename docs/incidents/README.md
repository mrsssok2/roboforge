# RoboForge incident log

`incidents.jsonl`: one JSON record per line, appended whenever a root cause is found (CLAUDE.md rule 5). Never rewrite
an old record; correct it with a new record that references the old id. `tests/test_incidents_log.py` checks the schema.

| field | type | meaning |
|---|---|---|
| id | `RF-INC-NNNN` | unique, increasing |
| date | ISO date or datetime | when found |
| component | string | importer, api, web, rag, whatif, llm, infra, ... |
| symptom | string | what was observed |
| logs | list of strings | committed paths / commands that show it |
| root_cause | string | the cause, or `NOT CONFIRMED: ...` |
| evidence | list of `{file, line, commit, text}` | where the cause is shown |
| fix_commit | string or list | commit(s) of the fix, or `none` |
| test_added | string | test that guards it, or `none` + reason |
