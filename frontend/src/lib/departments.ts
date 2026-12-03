import { apiFetch } from "@/lib/api";

// What the "Add department" and "Edit department" window sends. null = not set.
export interface DepartmentFields {
  name: string;
  is_critical: boolean;
  revenue_allocation_percentage: string | null;
  profit_margin_percentage: string | null;
}

export interface SavedDepartment extends DepartmentFields {
  id: string;
  head_employee_id?: string | null;
}

export function addDepartment(fields: DepartmentFields) {
  return apiFetch<SavedDepartment>("/departments", { method: "POST", body: fields });
}

export function saveDepartment(departmentId: string, fields: DepartmentFields) {
  return apiFetch<SavedDepartment>("/departments/" + departmentId, { method: "PATCH", body: fields });
}

// null removes the head.
export function setDepartmentHead(departmentId: string, employeeId: string | null) {
  return apiFetch<SavedDepartment>("/departments/" + departmentId, {
    method: "PATCH",
    body: { head_employee_id: employeeId },
  });
}

export function removeDepartment(departmentId: string) {
  return apiFetch<SavedDepartment>("/departments/" + departmentId, { method: "DELETE" });
}

// Brings back a deleted department: the same one, with its history.
export function restoreDepartment(departmentId: string) {
  return apiFetch<SavedDepartment>("/departments/" + departmentId + "/restore", { method: "POST" });
}
