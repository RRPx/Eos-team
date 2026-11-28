export type UserRole = "admin" | "team_member" | "observer";

export type ScoreStatus = "on_track" | "off_track" | "pending";

export interface User {
  id: string;
  name: string;
  role: UserRole;
  email?: string;
}

export interface Team {
  id: string;
  name: string;
}

export interface TeamMember extends User {
  is_team_member: boolean;
  can_own: boolean;
}

export interface TeamContext {
  team_id: string;
  can_write: boolean;
  users: TeamMember[];
  eligible_owners: TeamMember[];
  summary: {
    current_week_start: string;
    last_closed_week_start: string;
    todo_completion: Record<string, unknown> | null;
    overdue_todo_ids: string[];
    issue_order: string[];
  };
}

export interface ScorecardCell {
  week_start: string;
  value: string | null;
  status: ScoreStatus;
  issue_id: string | null;
}

export interface Measurable {
  id: string;
  name: string;
  owner_id: string;
  unit: string;
  goal: {
    type: string;
    value?: number;
    min?: number;
    max?: number;
  };
  cells: ScorecardCell[];
}

export interface Scorecard {
  team_id: string;
  weeks: string[];
  measurables: Measurable[];
}

export interface ScoreUpdateResponse {
  measurable_id: string;
  week_start: string;
  value: string;
  status: ScoreStatus;
}

export interface IssueSource {
  measurable_id: string;
  week_start: string;
}

export interface Issue {
  id: string;
  team_id: string;
  title: string;
  owner_id: string;
  priority: number | null;
  created_at: string;
  solved_at: string | null;
  resolution_note: string | null;
  source?: IssueSource | null;
  source_measurable_id?: string | null;
  source_week_start?: string | null;
}

export interface Todo {
  id: string;
  team_id?: string;
  title: string;
  owner_id: string;
  due_date: string;
  done_at: string | null;
  source_issue_id?: string | null;
  created_at?: string;
  overdue?: boolean;
}

export interface Milestone {
  id: string;
  title: string;
  due_date: string;
  done: boolean;
}

export interface Rock {
  id: string;
  title: string;
  owner_id: string;
  seeded_status: string;
  status: string;
  progress_percent: number;
  milestones: Milestone[];
}

export interface RocksResponse {
  team_id: string;
  quarter: string;
  rocks: Rock[];
}

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

function asObject(value: unknown): Record<string, unknown> | null {
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    return null;
  }

  return value as Record<string, unknown>;
}

function normalizeUser(value: unknown): User | null {
  const data = asObject(value);

  if (!data || typeof data.id !== "string") {
    return null;
  }

  return {
    id: data.id,
    name: String(data.name ?? data.id),
    role: String(data.role ?? "observer") as UserRole,
    email: typeof data.email === "string" ? data.email : undefined,
  };
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    ...options,
    credentials: "same-origin",
    cache: "no-store",
    headers: {
      ...(options.body !== undefined
        ? { "Content-Type": "application/json" }
        : {}),
      ...options.headers,
    },
  });

  const raw = await response.text();
  let payload: unknown;

  try {
    payload = raw ? JSON.parse(raw) : null;
  } catch {
    payload = raw;
  }

  if (!response.ok) {
    const data = asObject(payload);
    const detail = data?.detail;

    const message =
      typeof detail === "string"
        ? detail
        : detail !== undefined
          ? JSON.stringify(detail)
          : typeof payload === "string"
            ? payload
            : response.statusText;

    throw new ApiError(response.status, message);
  }

  return payload as T;
}

async function csrfToken(): Promise<string> {
  const result = await request<{ csrf_token: string }>("/api/auth/csrf");

  if (typeof result?.csrf_token !== "string") {
    throw new Error("Invalid CSRF response.");
  }

  return result.csrf_token;
}

