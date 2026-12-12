import { Suspense } from "react";

import AskBox from "@/components/AskBox";
import FeatureOffNotice from "@/components/FeatureOffNotice";
import { apiGet, FeatureOff } from "@/lib/api";

type AskConfig = {
  model: string;
  k: number;
  prompt_version: string;
  config_sha256: string;
};

async function Ask() {
  let c: AskConfig;
  try {
    c = await apiGet<AskConfig>("/api/ask/config");
  } catch (e) {
    if (e instanceof FeatureOff)
      return <FeatureOffNotice message={e.message} flag="ask_rag,llm_bridge" />;
    throw e;
  }
  return (
    <>
      <p className="muted small">
        Answers only from the committed docs, results and incident logs ({c.k}{" "}
        retrieved passages, {c.model} on the local GPU, prompt{" "}
        {c.prompt_version}). Every sentence cites its source; every number is
        checked against the cited source. If the sources do not say it, the
        answer is &ldquo;not found in the sources&rdquo;.
      </p>
      <AskBox />
    </>
  );
}

export default function AskPage() {
  return (
    <main>
      <h1>Ask RoboForge</h1>
      <Suspense fallback={<p className="muted">loading…</p>}>
        <Ask />
      </Suspense>
    </main>
  );
}
