import type {
  AvailabilitySlot,
  Commitment,
  CommitmentCreateInput,
  CommitmentEvent,
  CommitmentStatus,
  DailyStatusOutput,
  RescheduleProposal,
} from "../types/api";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const errBody = await response.json();
      if (errBody?.error?.message) {
        message = `${errBody.error.code}: ${errBody.error.message}`;
      } else if (typeof errBody?.detail === "string") {
        message = errBody.detail;
      }
    } catch {
      // keep fallback message
    }
    throw new Error(message);
  }

  return (await response.json()) as T;
}

export const api = {
  health: () => request<{ status: string; environment: string; database: string }>("/api/health"),

  listCommitments: () => request<Commitment[]>("/api/commitments"),

  createCommitment: (payload: CommitmentCreateInput) =>
    request<Commitment>("/api/commitments", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateCommitment: (commitmentId: string, payload: Partial<CommitmentCreateInput>) =>
    request<Commitment>(`/api/commitments/${commitmentId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  startCommitment: (commitmentId: string) =>
    request<Commitment>(`/api/commitments/${commitmentId}/start`, {
      method: "POST",
    }),

  completeCommitment: (commitmentId: string, actualMinutes?: number, note?: string) =>
    request<Commitment>(`/api/commitments/${commitmentId}/complete`, {
      method: "POST",
      body: JSON.stringify({
        actual_minutes: actualMinutes ?? null,
        note: note ?? null,
      }),
    }),

  cancelCommitment: (commitmentId: string, reason: string) =>
    request<Commitment>(`/api/commitments/${commitmentId}/cancel`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),

  getDailyStatus: () => request<DailyStatusOutput>("/api/daily-status"),

  recordOutcome: (
    commitmentId: string,
    outcome: Extract<CommitmentStatus, "IN_PROGRESS" | "COMPLETED" | "MISSED">,
    actualMinutes?: number,
    notes?: string
  ) =>
    request<Commitment>(`/api/commitments/${commitmentId}/outcome`, {
      method: "POST",
      body: JSON.stringify({
        outcome,
        actual_minutes: actualMinutes ?? null,
        notes: notes ?? null,
      }),
    }),

  getHistory: (commitmentId: string) =>
    request<CommitmentEvent[]>(`/api/commitments/${commitmentId}/history`),

  listAvailability: () => request<AvailabilitySlot[]>("/api/availability"),

  createAvailabilityLocal: (date: string, startTime: string, endTime: string) =>
    request<AvailabilitySlot>("/api/availability", {
      method: "POST",
      body: JSON.stringify({
        date,
        start_time: startTime,
        end_time: endTime,
      }),
    }),

  listProposals: () => request<RescheduleProposal[]>("/api/proposals"),

  createProposal: (
    commitmentId: string,
    proposedStart: string,
    proposedEnd: string,
    reason: string
  ) =>
    request<RescheduleProposal>("/api/proposals", {
      method: "POST",
      body: JSON.stringify({
        commitment_id: commitmentId,
        proposed_start: proposedStart,
        proposed_end: proposedEnd,
        reason,
      }),
    }),

  approveProposal: (proposalId: string, acknowledgeWarnings: boolean) =>
    request<RescheduleProposal>(`/api/proposals/${proposalId}/approve`, {
      method: "POST",
      body: JSON.stringify({ acknowledge_warnings: acknowledgeWarnings }),
    }),

  rejectProposal: (proposalId: string, reason?: string) =>
    request<RescheduleProposal>(`/api/proposals/${proposalId}/reject`, {
      method: "POST",
      body: JSON.stringify({ reason: reason ?? null }),
    }),
};

export function formatLocalDateTime(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}
