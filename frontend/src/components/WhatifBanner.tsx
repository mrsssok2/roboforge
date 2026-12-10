import { WHATIF_LABEL } from "@/lib/types";

/** Shown above every What-if view (design 9.4). Never removed, never softened. */
export default function WhatifBanner() {
  return (
    <div className="whatif-banner" role="note">
      <strong>{WHATIF_LABEL}</strong>. Saved verdicts re-scored with changed thresholds. No robot ran; nothing is
      written to any project; never part of the dashboard numbers.
    </div>
  );
}
