import type {
  ApprovalStatus,
  CommitmentStatus,
  FeasibilityStatus,
} from "../types/api";

type BadgeValue = CommitmentStatus | FeasibilityStatus | ApprovalStatus;

const STYLE_MAP: Record<BadgeValue, string> = {
  PLANNED: "bg-slate-100 text-slate-700 border-slate-200",
  IN_PROGRESS: "bg-blue-50 text-blue-700 border-blue-200",
  COMPLETED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  MISSED: "bg-rose-50 text-rose-700 border-rose-200",
  CANCELLED: "bg-neutral-100 text-neutral-500 border-neutral-200",
  FEASIBLE: "bg-emerald-50 text-emerald-700 border-emerald-200",
  INFEASIBLE: "bg-rose-50 text-rose-700 border-rose-200",
  INSUFFICIENT_DATA: "bg-amber-50 text-amber-800 border-amber-200",
  PENDING: "bg-amber-50 text-amber-800 border-amber-200",
  APPROVED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  REJECTED: "bg-slate-100 text-slate-600 border-slate-200",
  EXPIRED: "bg-neutral-100 text-neutral-500 border-neutral-200",
};

export function StatusBadge({ value }: { value: BadgeValue }) {
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${STYLE_MAP[value]}`}
    >
      {value.replace("_", " ")}
    </span>
  );
}
