import { useState } from "react";
import { ApiError } from "@/lib/api";

// One thing the person did on the page, with how to take it back and how to do it again.
export interface Change {
  // Reads after "Undo:" or "Redo:", for example "delete Sales".
  label: string;
  undo: () => Promise<unknown>;
  redo: () => Promise<unknown>;
}

// Remembers what was done while the page is open. Leaving or reloading the page forgets it.
// afterChange reloads what is on screen.
export function useUndoHistory(afterChange: () => Promise<void>) {
  // The newest change is last in each list.
  const [done, setDone] = useState<Change[]>([]);
  const [undone, setUndone] = useState<Change[]>([]);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");

  // Call after a change succeeded. A new change means there is nothing left to redo.
  function record(change: Change) {
    setDone(done.concat([change]));
    setUndone([]);
    setError("");
  }

  async function step(direction: "undo" | "redo") {
    const from = direction === "undo" ? done : undone;
    const change = from[from.length - 1];
    if (!change) return;
    const rest = from.slice(0, -1);
    setWorking(true);
    setError("");
    try {
      if (direction === "undo") {
        await change.undo();
        setDone(rest);
        setUndone(undone.concat([change]));
      } else {
        await change.redo();
        setUndone(rest);
        setDone(done.concat([change]));
      }
    } catch (err) {
      const reason = err instanceof ApiError ? err.message : "Check your connection and try again.";
      setError("Couldn't " + direction + " \"" + change.label + "\". " + reason);
      // The server said no (something else has changed since), so this step is dropped; otherwise it would
      // block every older one. After a connection problem it stays, to be tried again.
      if (err instanceof ApiError && (err.status === 409 || err.status === 404)) {
        if (direction === "undo") setDone(rest);
        else setUndone(rest);
      }
    }
    await afterChange();
    setWorking(false);
  }

  return {
    record: record,
    undo: function () {
      return step("undo");
    },
    redo: function () {
      return step("redo");
    },
    undoLabel: done.length > 0 ? done[done.length - 1].label : "",
    redoLabel: undone.length > 0 ? undone[undone.length - 1].label : "",
    working: working,
    error: error,
  };
}
