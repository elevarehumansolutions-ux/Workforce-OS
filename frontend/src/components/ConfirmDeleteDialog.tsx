"use client";

import { useState } from "react";
import Modal from "@/components/Modal";
import AttachedList from "@/components/AttachedList";
import { ApiError } from "@/lib/api";
import { useLoad } from "@/lib/useLoad";
import { loadAttachedGroups, removeAndAttached } from "@/lib/removal";
import type { RemovalKind } from "@/lib/removal";

interface ConfirmDeleteDialogProps {
  kind: RemovalKind;
  id: string;
  // For example: Delete the step "Finance review"?
  title: string;
  onDeleted: () => void;
  onClose: () => void;
}

// Lists what is attached to the thing, then deletes it all on "Confirm delete".
export default function ConfirmDeleteDialog(props: ConfirmDeleteDialogProps) {
  const state = useLoad(
    "removal|" + props.kind + "|" + props.id,
    function () {
      return loadAttachedGroups(props.kind, props.id);
    },
    "Couldn't check what is attached."
  );
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState("");

  const groups = state.data;
  const nothingAttached = groups !== null && groups.every(function (group) { return group.names.length === 0; });

  async function confirmDelete() {
    setDeleting(true);
    setError("");
    try {
      await removeAndAttached(props.kind, props.id);
      props.onDeleted();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't delete. Check your connection and try again.");
      setDeleting(false);
    }
  }

  return (
    <Modal title={props.title} onClose={props.onClose}>
      {state.loading ? <p className="text-sm text-gray-400">Checking what is attached…</p> : null}
      {state.error ? <p className="text-sm text-red-300">{state.error}</p> : null}

      {groups ? (
        <div className="space-y-2">
          {nothingAttached ? <p className="text-sm text-gray-400">Nothing is attached to it.</p> : null}
          {groups.map(function (group) {
            return <AttachedList key={group.heading} heading={group.heading} names={group.names} />;
          })}
          <p className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
            This cannot be undone.
          </p>
        </div>
      ) : null}

      {error ? <p className="mt-3 text-sm text-red-300">{error}</p> : null}
      <div className="mt-5 flex justify-end gap-3">
        <button type="button" onClick={props.onClose} className="rounded-lg border border-white/15 px-4 py-2 text-sm text-gray-300 hover:bg-white/5">
          Cancel
        </button>
        <button type="button" disabled={deleting || groups === null} onClick={confirmDelete} className="rounded-lg bg-red-500 px-5 py-2 text-sm font-semibold text-white hover:bg-red-600 disabled:opacity-60">
          {deleting ? "Deleting…" : "Confirm delete"}
        </button>
      </div>
    </Modal>
  );
}
