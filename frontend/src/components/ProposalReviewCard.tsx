import { useState } from "react";
import { AlertTriangle, CheckCircle2, ShieldAlert, XCircle } from "lucide-react";
import { formatLocalDateTime } from "../lib/api";
import type { Commitment, RescheduleProposal } from "../types/api";
import { StatusBadge } from "./StatusBadge";

interface ProposalReviewCardProps {
  proposal: RescheduleProposal;
  commitment?: Commitment;
  busy: boolean;
  onApprove: (proposalId: string, acknowledgeWarnings: boolean) => Promise<void>;
  onReject: (proposalId: string, reason?: string) => Promise<void>;
}

export function ProposalReviewCard({
  proposal,
  commitment,
  busy,
  onApprove,
  onReject,
}: ProposalReviewCardProps) {
  const [ackWarnings, setAckWarnings] = useState(false);

  const evalResult = proposal.evaluation_result ?? {};
  const conflicts = evalResult.conflicts ?? [];
  const warnings = evalResult.warnings ?? [];
  const isPending = proposal.approval_status === "PENDING";
  const hardBlocked = proposal.feasibility_status !== "FEASIBLE";
  const needsWarningAck = warnings.length > 0;
  const approveDisabled = busy || !isPending || hardBlocked || (needsWarningAck && !ackWarnings);

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-xs">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-base font-semibold text-slate-900">
              {commitment ? `${commitment.title} (${commitment.subject})` : "Commitment Reschedule"}
            </h3>
            <StatusBadge value={proposal.feasibility_status} />
            <StatusBadge value={proposal.approval_status} />
          </div>
          <p className="mt-1 text-sm text-slate-600">
            Reason: <span className="font-medium text-slate-800">{proposal.reason}</span>
          </p>
        </div>
        <span className="text-xs text-slate-500">
          Evaluated at commitment v{proposal.original_version}
        </span>
      </div>

      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
          <div className="text-xs font-medium uppercase tracking-wide text-slate-500">
            Original Schedule
          </div>
          <div className="mt-1 text-sm font-medium text-slate-800">
            {proposal.original_start && proposal.original_end
              ? `${formatLocalDateTime(proposal.original_start)} — ${formatLocalDateTime(proposal.original_end)}`
              : commitment
                ? `${formatLocalDateTime(commitment.scheduled_start)} — ${formatLocalDateTime(commitment.scheduled_end)}`
                : "Original time unavailable"}
          </div>
          {commitment && (
            <div className="mt-1 text-xs text-slate-500">
              Current status: {commitment.status} (v{commitment.version})
            </div>
          )}
        </div>

        <div className="rounded-md border border-indigo-200 bg-indigo-50/40 p-3">
          <div className="text-xs font-medium uppercase tracking-wide text-indigo-700">
            Proposed Schedule
          </div>
          <div className="mt-1 text-sm font-medium text-slate-900">
            {formatLocalDateTime(proposal.proposed_start)} —{" "}
            {formatLocalDateTime(proposal.proposed_end)}
          </div>
          <div className="mt-1 text-xs text-slate-600">
            Expires {formatLocalDateTime(proposal.expires_at)}
          </div>
        </div>
      </div>

      <div className="mt-4 grid grid-cols-3 gap-3 rounded-md border border-slate-200 bg-slate-50 p-3 text-center">
        <div>
          <div className="text-xs text-slate-500">Remaining Workload</div>
          <div className="text-sm font-semibold text-slate-900">
            {evalResult.remaining_workload_minutes ?? "—"} min
          </div>
        </div>
        <div>
          <div className="text-xs text-slate-500">Available Capacity</div>
          <div className="text-sm font-semibold text-slate-900">
            {evalResult.available_capacity_minutes ?? "—"} min
          </div>
        </div>
        <div>
          <div className="text-xs text-slate-500">Workload Slack</div>
          <div
            className={`text-sm font-semibold ${
              (evalResult.workload_slack_minutes ?? 0) < 0 ? "text-amber-700" : "text-emerald-700"
            }`}
          >
            {evalResult.workload_slack_minutes ?? "—"} min
          </div>
        </div>
      </div>

      {evalResult.explanation && (
        <p className="mt-3 text-sm text-slate-700">{evalResult.explanation}</p>
      )}

      {conflicts.length > 0 && (
        <div className="mt-3 rounded-md border border-rose-200 bg-rose-50 p-3">
          <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-rose-800">
            <ShieldAlert className="h-4 w-4" />
            Hard Conflicts (Approval Disabled)
          </div>
          <ul className="mt-1.5 list-disc space-y-1 pl-5 text-sm text-rose-800">
            {conflicts.map((c, idx) => (
              <li key={`${c.code}-${idx}`}>{c.message}</li>
            ))}
          </ul>
        </div>
      )}

      {warnings.length > 0 && (
        <div className="mt-3 rounded-md border border-amber-200 bg-amber-50 p-3">
          <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-amber-800">
            <AlertTriangle className="h-4 w-4" />
            Capacity Warnings
          </div>
          <ul className="mt-1.5 list-disc space-y-1 pl-5 text-sm text-amber-900">
            {warnings.map((w, idx) => (
              <li key={`${w.code}-${idx}`}>{w.message}</li>
            ))}
          </ul>
          {isPending && !hardBlocked && (
            <label className="mt-3 flex cursor-pointer items-center gap-2 text-sm font-medium text-amber-950">
              <input
                type="checkbox"
                checked={ackWarnings}
                onChange={(e) => setAckWarnings(e.target.checked)}
                className="h-4 w-4 rounded border-amber-400 text-indigo-600 focus:ring-indigo-500"
              />
              I acknowledge the capacity warning and want to override.
            </label>
          )}
        </div>
      )}

      {isPending && (
        <div className="mt-4 flex flex-wrap items-center justify-end gap-2 border-t border-slate-100 pt-4">
          <button
            type="button"
            disabled={busy}
            onClick={() => onReject(proposal.id, "Rejected by student on dashboard")}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <XCircle className="h-4 w-4" />
            Reject
          </button>
          <button
            type="button"
            disabled={approveDisabled}
            onClick={() => onApprove(proposal.id, ackWarnings)}
            className="inline-flex items-center gap-1.5 rounded-md bg-indigo-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300"
          >
            <CheckCircle2 className="h-4 w-4" />
            Approve Reschedule
          </button>
        </div>
      )}
    </div>
  );
}
