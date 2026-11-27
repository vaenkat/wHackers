import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  CalendarClock,
  CheckCircle2,
  History,
  LayoutDashboard,
  ListChecks,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { HistoryTimeline } from "./components/HistoryTimeline";
import { ProposalReviewCard } from "./components/ProposalReviewCard";
import { StatusBadge } from "./components/StatusBadge";
import { api, formatLocalDateTime } from "./lib/api";
import type {
  AvailabilitySlot,
  Commitment,
  CommitmentEvent,
  CommitmentPriority,
  CommitmentStatus,
  DailyStatusOutput,
  RescheduleProposal,
} from "./types/api";

type Tab = "overview" | "commitments" | "availability" | "proposals" | "history";

export function App() {
  const [activeTab, setActiveTab] = useState<Tab>("overview");
  const [commitments, setCommitments] = useState<Commitment[]>([]);
  const [availability, setAvailability] = useState<AvailabilitySlot[]>([]);
  const [proposals, setProposals] = useState<RescheduleProposal[]>([]);
  const [dailyStatus, setDailyStatus] = useState<DailyStatusOutput | null>(null);
  const [selectedCommitmentId, setSelectedCommitmentId] = useState<string>("");
  const [historyEvents, setHistoryEvents] = useState<CommitmentEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  // Commitment form state
  const [title, setTitle] = useState("");
  const [subject, setSubject] = useState("");
  const [scheduledStart, setScheduledStart] = useState("");
  const [scheduledEnd, setScheduledEnd] = useState("");
  const [deadline, setDeadline] = useState("");
  const [estimatedMinutes, setEstimatedMinutes] = useState(120);
  const [priority, setPriority] = useState<CommitmentPriority>("MEDIUM");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editSubject, setEditSubject] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [editPriority, setEditPriority] = useState<CommitmentPriority>("MEDIUM");
  const [editMinutes, setEditMinutes] = useState(120);
  const [editDeadline, setEditDeadline] = useState("");

  // Availability form state
  const [availDate, setAvailDate] = useState("");
  const [availStart, setAvailStart] = useState("17:00:00");
  const [availEnd, setAvailEnd] = useState("22:00:00");

  // Manual proposal form state (so dashboard can also test proposals directly)
  const [propCommitmentId, setPropCommitmentId] = useState("");
  const [propStart, setPropStart] = useState("");
  const [propEnd, setPropEnd] = useState("");
  const [propReason, setPropReason] = useState("");

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [cList, aList, pList, dStatus] = await Promise.all([
        api.listCommitments(),
        api.listAvailability(),
        api.listProposals(),
        api.getDailyStatus(),
      ]);
      setCommitments(cList);
      setAvailability(aList);
      setProposals(pList);
      setDailyStatus(dStatus);
      if (cList.length > 0 && !selectedCommitmentId) {
        setSelectedCommitmentId(cList[0].id);
      }
      if (cList.length > 0 && !propCommitmentId) {
        setPropCommitmentId(cList[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard data.");
    } finally {
      setLoading(false);
    }
  }, [propCommitmentId, selectedCommitmentId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (!selectedCommitmentId) {
      setHistoryEvents([]);
      return;
    }
    let cancelled = false;
    setHistoryLoading(true);
    api
      .getHistory(selectedCommitmentId)
      .then((events) => {
        if (!cancelled) setHistoryEvents(events);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load history.");
        }
      })
      .finally(() => {
        if (!cancelled) setHistoryLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedCommitmentId, proposals, commitments]);

  const commitmentById = useMemo(
    () => new Map(commitments.map((c) => [c.id, c])),
    [commitments]
  );

  const todayCommitments = useMemo(() => {
    const todayStr = new Date().toDateString();
    return commitments.filter((c) => new Date(c.scheduled_start).toDateString() === todayStr);
  }, [commitments]);

  const pendingProposals = useMemo(
    () => proposals.filter((p) => p.approval_status === "PENDING"),
    [proposals]
  );

  const activeRemainingMinutes = useMemo(
    () =>
      commitments
        .filter((c) => c.status === "PLANNED" || c.status === "IN_PROGRESS")
        .reduce((sum, c) => sum + Math.max(0, c.estimated_minutes - (c.actual_minutes ?? 0)), 0),
    [commitments]
  );

  const completedCount = useMemo(
    () => commitments.filter((c) => c.status === "COMPLETED").length,
    [commitments]
  );
  const missedCount = useMemo(
    () => commitments.filter((c) => c.status === "MISSED").length,
    [commitments]
  );

  async function handleCreateCommitment(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setStatusMessage(null);
    try {
      const created = await api.createCommitment({
        title,
        subject,
        scheduled_start: new Date(scheduledStart).toISOString(),
        scheduled_end: new Date(scheduledEnd).toISOString(),
        deadline: new Date(deadline).toISOString(),
        estimated_minutes: Number(estimatedMinutes),
        priority,
      });
      setTitle("");
      setSubject("");
      setStatusMessage(`Created commitment "${created.title}".`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create commitment.");
    } finally {
      setBusy(false);
    }
  }

  async function handleOutcome(
    commitmentId: string,
    outcome: Extract<CommitmentStatus, "IN_PROGRESS" | "COMPLETED" | "MISSED">
  ) {
    setBusy(true);
    setError(null);
    setStatusMessage(null);
    try {
      const updated = await api.recordOutcome(commitmentId, outcome);
      setStatusMessage(`Marked "${updated.title}" as ${updated.status}.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update commitment.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveEdit(commitmentId: string) {
    setBusy(true);
    setError(null);
    setStatusMessage(null);
    try {
      const updated = await api.updateCommitment(commitmentId, {
        title: editTitle,
        subject: editSubject,
        description: editDescription || null,
        priority: editPriority,
        estimated_minutes: Number(editMinutes),
        deadline: editDeadline ? new Date(editDeadline).toISOString() : undefined,
      });
      setEditingId(null);
      setStatusMessage(`Updated "${updated.title}" (v${updated.version}).`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update commitment.");
    } finally {
      setBusy(false);
    }
  }

  async function handleStart(commitmentId: string) {
    setBusy(true);
    setError(null);
    setStatusMessage(null);
    try {
      const updated = await api.startCommitment(commitmentId);
      setStatusMessage(`Started "${updated.title}" (${updated.status}).`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start commitment.");
    } finally {
      setBusy(false);
    }
  }

  async function handleComplete(commitment: Commitment) {
    const rawMins = window.prompt(
      `Optional actual minutes spent on "${commitment.title}" (leave blank to skip):`,
      String(commitment.estimated_minutes)
    );
    if (rawMins === null) return;
    const parsedMins = rawMins.trim() === "" ? undefined : Number(rawMins);
    const note = window.prompt("Optional completion note (leave blank to skip):", "") ?? undefined;

    setBusy(true);
    setError(null);
    setStatusMessage(null);
    try {
      const updated = await api.completeCommitment(
        commitment.id,
        Number.isFinite(parsedMins) ? parsedMins : undefined,
        note?.trim() ? note.trim() : undefined
      );
      setStatusMessage(`Completed "${updated.title}".`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to complete commitment.");
    } finally {
      setBusy(false);
    }
  }

  async function handleCancel(commitment: Commitment) {
    const reason = window.prompt(`Reason for cancelling "${commitment.title}":`);
    if (!reason || !reason.trim()) return;
    setBusy(true);
    setError(null);
    setStatusMessage(null);
    try {
      const updated = await api.cancelCommitment(commitment.id, reason.trim());
      setStatusMessage(`Cancelled "${updated.title}".`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to cancel commitment.");
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateAvailability(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setStatusMessage(null);
    try {
      await api.createAvailabilityLocal(availDate, availStart, availEnd);
      setStatusMessage("Added study availability interval.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add availability.");
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateProposal(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setStatusMessage(null);
    try {
      const p = await api.createProposal(
        propCommitmentId,
        new Date(propStart).toISOString(),
        new Date(propEnd).toISOString(),
        propReason
      );
      setPropReason("");
      setStatusMessage(`Proposal evaluated: ${p.feasibility_status}.`);
      await loadAll();
      setActiveTab("proposals");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create proposal.");
    } finally {
      setBusy(false);
    }
  }

  async function handleApproveProposal(proposalId: string, acknowledgeWarnings: boolean) {
    setBusy(true);
    setError(null);
    setStatusMessage(null);
    try {
      await api.approveProposal(proposalId, acknowledgeWarnings);
      setStatusMessage("Proposal approved and commitment updated.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval blocked by Integrity Gate.");
    } finally {
      setBusy(false);
    }
  }

  async function handleRejectProposal(proposalId: string, reason?: string) {
    setBusy(true);
    setError(null);
    setStatusMessage(null);
    try {
      await api.rejectProposal(proposalId, reason);
      setStatusMessage("Proposal rejected; original commitment unchanged.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reject proposal.");
    } finally {
      setBusy(false);
    }
  }

  const navItems: { id: Tab; label: string; icon: React.ReactNode; badge?: number }[] = [
    { id: "overview", label: "Overview", icon: <LayoutDashboard className="h-4 w-4" /> },
    { id: "commitments", label: "Commitments", icon: <ListChecks className="h-4 w-4" /> },
    { id: "availability", label: "Availability", icon: <CalendarClock className="h-4 w-4" /> },
    {
      id: "proposals",
      label: "Integrity Gate",
      icon: <ShieldCheck className="h-4 w-4" />,
      badge: pendingProposals.length,
    },
    { id: "history", label: "History", icon: <History className="h-4 w-4" /> },
  ];

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-6">
          <div>
            <h1 className="text-lg font-semibold tracking-tight text-slate-900">
              Procrastination Bouncer
            </h1>
            <p className="text-xs text-slate-500">
              Academic Commitment Management · Deterministic Integrity Gate
            </p>
          </div>
          <button
            type="button"
            onClick={() => void loadAll()}
            disabled={loading || busy}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>

        <nav className="mx-auto flex max-w-6xl gap-1 overflow-x-auto px-4 sm:px-6">
          {navItems.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setActiveTab(item.id)}
              className={`inline-flex items-center gap-2 border-b-2 px-3 py-2.5 text-sm font-medium whitespace-nowrap transition-colors ${
                activeTab === item.id
                  ? "border-indigo-600 text-indigo-700"
                  : "border-transparent text-slate-600 hover:text-slate-900"
              }`}
            >
              {item.icon}
              {item.label}
              {item.badge !== undefined && item.badge > 0 && (
                <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-800">
                  {item.badge}
                </span>
              )}
            </button>
          ))}
        </nav>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:px-6">
        {error && (
          <div className="flex items-center gap-2 rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {statusMessage && (
          <div className="flex items-center gap-2 rounded-md border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{statusMessage}</span>
          </div>
        )}

        {loading ? (
          <div className="rounded-lg border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
            Loading academic commitments and proposals...
          </div>
        ) : (
          <>
            {activeTab === "overview" && (
              <div className="space-y-6">
                {dailyStatus && (
                  <div className="rounded-lg border border-indigo-200 bg-indigo-50/60 p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="text-sm font-semibold text-indigo-950">
                        Daily Check-In · {dailyStatus.local_date} ({dailyStatus.timezone})
                      </div>
                      <span className="text-xs font-medium text-indigo-800">
                        {dailyStatus.is_first_check_today ? "First check today" : "Checked in today"}
                      </span>
                    </div>
                    <p className="mt-1 text-sm text-indigo-900">
                      {dailyStatus.reminder_message ?? dailyStatus.workload_summary}
                    </p>
                  </div>
                )}

                <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  <div className="rounded-lg border border-slate-200 bg-white p-4">
                    <div className="text-xs font-medium text-slate-500">Today&apos;s Sessions</div>
                    <div className="mt-1 text-2xl font-semibold text-slate-900">
                      {todayCommitments.length}
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-white p-4">
                    <div className="text-xs font-medium text-slate-500">Pending Proposals</div>
                    <div className="mt-1 text-2xl font-semibold text-amber-700">
                      {pendingProposals.length}
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-white p-4">
                    <div className="text-xs font-medium text-slate-500">Active Workload</div>
                    <div className="mt-1 text-2xl font-semibold text-slate-900">
                      {activeRemainingMinutes} min
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-white p-4">
                    <div className="text-xs font-medium text-slate-500">Completed / Missed</div>
                    <div className="mt-1 text-2xl font-semibold text-slate-900">
                      {completedCount} / <span className="text-rose-700">{missedCount}</span>
                    </div>
                  </div>
                </section>

                <section className="grid gap-6 lg:grid-cols-2">
                  <div className="rounded-lg border border-slate-200 bg-white p-5">
                    <div className="flex items-center justify-between">
                      <h2 className="text-base font-semibold text-slate-900">
                        Upcoming Deadlines & Commitments
                      </h2>
                      <button
                        type="button"
                        onClick={() => setActiveTab("commitments")}
                        className="text-xs font-medium text-indigo-600 hover:underline"
                      >
                        Manage all
                      </button>
                    </div>
                    {commitments.length === 0 ? (
                      <p className="mt-4 text-sm text-slate-500">
                        No commitments yet. Create one in the Commitments tab or via MCP.
                      </p>
                    ) : (
                      <ul className="mt-4 space-y-3">
                        {commitments.slice(0, 5).map((c) => (
                          <li
                            key={c.id}
                            className="flex items-center justify-between gap-3 rounded-md border border-slate-100 bg-slate-50 p-3"
                          >
                            <div>
                              <div className="text-sm font-medium text-slate-900">
                                {c.title} <span className="text-slate-500">· {c.subject}</span>
                              </div>
                              <div className="text-xs text-slate-500">
                                {formatLocalDateTime(c.scheduled_start)} · Due{" "}
                                {formatLocalDateTime(c.deadline)}
                              </div>
                            </div>
                            <StatusBadge value={c.status} />
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>

                  <div className="rounded-lg border border-slate-200 bg-white p-5">
                    <div className="flex items-center justify-between">
                      <h2 className="text-base font-semibold text-slate-900">
                        Pending Integrity Gate Reviews
                      </h2>
                      <button
                        type="button"
                        onClick={() => setActiveTab("proposals")}
                        className="text-xs font-medium text-indigo-600 hover:underline"
                      >
                        Open review queue
                      </button>
                    </div>
                    {pendingProposals.length === 0 ? (
                      <p className="mt-4 text-sm text-slate-500">
                        No pending reschedule proposals awaiting review.
                      </p>
                    ) : (
                      <ul className="mt-4 space-y-3">
                        {pendingProposals.slice(0, 4).map((p) => {
                          const target = commitmentById.get(p.commitment_id);
                          return (
                            <li
                              key={p.id}
                              className="rounded-md border border-slate-200 bg-slate-50 p-3"
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="text-sm font-medium text-slate-900">
                                  {target ? target.title : p.commitment_id}
                                </span>
                                <StatusBadge value={p.feasibility_status} />
                              </div>
                              <p className="mt-1 text-xs text-slate-600">
                                Proposed: {formatLocalDateTime(p.proposed_start)} —{" "}
                                {formatLocalDateTime(p.proposed_end)}
                              </p>
                            </li>
                          );
                        })}
                      </ul>
                    )}
                  </div>
                </section>
              </div>
            )}

            {activeTab === "commitments" && (
              <div className="grid gap-6 lg:grid-cols-3">
                <form
                  onSubmit={handleCreateCommitment}
                  className="space-y-3 rounded-lg border border-slate-200 bg-white p-5"
                >
                  <h2 className="text-base font-semibold text-slate-900">New Commitment</h2>
                  <div>
                    <label className="block text-xs font-medium text-slate-600">Title</label>
                    <input
                      required
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                      placeholder="DSA Graphs Practice"
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-600">Subject</label>
                    <input
                      required
                      value={subject}
                      onChange={(e) => setSubject(e.target.value)}
                      placeholder="DSA"
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-600">
                      Scheduled Start
                    </label>
                    <input
                      required
                      type="datetime-local"
                      value={scheduledStart}
                      onChange={(e) => setScheduledStart(e.target.value)}
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-600">
                      Scheduled End
                    </label>
                    <input
                      required
                      type="datetime-local"
                      value={scheduledEnd}
                      onChange={(e) => setScheduledEnd(e.target.value)}
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-600">Deadline</label>
                    <input
                      required
                      type="datetime-local"
                      value={deadline}
                      onChange={(e) => setDeadline(e.target.value)}
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="block text-xs font-medium text-slate-600">
                        Effort (min)
                      </label>
                      <input
                        required
                        min={1}
                        type="number"
                        value={estimatedMinutes}
                        onChange={(e) => setEstimatedMinutes(Number(e.target.value))}
                        className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-slate-600">Priority</label>
                      <select
                        value={priority}
                        onChange={(e) => setPriority(e.target.value as CommitmentPriority)}
                        className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                      >
                        <option value="LOW">LOW</option>
                        <option value="MEDIUM">MEDIUM</option>
                        <option value="HIGH">HIGH</option>
                        <option value="CRITICAL">CRITICAL</option>
                      </select>
                    </div>
                  </div>
                  <button
                    type="submit"
                    disabled={busy}
                    className="w-full rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
                  >
                    Create Commitment
                  </button>
                </form>

                <div className="space-y-3 lg:col-span-2">
                  {commitments.length === 0 ? (
                    <div className="rounded-lg border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
                      No commitments recorded yet.
                    </div>
                  ) : (
                    commitments.map((c) => (
                      <div
                        key={c.id}
                        className="rounded-lg border border-slate-200 bg-white p-4 shadow-xs"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div>
                            <div className="flex flex-wrap items-center gap-2">
                              <h3 className="text-base font-semibold text-slate-900">{c.title}</h3>
                              <StatusBadge value={c.status} />
                              <span className="text-xs text-slate-500">v{c.version}</span>
                            </div>
                            <p className="mt-1 text-xs text-slate-600">
                              {c.subject} · {c.estimated_minutes} min · Priority {c.priority}
                            </p>
                            <p className="mt-1 text-xs text-slate-500">
                              Session: {formatLocalDateTime(c.scheduled_start)} —{" "}
                              {formatLocalDateTime(c.scheduled_end)} · Deadline:{" "}
                              {formatLocalDateTime(c.deadline)}
                            </p>
                          </div>

                          <div className="flex flex-wrap gap-1.5">
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => void handleStart(c.id)}
                              className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                            >
                              Start
                            </button>
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => void handleComplete(c)}
                              className="rounded border border-emerald-300 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-800 hover:bg-emerald-100"
                            >
                              Complete
                            </button>
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => void handleOutcome(c.id, "MISSED")}
                              className="rounded border border-rose-300 bg-rose-50 px-2.5 py-1 text-xs font-medium text-rose-800 hover:bg-rose-100"
                            >
                              Mark Missed
                            </button>
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => void handleCancel(c)}
                              className="rounded border border-neutral-300 bg-neutral-50 px-2.5 py-1 text-xs font-medium text-neutral-700 hover:bg-neutral-100"
                            >
                              Cancel
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setEditingId(editingId === c.id ? null : c.id);
                                setEditTitle(c.title);
                                setEditSubject(c.subject);
                                setEditDescription(c.description ?? "");
                                setEditPriority(c.priority);
                                setEditMinutes(c.estimated_minutes);
                                setEditDeadline(c.deadline.slice(0, 16));
                              }}
                              className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setSelectedCommitmentId(c.id);
                                setActiveTab("history");
                              }}
                              className="rounded border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                            >
                              History
                            </button>
                          </div>
                        </div>
                        {editingId === c.id && (
                          <div className="mt-3 space-y-2 border-t border-slate-100 pt-3">
                            <div className="grid gap-2 sm:grid-cols-3">
                              <input
                                value={editTitle}
                                onChange={(e) => setEditTitle(e.target.value)}
                                placeholder="Title"
                                className="rounded border border-slate-300 px-2.5 py-1 text-xs"
                              />
                              <input
                                value={editSubject}
                                onChange={(e) => setEditSubject(e.target.value)}
                                placeholder="Subject"
                                className="rounded border border-slate-300 px-2.5 py-1 text-xs"
                              />
                              <select
                                value={editPriority}
                                onChange={(e) => setEditPriority(e.target.value as CommitmentPriority)}
                                className="rounded border border-slate-300 px-2.5 py-1 text-xs"
                              >
                                <option value="LOW">LOW</option>
                                <option value="MEDIUM">MEDIUM</option>
                                <option value="HIGH">HIGH</option>
                                <option value="CRITICAL">CRITICAL</option>
                              </select>
                            </div>
                            <div className="grid gap-2 sm:grid-cols-3">
                              <input
                                value={editDescription}
                                onChange={(e) => setEditDescription(e.target.value)}
                                placeholder="Description (optional)"
                                className="rounded border border-slate-300 px-2.5 py-1 text-xs"
                              />
                              <input
                                type="number"
                                min={1}
                                value={editMinutes}
                                onChange={(e) => setEditMinutes(Number(e.target.value))}
                                className="rounded border border-slate-300 px-2.5 py-1 text-xs"
                              />
                              <input
                                type="datetime-local"
                                value={editDeadline}
                                onChange={(e) => setEditDeadline(e.target.value)}
                                className="rounded border border-slate-300 px-2.5 py-1 text-xs"
                              />
                            </div>
                            <div className="flex items-center justify-between gap-2">
                              <span className="text-[11px] text-slate-500">
                                Note: Scheduled start/end changes require the Integrity Gate (Propose Reschedule).
                              </span>
                              <div className="flex gap-1.5">
                                <button
                                  type="button"
                                  disabled={busy}
                                  onClick={() => void handleSaveEdit(c.id)}
                                  className="rounded bg-indigo-600 px-3 py-1 text-xs font-medium text-white hover:bg-indigo-700"
                                >
                                  Save
                                </button>
                                <button
                                  type="button"
                                  onClick={() => setEditingId(null)}
                                  className="rounded border border-slate-300 px-2.5 py-1 text-xs text-slate-600"
                                >
                                  Cancel
                                </button>
                              </div>
                            </div>
                          </div>
                        )}
                      </div>
                    ))
                  )}
                </div>
              </div>
            )}

            {activeTab === "availability" && (
              <div className="grid gap-6 lg:grid-cols-3">
                <form
                  onSubmit={handleCreateAvailability}
                  className="space-y-3 rounded-lg border border-slate-200 bg-white p-5"
                >
                  <h2 className="text-base font-semibold text-slate-900">
                    Add Study Availability
                  </h2>
                  <div>
                    <label className="block text-xs font-medium text-slate-600">Date</label>
                    <input
                      required
                      type="date"
                      value={availDate}
                      onChange={(e) => setAvailDate(e.target.value)}
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-600">Start Time</label>
                    <input
                      required
                      type="time"
                      step={1}
                      value={availStart}
                      onChange={(e) => setAvailStart(e.target.value)}
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-600">End Time</label>
                    <input
                      required
                      type="time"
                      step={1}
                      value={availEnd}
                      onChange={(e) => setAvailEnd(e.target.value)}
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={busy}
                    className="w-full rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
                  >
                    Save Availability
                  </button>
                </form>

                <div className="rounded-lg border border-slate-200 bg-white p-5 lg:col-span-2">
                  <h2 className="text-base font-semibold text-slate-900">
                    Declared Availability Windows
                  </h2>
                  {availability.length === 0 ? (
                    <p className="mt-4 text-sm text-slate-500">
                      No study availability intervals configured yet.
                    </p>
                  ) : (
                    <ul className="mt-4 space-y-2">
                      {availability.map((slot) => (
                        <li
                          key={slot.id}
                          className="flex items-center justify-between rounded-md border border-slate-100 bg-slate-50 px-3 py-2 text-sm"
                        >
                          <span className="font-medium text-slate-800">
                            {formatLocalDateTime(slot.available_start)} —{" "}
                            {formatLocalDateTime(slot.available_end)}
                          </span>
                          <span className="text-xs text-slate-500">UTC stored</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            )}

            {activeTab === "proposals" && (
              <div className="grid gap-6 lg:grid-cols-3">
                <form
                  onSubmit={handleCreateProposal}
                  className="h-fit space-y-3 rounded-lg border border-slate-200 bg-white p-5"
                >
                  <h2 className="text-base font-semibold text-slate-900">
                    Propose Reschedule
                  </h2>
                  <p className="text-xs text-slate-500">
                    AI clients propose via MCP; you can also submit a proposal here for deterministic
                    Integrity Gate evaluation.
                  </p>
                  <div>
                    <label className="block text-xs font-medium text-slate-600">Commitment</label>
                    <select
                      required
                      value={propCommitmentId}
                      onChange={(e) => setPropCommitmentId(e.target.value)}
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                    >
                      {commitments.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.title} ({c.status})
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-600">
                      Proposed Start
                    </label>
                    <input
                      required
                      type="datetime-local"
                      value={propStart}
                      onChange={(e) => setPropStart(e.target.value)}
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-600">Proposed End</label>
                    <input
                      required
                      type="datetime-local"
                      value={propEnd}
                      onChange={(e) => setPropEnd(e.target.value)}
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-600">Reason</label>
                    <input
                      required
                      value={propReason}
                      onChange={(e) => setPropReason(e.target.value)}
                      placeholder="Missed Monday session"
                      className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={busy || commitments.length === 0}
                    className="w-full rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
                  >
                    Evaluate Proposal
                  </button>
                </form>

                <div className="space-y-4 lg:col-span-2">
                  {proposals.length === 0 ? (
                    <div className="rounded-lg border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
                      No reschedule proposals yet. Ask your MCP AI client to propose a reschedule.
                    </div>
                  ) : (
                    proposals.map((proposal) => (
                      <ProposalReviewCard
                        key={proposal.id}
                        proposal={proposal}
                        commitment={commitmentById.get(proposal.commitment_id)}
                        busy={busy}
                        onApprove={handleApproveProposal}
                        onReject={handleRejectProposal}
                      />
                    ))
                  )}
                </div>
              </div>
            )}

            {activeTab === "history" && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white p-4">
                  <div>
                    <h2 className="text-base font-semibold text-slate-900">
                      Append-Only Commitment History
                    </h2>
                    <p className="text-xs text-slate-500">
                      Original commitments and all reschedule evaluations remain preserved.
                    </p>
                  </div>
                  <select
                    value={selectedCommitmentId}
                    onChange={(e) => setSelectedCommitmentId(e.target.value)}
                    className="rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                  >
                    {commitments.length === 0 && <option value="">No commitments</option>}
                    {commitments.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.title} ({c.subject}) — {c.status}
                      </option>
                    ))}
                  </select>
                </div>

                <HistoryTimeline events={historyEvents} loading={historyLoading} />
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}

export default App;