async function protectedRequest<T>(
  path: string,
  method: "POST" | "PUT" | "PATCH" | "DELETE",
  body?: unknown,
): Promise<T> {
  const token = await csrfToken();

  return request<T>(path, {
    method,
    headers: {
      "X-CSRF-Token": token,
    },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
}

function teamPath(teamId: string): string {
  return `/api/teams/${encodeURIComponent(teamId)}`;
}

function scorePath(
  teamId: string,
  measurableId: string,
  weekStart: string,
): string {
  return (
    `${teamPath(teamId)}/measurables/` +
    `${encodeURIComponent(measurableId)}/scores/` +
    encodeURIComponent(weekStart)
  );
}

function issuePath(teamId: string, issueId: string): string {
  return `${teamPath(teamId)}/issues/` + encodeURIComponent(issueId);
}

function todoPath(teamId: string, todoId: string): string {
  return `${teamPath(teamId)}/todos/` + encodeURIComponent(todoId);
}

export const api = {
  async me(): Promise<User | null> {
    try {
      const payload = await request<unknown>("/api/auth/me");

      const data = asObject(payload);

      return normalizeUser(data?.user ?? payload);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        return null;
      }

      throw error;
    }
  },

  async switchUser(userId: string): Promise<void> {
    await request("/api/auth/switch", {
      method: "POST",
      body: JSON.stringify({ user_id: userId }),
    });
  },

  async teams(): Promise<Team[]> {
    const payload = await request<unknown>("/api/teams");

    const data = asObject(payload);

    const list = Array.isArray(payload) ? payload : data?.teams;

    if (!Array.isArray(list)) {
      throw new Error("Unexpected team list response.");
    }

    return list.map((item) => {
      const team = asObject(item);

      if (!team || typeof team.id !== "string") {
        throw new Error("Invalid team response.");
      }

      return {
        id: team.id,
        name: String(team.name ?? team.id),
      };
    });
  },

  context(teamId: string): Promise<TeamContext> {
    return request(`${teamPath(teamId)}/context`);
  },

  scorecard(teamId: string): Promise<Scorecard> {
    return request(`${teamPath(teamId)}/scorecard`);
  },

  issues(teamId: string, solved = false): Promise<Issue[]> {
    return request(`${teamPath(teamId)}/issues?solved=${solved}`);
  },

  todos(teamId: string): Promise<Todo[]> {
    return request(`${teamPath(teamId)}/todos`);
  },

  rocks(teamId: string): Promise<RocksResponse> {
    return request(`${teamPath(teamId)}/rocks`);
  },

  saveScore(
    teamId: string,
    measurableId: string,
    weekStart: string,
    value: string,
  ): Promise<ScoreUpdateResponse> {
    return protectedRequest(scorePath(teamId, measurableId, weekStart), "PUT", {
      value,
    });
  },

  makeIssue(
    teamId: string,
    measurableId: string,
    weekStart: string,
  ): Promise<Issue> {
    return protectedRequest(
      `${scorePath(teamId, measurableId, weekStart)}/make-issue`,
      "POST",
    );
  },

  createIssue(
    teamId: string,
    title: string,
    priority: number | null,
  ): Promise<Issue> {
    return protectedRequest(`${teamPath(teamId)}/issues`, "POST", {
      title,
      priority,
    });
  },

  setIssuePriority(
    teamId: string,
    issueId: string,
    priority: number | null,
  ): Promise<Issue> {
    return protectedRequest(`${issuePath(teamId, issueId)}/priority`, "PATCH", {
      priority,
    });
  },

  solveIssue(
    teamId: string,
    issueId: string,
    resolutionNote: string,
  ): Promise<Issue> {
    return protectedRequest(`${issuePath(teamId, issueId)}/solve`, "POST", {
      note: resolutionNote,
    });
  },

  addIssueTodo(
    teamId: string,
    issueId: string,
    title: string,
    ownerId: string,
  ): Promise<Todo> {
    return protectedRequest(`${issuePath(teamId, issueId)}/todos`, "POST", {
      title,
      owner_id: ownerId,
    });
  },

  setTodoCompletion(
    teamId: string,
    todoId: string,
    done: boolean,
  ): Promise<Todo> {
    return protectedRequest(`${todoPath(teamId, todoId)}/completion`, "PATCH", {
      done,
    });
  },
};
