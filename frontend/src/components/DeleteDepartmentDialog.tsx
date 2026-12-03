"use client";

import { useState } from "react";
import Modal from "@/components/Modal";
import AttachedList from "@/components/AttachedList";
import { ApiError } from "@/lib/api";
import { useLoad } from "@/lib/useLoad";
import { hasAttachments, loadDepartmentAttachments } from "@/lib/removal";
import type { DepartmentChoices } from "@/lib/removal";

interface DeleteDepartmentDialogProps {
  departmentId: string;
  name: string;
  // The departments that could take over (never the one being deleted).
  others: { id: string; name: string }[];
  // Deletes; attached says whether anything besides the department was affected.
  onDelete: (choices: DepartmentChoices, attached: boolean) => Promise<void>;
  onClose: () => void;
}

// Shows everything tied to the department and what will happen to it, then deletes on "Confirm delete".
export default function DeleteDepartmentDialog(props: DeleteDepartmentDialogProps) {
  const state = useLoad(
    "removal-department|" + props.departmentId,
    function () {
      return loadDepartmentAttachments(props.departmentId);
    },
    "Couldn't check what is attached to this department."
  );
  const [destination, setDestination] = useState("");
  const [openTasks, setOpenTasks] = useState<"move" | "cancel">("move");
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState("");

  const found = state.data;
  const attached = found !== null && hasAttachments(found);
  const needsDestination =
    found !== null && (found.roles_with_people.length > 0 || (found.open_tasks.length > 0 && openTasks === "move"));

  async function confirmDelete() {
    if (needsDestination && !destination) {
      setError("Choose the department that takes over.");
      return;
    }
    setDeleting(true);
    setError("");
    try {
      await props.onDelete({ move_to_department_id: destination || null, open_tasks: openTasks }, attached);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't delete. Check your connection and try again.");
      setDeleting(false);
    }
  }

  return (
    <Modal title={"Delete " + props.name + "?"} onClose={props.onClose}>
      {state.loading ? <p className="text-sm text-gray-400">Checking what is attached…</p> : null}
      {state.error ? <p className="text-sm text-red-300">{state.error}</p> : null}

      {found && !attached ? (
        <p className="text-sm text-gray-300">Nothing is attached to it. You can undo this while you stay on this page.</p>
      ) : null}

      {found && attached ? (
        <div className="space-y-2">
          <p className="text-sm text-gray-300">These are tied to this department:</p>
          <AttachedList heading="Roles with people: they move to the department you choose" names={found.roles_with_people} />
          <AttachedList heading="Empty roles: deleted" names={found.empty_roles} />
          <AttachedList heading="Open tasks" names={found.open_tasks} />
          {found.open_tasks.length > 0 ? (
            <div className="flex flex-wrap gap-4 px-1 text-sm text-gray-300">
              <label className="flex items-center gap-2">
                <input type="radio" checked={openTasks === "move"} onChange={function () { setOpenTasks("move"); }} />
                Move these tasks
              </label>
              <label className="flex items-center gap-2">
                <input type="radio" checked={openTasks === "cancel"} onChange={function () { setOpenTasks("cancel"); }} />
                Cancel them
              </label>
            </div>
          ) : null}
          <AttachedList heading="KPIs: deleted (past scores are kept)" names={found.kpis} />
          <AttachedList heading="Workflow templates: archived" names={found.workflow_templates} />
          <AttachedList heading="Running cases: cancelled, with their open tasks" names={found.running_cases} />
          {found.pending_recommendations > 0 ? (
            <p className="text-xs text-gray-400">Recommendations waiting for review that will be dismissed: {found.pending_recommendations}</p>
          ) : null}

          {needsDestination ? (
            <label className="block text-sm text-gray-300">
              Department that takes over
              <select
                value={destination}
                onChange={function (e) { setDestination(e.target.value); }}
                className="mt-1 w-full rounded-lg border border-white/10 bg-[#05070f] px-3 py-2 text-sm text-white outline-none focus:border-indigo-500"
              >
                <option value="">Choose a department…</option>
                {props.others.map(function (d) {
                  return (
                    <option key={d.id} value={d.id}>
                      {d.name}
                    </option>
                  );
                })}
              </select>
              {props.others.length === 0 ? <span className="mt-1 block text-xs text-amber-300">Add another department first.</span> : null}
            </label>
          ) : null}

          <p className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
            Affected people are notified. Undo brings back only the department: moved people and tasks stay moved, and
            cancelled tasks and cases cannot be reopened.
          </p>
        </div>
      ) : null}

      {error ? <p className="mt-3 text-sm text-red-300">{error}</p> : null}
      <div className="mt-5 flex justify-end gap-3">
        <button type="button" onClick={props.onClose} className="rounded-lg border border-white/15 px-4 py-2 text-sm text-gray-300 hover:bg-white/5">
          Cancel
        </button>
        <button type="button" disabled={deleting || found === null} onClick={confirmDelete} className="rounded-lg bg-red-500 px-5 py-2 text-sm font-semibold text-white hover:bg-red-600 disabled:opacity-60">
          {deleting ? "Deleting…" : "Confirm delete"}
        </button>
      </div>
    </Modal>
  );
}
