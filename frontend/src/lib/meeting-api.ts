/**
 * Level 10 Meeting API client.
 *
 * All meeting state comes from FastAPI.
 * Session cookies authenticate requests.
 * Mutations include the application's CSRF token.
 */

export type MeetingSection = "scorecard" | "ids" | "conclude";

export interface MeetingAttendee {
  user_id: string;
  joined_at: string | null;
}

export interface MeetingRating {
  user_id: string;
  rating: number;
}

export interface MeetingTimer {
  server_now: string;
  live_section_started_at: string | null;
  section_duration_seconds: number;
  section_elapsed_seconds: number;
  section_remaining_seconds: number;
  is_overtime: boolean;
  timer_initialized: boolean;
}

export interface MeetingState extends MeetingTimer {
  id: string;
  team_id: string;
  facilitator_id: string;
  section: MeetingSection;
  current_issue_id: string | null;
  started_at: string;
  section_started_at: string;
  ended_at: string | null;
  attendees: MeetingAttendee[];
  ratings: MeetingRating[];
  rating_average: number | null;
  can_facilitate: boolean;
  summary: Record<string, unknown> | null;
}

export class MeetingApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "MeetingApiError";
  }
}

function meetingBase(teamId: string): string {
  return `/api/teams/${encodeURIComponent(teamId)}/meetings`;
}

async function parseResponse<T>(response: Response): Promise<T> {
  const raw = await response.text();

  let body: unknown = null;

  if (raw) {
    try {
      body = JSON.parse(raw);
    } catch {
      body = raw;
    }
  }

  if (!response.ok) {
    let message = `Request failed (${response.status})`;

    if (body !== null && typeof body === "object" && "detail" in body) {
      const detail = body.detail;

      message = typeof detail === "string" ? detail : JSON.stringify(detail);
    }

    throw new MeetingApiError(response.status, message);
  }

  return body as T;
}

async function getCsrfToken(): Promise<string> {
  const response = await fetch("/api/auth/csrf", {
    credentials: "same-origin",
    cache: "no-store",
  });

  const result = await parseResponse<{
    csrf_token: string;
  }>(response);

  if (!result.csrf_token) {
    throw new Error("CSRF token is missing.");
  }

  return result.csrf_token;
}

async function get<T>(url: string): Promise<T> {
  const response = await fetch(url, {
    method: "GET",
    credentials: "same-origin",
    cache: "no-store",
  });

  return parseResponse<T>(response);
}

async function mutate<T>(
  url: string,
  method: "POST" | "PUT",
  body?: object,
): Promise<T> {
  const csrfToken = await getCsrfToken();

  const response = await fetch(url, {
    method,
    credentials: "same-origin",
    headers: {
      "X-CSRF-Token": csrfToken,
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    ...(body ? { body: JSON.stringify(body) } : {}),
  });

  return parseResponse<T>(response);
}

export const meetingApi = {
  /**
   * Returns null when the team has no active meeting.
   */
  getActive(teamId: string): Promise<MeetingState | null> {
    return get(`${meetingBase(teamId)}/active`);
  },

  /**
   * Works for active and ended meetings.
   */
  get(teamId: string, meetingId: string): Promise<MeetingState> {
    return get(`${meetingBase(teamId)}/${encodeURIComponent(meetingId)}`);
  },

  /**
   * Returns the most recent completed meetings for this team.
   * Requires team read access. Historical snapshots are persisted server-side.
   */
  history(teamId: string): Promise<MeetingState[]> {
    return get(`${meetingBase(teamId)}/history`);
  },

  /**
   * Starts a meeting and assigns the creator
   * as its facilitator.
   */
  start(teamId: string): Promise<MeetingState> {
    return mutate(`${meetingBase(teamId)}/start`, "POST");
  },

  /**
   * Records the current user as an attendee.
   * Rejoining is idempotent.
   */
  join(teamId: string, meetingId: string): Promise<MeetingState> {
    return mutate(
      `${meetingBase(teamId)}/${encodeURIComponent(meetingId)}/join`,
      "POST",
    );
  },

  /**
   * Facilitator only.
   * Scorecard -> IDS -> Conclude.
   */
  advance(teamId: string, meetingId: string): Promise<MeetingState> {
    return mutate(
      `${meetingBase(teamId)}/${encodeURIComponent(meetingId)}/advance`,
      "POST",
    );
  },

  /**
   * Facilitator-only shared Issue focus during IDS.
   * Pass null to clear the focus.
   * FastAPI validates the Issue belongs to this team.
   */
  setCurrentIssue(
    teamId: string,
    meetingId: string,
    issueId: string | null,
  ): Promise<MeetingState> {
    return mutate(
      `${meetingBase(teamId)}/${encodeURIComponent(meetingId)}/current-issue`,
      "PUT",
      { issue_id: issueId },
    );
  },

  /**
   * Ratings can be submitted or updated during
   * Conclude by attending Admins and Team Members.
   */
  rate(
    teamId: string,
    meetingId: string,
    rating: number,
  ): Promise<MeetingState> {
    return mutate(
      `${meetingBase(teamId)}/${encodeURIComponent(meetingId)}/rating`,
      "PUT",
      { rating },
    );
  },

  /**
   * Facilitator only.
   * Ends meeting and persists its summary.
   */
  end(teamId: string, meetingId: string): Promise<MeetingState> {
    return mutate(
      `${meetingBase(teamId)}/${encodeURIComponent(meetingId)}/end`,
      "POST",
    );
  },

  /**
   * SSE endpoint used by EventSource.
   *
   * EventSource will automatically reconnect.
   * The UI will refresh its meeting data on
   * "connected" and "invalidate" events.
   */
  eventsUrl(teamId: string): string {
    return `${meetingBase(teamId)}/live/events`;
  },
};
