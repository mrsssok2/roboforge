import { timeAgo } from "@/lib/time";
import type { ActivityEvent } from "@/lib/types";

export default function ActivityFeed({ events, now }: { events: ActivityEvent[]; now: Date }) {
  if (!events.length) return <p className="muted">No finished imports yet.</p>;
  return (
    <ul className="feed">
      {events.map((e) => (
        <li key={`${e.job}-${e.project}-${e.kind}`}>
          <div>
            <div>{e.text}</div>
            <div className="muted small">
              job {e.job} · {e.trigger}
              {e.commit ? ` · commit ${e.commit.slice(0, 7)}` : ""}
              {e.numbers_checked ? ` · ${e.numbers_ok ?? 0} / ${e.numbers_checked} numbers checked` : ""}
            </div>
          </div>
          <time className="when" dateTime={e.time} title={e.time}>
            {timeAgo(e.time, now)}
          </time>
        </li>
      ))}
    </ul>
  );
}
