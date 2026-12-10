/** User decision 2026-12-10: keep 0.90 but always label it unvalidated (no labelled data exists to tune it). */
export default function GroupThreshold({ threshold }: { threshold: number }) {
  return (
    <span className="unvalidated" title="chosen from the unlabelled similarity distribution; not validated">
      threshold {threshold.toFixed(2)} (unvalidated)
    </span>
  );
}
