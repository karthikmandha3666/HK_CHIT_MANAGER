import React, { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  EmptyState,
  ErrorBanner,
  InfoBanner,
  LoadingState,
  MobilePortalShell,
  StatusBadge,
} from "../components/common/AppUI";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiFormRequest, apiRequest } from "../lib/apiClient";
import { formatDateShort, formatInr } from "../lib/formatters";
import type {
  MemberListOut,
  MemberProfileOut,
  PaymentSubmissionListOut,
  PaymentSubmissionOut,
  SubmittableDueOut,
} from "../types/api";

export function AgentRecordCollectionPage() {
  const [searchParams] = useSearchParams();
  const initialMemberId = searchParams.get("memberId") ?? "";
  const { token, activeOrganisationId } = useAuth();

  const [members, setMembers] = useState<MemberProfileOut[]>([]);
  const [selectedMemberId, setSelectedMemberId] = useState(initialMemberId);
  const [dues, setDues] = useState<SubmittableDueOut[]>([]);
  const [selectedDueId, setSelectedDueId] = useState("");
  const [amountInr, setAmountInr] = useState("");
  const [collectionDate, setCollectionDate] = useState(
    () => new Date().toISOString().split("T")[0],
  );
  const [notes, setNotes] = useState("");
  const [idempotencyKey, setIdempotencyKey] = useState(() =>
    crypto.randomUUID(),
  );

  const [history, setHistory] = useState<PaymentSubmissionOut[]>([]);
  const [ackResult, setAckResult] = useState<PaymentSubmissionOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [duesLoading, setDuesLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );

  const loadMembersAndHistory = useCallback(async () => {
    if (!token || !activeOrganisationId) return;
    setLoading(true);
    setError(null);
    try {
      const opts = { token, companyId: activeOrganisationId };
      const [memRes, histRes] = await Promise.all([
        apiRequest<MemberListOut>("/agent/members?page=1&page_size=100", opts),
        apiRequest<PaymentSubmissionListOut>(
          "/agent/payment-submissions?page=1&page_size=20",
          opts,
        ),
      ]);
      setMembers(memRes.items);
      setHistory(histRes.items);
      if (memRes.items.length > 0) {
        setSelectedMemberId((prev) =>
          prev && memRes.items.some((m) => m.id === prev)
            ? prev
            : memRes.items[0].id,
        );
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Unable to load assigned members." });
      }
    } finally {
      setLoading(false);
    }
  }, [token, activeOrganisationId]);

  const loadMemberDues = useCallback(async () => {
    if (!token || !activeOrganisationId || !selectedMemberId) return;
    setDuesLoading(true);
    try {
      const res = await apiRequest<SubmittableDueOut[]>(
        `/agent/members/${selectedMemberId}/payment-dues`,
        { token, companyId: activeOrganisationId },
      );
      const open = res.filter(
        (d) => Number.parseFloat(d.remaining_submittable_inr) > 0,
      );
      setDues(open);
      if (open.length > 0) {
        setSelectedDueId(open[0].subscription_due_id);
        setAmountInr(open[0].remaining_submittable_inr);
      } else {
        setSelectedDueId("");
        setAmountInr("");
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Unable to load dues for member." });
      }
    } finally {
      setDuesLoading(false);
    }
  }, [token, activeOrganisationId, selectedMemberId]);

  useEffect(() => {
    void loadMembersAndHistory();
  }, [loadMembersAndHistory]);

  useEffect(() => {
    void loadMemberDues();
  }, [loadMemberDues]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !activeOrganisationId || !selectedMemberId || !selectedDueId) {
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("member_id", selectedMemberId);
      fd.append("idempotency_key", idempotencyKey);
      fd.append("payment_mode", "CASH");
      fd.append("amount_inr", amountInr.trim());
      fd.append("transaction_date", collectionDate);
      if (notes.trim()) fd.append("notes", notes.trim());
      fd.append(
        "allocations_json",
        JSON.stringify([
          {
            subscription_due_id: selectedDueId,
            allocated_amount_inr: amountInr.trim(),
          },
        ]),
      );
      const res = await apiFormRequest<PaymentSubmissionOut>(
        "/agent/payment-submissions",
        fd,
        { token, companyId: activeOrganisationId },
      );
      setAckResult(res);
      setNotes("");
      setIdempotencyKey(crypto.randomUUID());
      await Promise.all([loadMemberDues(), loadMembersAndHistory()]);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Unable to record cash collection." });
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <MobilePortalShell
      portalLabel="Collection Agent Portal"
      title="Record Cash Collection"
      subtitle="Issues a provisional acknowledgement slip only (Company Admin approves in Phase 5)."
      backTo="/agent/members"
    >
      <InfoBanner
        tone="warning"
        message="Provisional Collection Only: Agents can record cash received from assigned members, but cannot approve payments or generate final receipts."
      />

      {error && <ErrorBanner code={error.code} message={error.message} />}

      {ackResult && (
        <section className="bg-surface-container-lowest rounded-md border border-warning/50 p-5 shadow-sm flex flex-col gap-3">
          <div className="text-center border-b border-outline-variant/40 pb-3">
            <span className="inline-flex px-3 py-1 rounded-full bg-warning-container/70 text-on-warning-container text-label-md font-semibold">
              Provisional — Pending Admin Verification
            </span>
            <span className="font-headline text-headline-lg text-primary block mt-2 tabular-nums">
              {formatInr(ackResult.amount_inr)}
            </span>
            <span className="font-mono text-mono-md text-on-surface-variant block">
              Slip No:{" "}
              {ackResult.provisional_acknowledgement.provisional_ack_number}
            </span>
          </div>
          <dl className="text-body-sm flex flex-col gap-1.5">
            <div className="flex justify-between">
              <dt className="text-on-surface-variant">Member</dt>
              <dd className="font-semibold text-on-surface">
                {ackResult.member_name} ({ackResult.member_code})
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-on-surface-variant">Collected By</dt>
              <dd className="font-semibold text-on-surface">
                {ackResult.collected_by_agent_name ?? "Agent"}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-on-surface-variant">Collection Date</dt>
              <dd className="font-semibold text-on-surface">
                {formatDateShort(ackResult.transaction_date)}
              </dd>
            </div>
          </dl>
          <p className="text-body-sm text-on-surface-variant bg-surface-container-low/70 p-2.5 rounded">
            {ackResult.provisional_acknowledgement.disclaimer}
          </p>
        </section>
      )}

      {loading ? (
        <LoadingState label="Loading assigned members..." />
      ) : members.length === 0 ? (
        <EmptyState
          title="No assigned members"
          description="Only collection agents with assigned members can record cash collections."
        />
      ) : (
        <form
          onSubmit={handleSubmit}
          className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-4"
        >
          <label className="flex flex-col gap-1.5">
            <span className="text-label-md font-semibold text-on-surface">
              Select Assigned Member *
            </span>
            <select
              value={selectedMemberId}
              onChange={(e) => {
                setSelectedMemberId(e.target.value);
                setIdempotencyKey(crypto.randomUUID());
              }}
              className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface text-body-md"
            >
              {members.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.full_name} ({m.member_code})
                </option>
              ))}
            </select>
          </label>

          {duesLoading ? (
            <LoadingState label="Loading member dues..." />
          ) : dues.length === 0 ? (
            <p className="text-body-sm text-on-surface-variant">
              No pending submittable instalment dues for this member.
            </p>
          ) : (
            <>
              <label className="flex flex-col gap-1.5">
                <span className="text-label-md font-semibold text-on-surface">
                  Chit Scheme &amp; Instalment Due *
                </span>
                <select
                  value={selectedDueId}
                  onChange={(e) => {
                    const id = e.target.value;
                    setSelectedDueId(id);
                    const match = dues.find(
                      (d) => d.subscription_due_id === id,
                    );
                    if (match) setAmountInr(match.remaining_submittable_inr);
                  }}
                  className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface text-body-md"
                >
                  {dues.map((d) => (
                    <option
                      key={d.subscription_due_id}
                      value={d.subscription_due_id}
                    >
                      {d.scheme_name} — #{d.instalment_number} (Rem:{" "}
                      {formatInr(d.remaining_submittable_inr)})
                    </option>
                  ))}
                </select>
              </label>

              <div className="grid grid-cols-2 gap-3">
                <label className="flex flex-col gap-1.5">
                  <span className="text-label-md font-semibold text-on-surface">
                    Cash Amount Received (₹) *
                  </span>
                  <input
                    type="text"
                    required
                    value={amountInr}
                    onChange={(e) => setAmountInr(e.target.value)}
                    className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface font-mono text-body-md tabular-nums"
                  />
                </label>
                <label className="flex flex-col gap-1.5">
                  <span className="text-label-md font-semibold text-on-surface">
                    Collection Date *
                  </span>
                  <input
                    type="date"
                    required
                    value={collectionDate}
                    onChange={(e) => setCollectionDate(e.target.value)}
                    className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface text-body-md"
                  />
                </label>
              </div>

              <label className="flex flex-col gap-1.5">
                <span className="text-label-md font-semibold text-on-surface">
                  Remarks (Optional)
                </span>
                <input
                  type="text"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="e.g., Collected at member shop"
                  className="px-3 py-2.5 rounded-lg border border-outline-variant bg-surface text-body-md"
                />
              </label>

              <button
                type="submit"
                disabled={submitting}
                className="w-full py-3 rounded-lg bg-secondary text-on-secondary text-label-lg font-semibold hover:bg-on-secondary-container disabled:opacity-50 cursor-pointer"
              >
                {submitting
                  ? "Saving Provisional Entry..."
                  : "Save & Issue Provisional Slip"}
              </button>
            </>
          )}
        </form>
      )}

      {/* Recent Collections */}
      <section className="flex flex-col gap-2.5">
        <h2 className="font-headline text-headline-sm text-on-surface">
          Recent Recorded Collections ({history.length})
        </h2>
        {history.length === 0 ? (
          <p className="text-body-sm text-on-surface-variant">
            No collections recorded yet.
          </p>
        ) : (
          history.map((item) => (
            <div
              key={item.id}
              className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-3 flex items-center justify-between gap-2"
            >
              <div>
                <span className="font-semibold text-on-surface block">
                  {item.member_name}
                </span>
                <span className="font-mono text-body-sm text-on-surface-variant">
                  {item.provisional_acknowledgement.provisional_ack_number ??
                    item.submission_reference}
                </span>
              </div>
              <div className="text-right">
                <span className="font-semibold tabular-nums block text-on-surface">
                  {formatInr(item.amount_inr)}
                </span>
                <StatusBadge status={item.status} />
              </div>
            </div>
          ))
        )}
      </section>
    </MobilePortalShell>
  );
}
