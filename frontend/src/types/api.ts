export type CommitmentPriority = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";

export type CommitmentStatus =
  | "PLANNED"
  | "IN_PROGRESS"
  | "COMPLETED"
  | "MISSED"
  | "CANCELLED";

export type FeasibilityStatus = "FEASIBLE" | "INFEASIBLE" | "INSUFFICIENT_DATA";

export type ApprovalStatus = "PENDING" | "APPROVED" | "REJECTED" | "EXPIRED";

export type EventType =
  | "COMMITMENT_CREATED"
  | "COMMITMENT_UPDATED"
  | "SESSION_STARTED"
  | "PROGRESS_RECORDED"
  | "COMMITMENT_COMPLETED"
  | "COMMITMENT_MISSED"
  | "COMMITMENT_CANCELLED"
  | "RESCHEDULE_PROPOSED"
  | "RESCHEDULE_EVALUATED"
  | "RESCHEDULE_APPROVED"
  | "RESCHEDULE_REJECTED";

export type EventActor = "USER" | "AI_CLIENT" | "SYSTEM";

export interface Commitment {
  id: string;
  user_id: string;
  title: string;
  subject: string;
  description: string | null;
  scheduled_start: string;
  scheduled_end: string;
  deadline: string;
  estimated_minutes: number;
  actual_minutes: number | null;
  priority: CommitmentPriority;
  status: CommitmentStatus;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface CommitmentCreateInput {
  title: string;
  subject: string;
  description?: string | null;
  scheduled_start: string;
  scheduled_end: string;
  estimated_minutes: number;
  deadline: string;
  priority: CommitmentPriority;
}

export interface AvailabilitySlot {
  id: string;
  user_id: string;
  available_start: string;
  available_end: string;
  created_at: string;
}

export interface FeasibilityConflict {
  code: string;
  message: string;
  conflicting_commitment_id?: string | null;
  conflicting_title?: string | null;
}

export interface FeasibilityWarning {
  code: string;
  message: string;
}

export interface EvaluationResult {
  is_feasible?: boolean;
  status?: FeasibilityStatus;
  conflicts?: FeasibilityConflict[];
  warnings?: FeasibilityWarning[];
  remaining_workload_minutes?: number;
  available_capacity_minutes?: number;
  workload_slack_minutes?: number;
  explanation?: string;
}

export interface RescheduleProposal {
  id: string;
  commitment_id: string;
  user_id: string;
  original_version: number;
  original_start: string | null;
  original_end: string | null;
  proposed_start: string;
  proposed_end: string;
  reason: string;
  feasibility_status: FeasibilityStatus;
  approval_status: ApprovalStatus;
  evaluation_result: EvaluationResult;
  created_at: string;
  updated_at: string;
  expires_at: string;
}

export interface CommitmentEvent {
  id: string;
  commitment_id: string;
  user_id: string;
  event_type: EventType;
  actor: EventActor;
  event_data: Record<string, unknown>;
  created_at: string;
}

export interface DailyStatusCounts {
  planned: number;
  in_progress: number;
  completed: number;
  missed: number;
  cancelled: number;
  due_today: number;
  overdue_unfinished: number;
}

export interface DailyStatusOutput {
  local_date: string;
  timezone: string;
  is_first_check_today: boolean;
  reminder_message: string | null;
  scheduled_today: Commitment[];
  due_today: Commitment[];
  overdue_unfinished: Commitment[];
  counts: DailyStatusCounts;
  workload_summary: string;
}
