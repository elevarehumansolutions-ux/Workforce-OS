"use client";

import { useState } from "react";
import Modal from "@/components/Modal";
import AttachedList from "@/components/AttachedList";
import { ApiError } from "@/lib/api";
import { useLoad } from "@/lib/useLoad";
import { loadRoleAttachments, removeRoleAndAttached } from "@/lib/removal";

interface DeleteRoleDialogProps {
  positionId: string;
  title: string;
  // The roles people could move to (never the one being deleted), already labelled with their department.
  others: { id: string; label: string }[];
  // Called after the role was deleted.
  onDeleted: () => void;
  onClose: () => void;
}

// Shows who holds the role and what reports to it, then deletes on "Confirm delete".
export default function DeleteRoleDialog(props: DeleteRoleDialogProps) {
  const state = useLoad(
    "removal-role|" + props.positionId,
    function () {
      return loadRoleAttachments(props.positionId);
    },
    "Couldn't check what is attached to this role."
  );
  const [destination, setDestination] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState("");

  const found = state.data;
  const needsDestination = found !== null && found.people.length > 0;

  async function confirmDelete() {
    if (needsDestination && !destination) {
      setError("Choose the role these people move to.");
      return;
    }
    setDeleting(true);
    setError("");
    try {
      await removeRoleAndAttached(props.positionId, destination || null);
      props.onDeleted();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't delete. Check your connection and try again.");
      setDeleting(false);
    }
  }

  return (
    <Modal title={"Delete the role " + props.title + "?"} onClose={props.onClose}>
      {state.loading ? <p className="text-sm text-gray-400">Checking what is attached…</p> : null}
      {state.error ? <p className="text-sm text-red-300">{state.error}</p> : null}

      {found ? (
        <div className="space-y-2">
          <AttachedList heading="People in this role: they move to the role you choose" names={found.people} />
          <AttachedList heading="Roles reporting to it: they will report to its boss" names={found.roles_reporting_to_it} />
          {found.pending_recommendations > 0 ? (
            <p className="text-xs text-gray-400">Recommendations waiting for review that will be dismissed: {found.pending_recommendations}</p>
          ) : null}
          {needsDestination ? (
            <label className="block text-sm text-gray-300">
              Role they move to
              <select
                value={destination}
                onChange={function (e) { setDestination(e.target.value); }}
                className="mt-1 w-full rounded-lg border border-white/10 bg-[#05070f] px-3 py-2 text-sm text-white outline-none focus:border-indigo-500"
              >
                <option value="">Choose a role…</option>
                {props.others.map(function (role) {
                  return (
                    <option key={role.id} value={role.id}>
                      {role.label}
                    </option>
                  );
                })}
              </select>
              {props.others.length === 0 ? <span className="mt-1 block text-xs text-amber-300">Add another role first.</span> : null}
            </label>
          ) : null}
          <p className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
            A deleted role cannot be brought back. Moved people are notified.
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
