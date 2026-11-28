import type { UserRole } from "./api";

export interface DemoUser {
  id: string;
  name: string;
  role: UserRole;
}

export const DEMO_USERS: DemoUser[] = [
  { id: "u1", name: "Avery Admin", role: "admin" },
  { id: "u2", name: "Blake Brooks", role: "team_member" },
  { id: "u3", name: "Casey Cho", role: "team_member" },
  { id: "u4", name: "Dana Diaz", role: "team_member" },
  { id: "u5", name: "Ellis Evans", role: "observer" },
  { id: "u6", name: "Finley Ford", role: "team_member" },
  { id: "u7", name: "Gray Green", role: "observer" },
  { id: "u8", name: "Harper Hill", role: "team_member" },
  { id: "u9", name: "Indy Ito", role: "team_member" },
];

export function roleLabel(role: UserRole): string {
  switch (role) {
    case "admin":
      return "Administrator";
    case "team_member":
      return "Team Member";
    case "observer":
      return "Observer";
  }
}
