import { SPLIT_LABEL, type Split } from "@/lib/types";

/** Coloured tag that always carries the split word; the reason (WHY this split / WHY unknown) is the title. */
export default function SplitTag({ split, reason }: { split: Split; reason?: string | null }) {
  return (
    <span className={`tag tag-${split}`} title={reason ?? undefined}>
      {SPLIT_LABEL[split].replace(" (not judged)", "")}
    </span>
  );
}
