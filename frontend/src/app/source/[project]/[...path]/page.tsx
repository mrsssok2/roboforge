import { Suspense } from "react";

import FeatureOffNotice from "@/components/FeatureOffNotice";
import { apiGet, FeatureOff } from "@/lib/api";
import type { SourceFile } from "@/lib/types";

async function Source({ params, searchParams }: PageProps<"/source/[project]/[...path]">) {
  const { project, path } = await params;
  const { commit } = await searchParams;
  const rel = path.map(decodeURIComponent).join("/");
  let f: SourceFile;
  try {
    f = await apiGet<SourceFile>(`/api/source/${encodeURIComponent(project)}/${rel.split("/").map(encodeURIComponent).join("/")}`);
  } catch (e) {
    if (e instanceof FeatureOff) return <FeatureOffNotice message={e.message} />;
    throw e;
  }
  return (
    <>
      <h1 className="path">
        {project} / {f.path}
      </h1>
      <p className="small">
        Committed content as imported, at <code title={f.commit}>{f.commit.slice(0, 7)}</code>
        {f.last_commit ? (
          <>
            {" "}
            (last changed in <code title={f.last_commit}>{f.last_commit.slice(0, 7)}</code>, {f.last_commit_date})
          </>
        ) : null}
        {f.inherited ? " · identical to the parent project's file" : ""}
      </p>
      {typeof commit === "string" && commit !== f.commit ? (
        <p className="notice">The link asked for commit {commit.slice(0, 7)}; the stored copy is at {f.commit.slice(0, 7)}.</p>
      ) : null}
      {f.text === null ? (
        <p className="notice">{f.reason ?? f.error ?? "No stored text for this file."}</p>
      ) : (
        <pre className="source">
          {f.text.split("\n").map((line, i) => (
            <span key={i} id={`L${i + 1}`} className="line">
              <a href={`#L${i + 1}`} className="ln" aria-hidden="true">
                {i + 1}
              </a>
              {line + "\n"}
            </span>
          ))}
        </pre>
      )}
    </>
  );
}

export default function Page(props: PageProps<"/source/[project]/[...path]">) {
  return (
    <main className="wide">
      <Suspense fallback={<p>Loading file…</p>}>
        <Source {...props} />
      </Suspense>
    </main>
  );
}
