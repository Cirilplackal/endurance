// ApprovalBar: the plan summary with Reject and Approve plan. Reject asks for confirmation and a note.
"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { useState } from "react";

import { Button } from "@/components/ui/button";

/** Longest decision note the backend accepts, in characters. */
const MAX_NOTE_CHARS = 2000;

/**
 * The bar at the foot of an open mission awaiting approval. "Approve plan" is the one primary
 * button on the screen; it is disabled, with the reason beside it, when `blockedReason` is set.
 * Rejecting opens a dialog; focus returns to "Reject" when it closes.
 */
export function ApprovalBar({
  summary,
  blockedReason,
  busy,
  onApprove,
  onReject,
}: {
  summary: string;
  blockedReason: string | null;
  busy: boolean;
  onApprove: () => void;
  onReject: (note: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");

  function confirmReject() {
    onReject(note.trim());
    setOpen(false);
    setNote("");
  }

  return (
    <div
      role="region"
      aria-label="Approval"
      className="flex items-center gap-3 border-t border-line bg-panel px-3 py-2"
    >
      <span aria-hidden className="size-1.5 shrink-0 bg-signal-select" />
      <div className="min-w-0 flex-1">
        <p className="truncate text-ink-1">{summary}</p>
        {blockedReason && <p className="text-[11px] leading-4 text-signal-alert">{blockedReason}</p>}
      </div>

      <Dialog.Root
        open={open}
        onOpenChange={(next) => {
          setOpen(next);
          if (!next) setNote("");
        }}
      >
        <Dialog.Trigger asChild>
          <Button disabled={busy}>Reject</Button>
        </Dialog.Trigger>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-40 bg-canvas/80" />
          <Dialog.Content className="fixed top-1/2 left-1/2 z-50 w-[420px] max-w-[calc(100vw-32px)] -translate-x-1/2 -translate-y-1/2 rounded-window border border-line bg-overlay p-4 outline-none">
            <Dialog.Title className="text-[15px] leading-[22px] font-semibold text-ink-1">
              Reject this plan?
            </Dialog.Title>
            <Dialog.Description className="mt-1 text-ink-2">
              The mission ends as rejected and nothing is executed. This cannot be undone.
            </Dialog.Description>
            <label htmlFor="reject-note" className="mt-3 block text-[11px] leading-4 text-ink-2">
              Note (optional)
            </label>
            <textarea
              id="reject-note"
              value={note}
              onChange={(event) => setNote(event.target.value)}
              maxLength={MAX_NOTE_CHARS}
              rows={3}
              className="mt-1.5 w-full resize-none rounded-control border border-line-strong bg-raised px-2 py-1.5 text-ink-1 outline-none focus-visible:ring-1 focus-visible:ring-signal-select"
            />
            <div className="mt-3 flex justify-end gap-2">
              <Dialog.Close asChild>
                <Button variant="ghost">Cancel</Button>
              </Dialog.Close>
              <Button variant="danger" onClick={confirmReject}>
                Reject mission
              </Button>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      <Button variant="primary" disabled={busy || blockedReason !== null} onClick={onApprove}>
        Approve plan
      </Button>
    </div>
  );
}
