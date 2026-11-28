"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  CalendarClock,
  ChevronDown,
  ChevronUp,
  History,
  LoaderCircle,
  RefreshCw,
} from "lucide-react";
import { meetingApi, type MeetingState } from "@/lib/meeting-api";

interface Props {
  teamId: string;
  userId: string;
  selectedMeetingId: string | null;
  onSelectMeeting: (id: string) => void;
  onReturnToLive: () => void;
}

function formatDate(value: string | null): string {
  if (!value) return "Unknown date";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime())
    ? value
    : parsed.toLocaleString(undefined, {
        year: "numeric",
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
      });
}

function formatError(error: unknown): string {
  return error instanceof Error
    ? error.message
    : "Unable to load meeting history.";
}

export default function MeetingHistory({
  teamId,
  userId,
  selectedMeetingId,
  onSelectMeeting,
  onReturnToLive,
}: Props) {
  const [expanded, setExpanded] = useState(false);

  const historyQuery = useQuery({
    queryKey: ["meeting-history", userId, teamId],
    queryFn: () => meetingApi.history(teamId),
    enabled: Boolean(userId && teamId && expanded),
    refetchOnWindowFocus: true,
  });

  const meetings: MeetingState[] = historyQuery.data ?? [];

  return (
    <section
      className="mb-6 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm"
      aria-label="Meeting history"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 p-5">
        <div className="flex items-center gap-3">
          <span className="rounded-xl bg-indigo-50 p-2.5 text-indigo-600">
            <History size={20} />
          </span>
          <div>
            <h2 className="font-bold text-slate-900">Meeting history</h2>
            <p className="text-sm text-slate-500">
              Browse completed meetings and their saved summaries
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {selectedMeetingId && (
            <button
              type="button"
              onClick={onReturnToLive}
              className="rounded-lg border border-indigo-200 px-3 py-2 text-sm font-semibold text-indigo-700 hover:bg-indigo-50"
            >
              Return to live
            </button>
          )}
          {expanded && (
            <button
              type="button"
              aria-label="Refresh meeting history"
              title="Refresh meeting history"
              onClick={() => void historyQuery.refetch()}
              disabled={historyQuery.isFetching}
              className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50 disabled:opacity-50"
            >
              <RefreshCw size={17} />
            </button>
          )}
          <button
            type="button"
            onClick={() => setExpanded((value) => !value)}
            aria-expanded={expanded}
            aria-controls="meeting-history-list"
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-3 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
          >
            {expanded ? "Hide history" : "Browse history"}
            {expanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
          </button>
        </div>
      </div>
      {expanded && (
        <div
          id="meeting-history-list"
          className="border-t border-slate-100 px-5 pb-5"
        >
          {historyQuery.isPending ? (
            <div className="flex items-center gap-2 py-6 text-sm text-slate-500">
              <LoaderCircle size={17} className="animate-spin" /> Loading
              completed meetings…
            </div>
          ) : historyQuery.isError ? (
            <div role="alert" className="py-5 text-sm text-red-600">
              {formatError(historyQuery.error)}
              <button
                type="button"
                onClick={() => void historyQuery.refetch()}
                className="ml-3 font-semibold underline"
              >
                Retry
              </button>
            </div>
          ) : meetings.length === 0 ? (
            <p className="py-6 text-sm text-slate-500">
              No completed meetings have been recorded for this team.
            </p>
          ) : (
            <>
              <p className="py-3 text-xs text-slate-500">
                Showing {meetings.length} most recent completed meetings. Each
                summary is a saved snapshot.
              </p>
              <ul className="max-h-80 space-y-2 overflow-y-auto">
                {meetings.map((meeting) => {
                  const selected = meeting.id === selectedMeetingId;
                  return (
                    <li key={meeting.id}>
                      <button
                        type="button"
                        onClick={() => onSelectMeeting(meeting.id)}
                        aria-current={selected ? "true" : undefined}
                        className={`flex w-full flex-wrap items-center justify-between gap-3 rounded-xl border px-4 py-3 text-left transition-colors ${
                          selected
                            ? "border-indigo-300 bg-indigo-50"
                            : "border-slate-200 hover:border-indigo-200 hover:bg-slate-50"
                        }`}
                      >
                        <span className="flex min-w-0 items-center gap-3">
                          <CalendarClock
                            size={18}
                            className="shrink-0 text-indigo-600"
                          />
                          <span className="min-w-0">
                            <span className="block text-sm font-semibold text-slate-900">
                              {formatDate(meeting.ended_at)}
                            </span>
                            <span className="block truncate text-xs text-slate-500">
                              ID: {meeting.id}
                            </span>
                          </span>
                        </span>
                        <span className="flex items-center gap-3 text-xs text-slate-600">
                          <span>{meeting.attendees.length} attendees</span>
                          <span>
                            Rating:{" "}
                            {meeting.rating_average == null
                              ? "—"
                              : meeting.rating_average.toFixed(1)}
                          </span>
                          {selected && (
                            <span className="font-bold text-indigo-700">
                              Viewing
                            </span>
                          )}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </>
          )}
        </div>
      )}
    </section>
  );
}
