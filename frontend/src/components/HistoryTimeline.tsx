import { Clock } from "lucide-react";
import { formatLocalDateTime } from "../lib/api";
import type { CommitmentEvent } from "../types/api";

interface HistoryTimelineProps {
  events: CommitmentEvent[];
  loading: boolean;
}

export function HistoryTimeline({ events, loading }: HistoryTimelineProps) {
  if (loading) {
    return <p className="text-sm text-slate-500">Loading event history...</p>;
  }

  if (events.length === 0) {
    return (
      <p className="rounded-md border border-dashed border-slate-300 p-6 text-center text-sm text-slate-500">
        No events recorded for this commitment yet.
      </p>
    );
  }

  return (
    <ol className="relative space-y-4 border-l border-slate-200 pl-6">
      {events.map((event) => (
        <li key={event.id} className="relative">
          <span className="absolute -left-[31px] top-1 flex h-4 w-4 items-center justify-center rounded-full border border-indigo-200 bg-white">
            <Clock className="h-2.5 w-2.5 text-indigo-600" />
          </span>
          <div className="rounded-md border border-slate-200 bg-white p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-sm font-semibold text-slate-900">
                {event.event_type.replaceAll("_", " ")}
              </span>
              <span className="text-xs text-slate-500">
                {formatLocalDateTime(event.created_at)} · {event.actor}
              </span>
            </div>
            <pre className="mt-2 overflow-x-auto rounded bg-slate-50 p-2 text-xs text-slate-700">
              {JSON.stringify(event.event_data, null, 2)}
            </pre>
          </div>
        </li>
      ))}
    </ol>
  );
}
