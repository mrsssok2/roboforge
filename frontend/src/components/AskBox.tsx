"use client";

import { useState, type FormEvent } from "react";

import SplitTag from "./SplitTag";
import {
  sourceUrl,
  type AskError,
  type AskResponse,
  type AskSource,
} from "@/lib/types";

/** "a [S1][S2]. b" -> ["a ", {cite:"S1"}, {cite:"S2"}, ". b"] */
export function answerParts(text: string): (string | { cite: string })[] {
  const out: (string | { cite: string })[] = [];
  let last = 0;
  for (const m of text.matchAll(/\[(S\d+)\]/g)) {
    if (m.index > last) out.push(text.slice(last, m.index));
    out.push({ cite: m[1] });
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

const WHY: Record<string, string> = {
  weak_retrieval:
    "retrieval found nothing close enough, so the model was not asked",
  llm: "the model found no answer in the retrieved sources",
  guard:
    "the model's answer used numbers not in the sources it cited (checked twice), so it is not shown",
};

function SourceLine({ s }: { s: AskSource }) {
  return (
    <li>
      <a href={sourceUrl(s)} className="src">
        [{s.id}] {s.project} {s.path}:{s.line_start}-{s.line_end}
      </a>{" "}
      {s.split ? (
        <SplitTag split={s.split} />
      ) : (
        <span className="muted small">split not recorded</span>
      )}
      {s.also_in.length > 0 && (
        <span className="muted small">
          {" "}
          · same file in {s.also_in.join(", ")}
        </span>
      )}
      {s.heading && <div className="muted small">{s.heading}</div>}
    </li>
  );
}

export default function AskBox() {
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<AskResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (q.trim().length < 3 || busy) return;
    setBusy(true);
    setRes(null);
    setErr(null);
    try {
      const r = await fetch("/api/ask", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ question: q.trim() }),
      });
      const body = await r.json();
      if (r.status === 409) setErr(`${body.detail}.`);
      else if (!r.ok || body.reason === "error")
        setErr((body as AskError).message ?? `HTTP ${r.status}`);
      else setRes(body as AskResponse);
    } catch (x) {
      setErr(`request failed: ${String(x)}`);
    } finally {
      setBusy(false);
    }
  }

  const byId = new Map((res?.sources ?? []).map((s) => [s.id, s]));
  return (
    <>
      <form onSubmit={submit} className="ask-form">
        <label htmlFor="ask-q">Question</label>
        <textarea
          id="ask-q"
          rows={2}
          maxLength={500}
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="e.g. Why did Gurdy 4.0's first flight run die before launching anything?"
        />
        <button type="submit" disabled={busy}>
          {busy ? "Asking…" : "Ask"}
        </button>
        {busy && (
          <p className="muted small" role="status">
            Waiting for the local model (loading it takes about 35 s; it is
            unloaded after each answer).
          </p>
        )}
      </form>
      {err && (
        <p className="notice" role="alert">
          {err}
        </p>
      )}
      {res && (
        <section aria-label="answer" className="ask-answer">
          {res.found ? (
            <p className="ask-text">
              {answerParts(res.answer).map((p, i) => {
                if (typeof p === "string") return <span key={i}>{p}</span>;
                const s = byId.get(p.cite);
                return s ? (
                  <a
                    key={i}
                    href={sourceUrl(s)}
                    className="cite"
                    title={`${s.project} ${s.path}:${s.line_start}`}
                  >
                    {p.cite}
                  </a>
                ) : (
                  <span key={i}>[{p.cite}]</span>
                );
              })}
            </p>
          ) : (
            <>
              <p className="ask-text">not found in the sources</p>
              <p className="muted small">{res.reason ? WHY[res.reason] : ""}</p>
            </>
          )}
          {res.cited.length > 0 && (
            <>
              <h2>Cited sources</h2>
              <ul aria-label="cited sources" className="ask-sources">
                {res.cited.map((s) => (
                  <SourceLine key={s.id} s={s} />
                ))}
              </ul>
            </>
          )}
          {res.guard && (
            <p className="muted small">
              {res.guard.ok
                ? `Number check passed${res.guard.retried ? " after one retry" : ""}: every number in the answer is in a source it cites.`
                : "Number check failed twice:"}
            </p>
          )}
          {res.guard && res.guard.violations.length > 0 && (
            <ul className="muted small">
              {res.guard.violations.map((v) => (
                <li key={v}>{v}</li>
              ))}
            </ul>
          )}
          <p className="muted small">
            {res.model} · prompt {res.prompt_version} ·{" "}
            {res.latency_s.toFixed(1)} s total
            {res.llm_s ? ` (model ${res.llm_s.toFixed(1)} s)` : ""}
            {res.cached ? " · cached answer" : ""} · retrieval: best BM25{" "}
            {res.retrieval.top_bm25}, best cosine {res.retrieval.top_cosine}
            {res.retrieval.projects
              ? ` · searched ${res.retrieval.projects.join(", ")}`
              : " · searched all projects"}
          </p>
          <details>
            <summary>All {res.sources.length} retrieved sources</summary>
            <ul className="ask-sources">
              {res.sources.map((s) => (
                <SourceLine key={s.id} s={s} />
              ))}
            </ul>
          </details>
        </section>
      )}
    </>
  );
}
