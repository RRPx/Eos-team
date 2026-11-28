"use client";

import {
  CalendarDays,
  CheckCircle2,
  ClipboardList,
  ListChecks,
  Star,
  Users,
} from "lucide-react";
import type { MeetingState } from "@/lib/meeting-api";
import type { TeamContext } from "@/lib/api";

type Status = "on_track" | "off_track" | "pending";

interface SummarySnapshot {
  scorecard_week: string;
  measurable_status: Record<string, Status>;
  issues_solved: string[];
  todos_created: string[];
  attendee_ids: string[];
  rating: number | null;
}

interface Props {
  meeting: MeetingState;
  context?: TeamContext;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isStringList(value: unknown): value is string[] {
  return (
    Array.isArray(value) && value.every((item) => typeof item === "string")
  );
}

function parseSnapshot(value: unknown): SummarySnapshot | null {
  if (!isRecord(value)) return null;
  if (typeof value.scorecard_week !== "string") return null;
  if (!isRecord(value.measurable_status)) return null;
  if (!isStringList(value.issues_solved)) return null;
  if (!isStringList(value.todos_created)) return null;
  if (!isStringList(value.attendee_ids)) return null;
  if (value.rating !== null && typeof value.rating !== "number") return null;

  const statuses = Object.entries(value.measurable_status);
  if (
    !statuses.every(
      ([, status]) =>
        status === "on_track" || status === "off_track" || status === "pending",
    )
  )
    return null;

  return {
    scorecard_week: value.scorecard_week,
    measurable_status: Object.fromEntries(statuses) as Record<string, Status>,
    issues_solved: value.issues_solved,
    todos_created: value.todos_created,
    attendee_ids: value.attendee_ids,
    rating: value.rating,
  };
}

const statusStyles: Record<Status, string> = {
  on_track: "bg-emerald-50 text-emerald-700",
  off_track: "bg-rose-50 text-rose-700",
  pending: "bg-amber-50 text-amber-700",
};

const statusLabels: Record<Status, string> = {
  on_track: "On track",
  off_track: "Off track",
  pending: "Pending",
};

function formatTimestamp(value: string | null): string {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}

function SummarySection({
  title,
  icon: Icon,
  items,
  empty,
  display,
}: {
  title: string;
  icon: typeof Users;
  items: string[];
  empty: string;
  display?: (id: string) => string;
}) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5">
      <h3 className="mb-4 flex items-center gap-2 text-base font-bold text-slate-900">
        <Icon size={18} className="text-indigo-600" />
        {title}{" "}
        <span className="ml-auto text-sm text-slate-400">{items.length}</span>
      </h3>
      {items.length === 0 ? (
        <p className="text-sm text-slate-500">{empty}</p>
      ) : (
        <ul className="space-y-2">
          {items.map((id) => (
            <li
              key={id}
              className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-700"
            >
              <span className="font-medium">{display?.(id) ?? id}</span>
              {display && display(id) !== id && (
                <span className="ml-2 text-xs text-slate-400">({id})</span>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export default function MeetingSummary({ meeting, context }: Props) {
  const summary = parseSnapshot(meeting.summary);

  if (!meeting.ended_at) {
    return (
      <p className="text-sm text-slate-500">
        The summary is available after the meeting ends.
      </p>
    );
  }

  if (!summary) {
    return (
      <div
        role="alert"
        className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800"
      >
        The saved summary is unavailable or does not match the expected snapshot
        format.
      </div>
    );
  }

  const entries = Object.entries(summary.measurable_status);
  const attendeeName = (id: string) =>
    context?.users.find((user) => user.id === id)?.name ?? id;

  return (
    <div className="space-y-5 text-left">
      <div className="rounded-2xl bg-slate-900 p-6 text-white">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-emerald-300">
          <CheckCircle2 size={16} /> Saved historical snapshot
        </div>
        <h2 className="mt-3 text-2xl font-bold">Meeting Summary</h2>
        <p className="mt-2 text-sm text-slate-300">
          Ended {formatTimestamp(meeting.ended_at)}
        </p>
        <p className="mt-1 text-xs text-slate-400">Meeting ID: {meeting.id}</p>
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <CalendarDays size={15} /> Reviewed week
          </div>
          <p className="mt-2 text-lg font-bold text-slate-900">
            {summary.scorecard_week}
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <Users size={15} /> Attendees
          </div>
          <p className="mt-2 text-lg font-bold text-slate-900">
            {summary.attendee_ids.length}
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <Star size={15} /> Average rating
          </div>
          <p className="mt-2 text-lg font-bold text-slate-900">
            {summary.rating === null
              ? "Not rated"
              : summary.rating.toFixed(1) + " / 10"}
          </p>
        </div>
      </div>

      <section className="rounded-2xl border border-slate-200 bg-white p-5">
        <h3 className="mb-4 flex items-center gap-2 text-base font-bold text-slate-900">
          <ListChecks size={18} className="text-indigo-600" /> Scorecard status
          at meeting end
        </h3>
        {entries.length === 0 ? (
          <p className="text-sm text-slate-500">
            No measurables in this snapshot.
          </p>
        ) : (
          <ul className="space-y-2">
            {entries.map(([measurableId, status]) => (
              <li
                key={measurableId}
                className="flex items-center justify-between gap-3 rounded-lg bg-slate-50 px-3 py-2"
              >
                <span className="break-all text-sm text-slate-700">
                  {measurableId}
                </span>
                <span
                  className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-semibold ${statusStyles[status]}`}
                >
                  {statusLabels[status]}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <div className="grid gap-4 md:grid-cols-2">
        <SummarySection
          title="Issues solved"
          icon={CheckCircle2}
          items={summary.issues_solved}
          empty="No Issues were solved during this meeting."
        />
        <SummarySection
          title="To-Dos created"
          icon={ClipboardList}
          items={summary.todos_created}
          empty="No To-Dos were created during this meeting."
        />
      </div>

      <SummarySection
        title="Attendees"
        icon={Users}
        items={summary.attendee_ids}
        empty="No recorded attendees."
        display={attendeeName}
      />

      <p className="text-xs leading-5 text-slate-500">
        Summary contents are read from the persisted meeting snapshot. Names
        shown for attendees are resolved from the current team directory; the
        saved attendee IDs are authoritative.
      </p>
    </div>
  );
}
