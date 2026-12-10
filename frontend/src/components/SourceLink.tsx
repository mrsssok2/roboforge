import Link from "next/link";
import type { ReactNode } from "react";

import type { SourceRef } from "@/lib/types";

/** Every number on a page goes through this link to its committed source line. */
export default function SourceLink({ src, children }: { src: SourceRef; children: ReactNode }) {
  const where = `${src.project} ${src.path}${src.line ? `:${src.line}` : ""} @ ${src.commit.slice(0, 7)}`;
  return (
    <Link href={src.url} className="src" title={where} data-source={where}>
      {children}
    </Link>
  );
}
