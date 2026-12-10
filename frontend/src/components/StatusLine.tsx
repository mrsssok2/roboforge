import LastUpdated from "./LastUpdated";
import { apiGet } from "@/lib/api";
import type { Status } from "@/lib/types";

/** Server side: first value of "last updated" from /api/status. Flag activity_feed off (409) or API unreachable ->
 *  nothing; the sidebar must never break a page. */
export default async function StatusLine() {
  let st: Status | null = null;
  try {
    st = await apiGet<Status>("/api/status");
  } catch {
    st = null;
  }
  return st ? <LastUpdated initial={st} /> : null;
}
