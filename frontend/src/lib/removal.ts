import { apiFetch } from "@/lib/api";

// Everything attached to a department, by name (from GET /removal/departments/{id}).
export interface DepartmentAttachments {
  roles_with_people: string[];
  empty_roles: string[];
  open_tasks: string[];
  kpis: string[];
  workflow_templates: string[];
  running_cases: string[];
  pending_recommendations: number;
}

export interface DepartmentChoices {
  move_to_department_id: string | null;
  open_tasks: "move" | "cancel";
}

export interface RoleAttachments {
  people: string[];
  roles_reporting_to_it: string[];
  pending_recommendations: number;
}

export function loadDepartmentAttachments(departmentId: string) {
  return apiFetch<DepartmentAttachments>("/removal/departments/" + departmentId);
}

// The confirmed delete: also deals with everything attached.
export function removeDepartmentAndAttached(departmentId: string, choices: DepartmentChoices) {
  return apiFetch("/removal/departments/" + departmentId, { method: "POST", body: choices });
}

export function loadRoleAttachments(positionId: string) {
  return apiFetch<RoleAttachments>("/removal/positions/" + positionId);
}

export function removeRoleAndAttached(positionId: string, movePeopleTo: string | null) {
  return apiFetch("/removal/positions/" + positionId, {
    method: "POST",
    body: { move_people_to_position_id: movePeopleTo },
  });
}

export function hasAttachments(found: DepartmentAttachments): boolean {
  const names =
    found.roles_with_people.length +
    found.empty_roles.length +
    found.open_tasks.length +
    found.kpis.length +
    found.workflow_templates.length +
    found.running_cases.length;
  return names + found.pending_recommendations > 0;
}
