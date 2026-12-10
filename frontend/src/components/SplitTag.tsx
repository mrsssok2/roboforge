import { SPLIT_HELP, SPLIT_LABEL, SPLITS, type Split } from "@/lib/types";

/** Coloured tag that always carries the split word. Tooltip: the run's own reason (WHY), else what the split means.
 *  An unexpected value is shown as its own text with the neutral "unknown" style. */
export default function SplitTag({ split, reason }: { split: Split | string; reason?: string | null }) {
  const known = (SPLITS as readonly string[]).includes(split);
  if (!known)
    return (
      <span className="tag tag-unknown" title={reason ?? undefined}>
        {split}
      </span>
    );
  const s = split as Split;
  return (
    <span className={`tag tag-${s}`} title={reason ?? SPLIT_HELP[s]}>
      {SPLIT_LABEL[s].replace(" (not judged)", "")}
    </span>
  );
}
