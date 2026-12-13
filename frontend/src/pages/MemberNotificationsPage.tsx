import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  MobilePortalShell,
} from "../components/common/AppUI";
import { IconBell } from "../components/common/Icons";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest } from "../lib/apiClient";
import { formatDateTime } from "../lib/formatters";
import type { MemberNotificationListOut, MemberNotificationOut } from "../types/api";

export function MemberNotificationsPage() {
  const { token, activeOrganisationId, activeMembership } = useAuth();
  const [filter, setFilter] = useState<"ALL" | "UNREAD">("ALL");
  const [data, setData] = useState<MemberNotificationListOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );

  const loadNotifications = useCallback(async () => {
    if (!token || !activeOrganisationId) return;
    setLoading(true);
    setError(null);
    const qs = filter === "UNREAD" ? "?unread_only=true" : "";
    try {
      const res = await apiRequest<MemberNotificationListOut>(
        `/member/notifications${qs}`,
        { token, companyId: activeOrganisationId },
      );
      setData(res);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { code: err.code, message: err.message }
          : { message: "Unable to load notifications." },
      );
    } finally {
      setLoading(false);
    }
  }, [token, activeOrganisationId, filter]);

  useEffect(() => {
    void loadNotifications();
  }, [loadNotifications]);

  const handleMarkRead = async (notificationId: string) => {
    if (!token || !activeOrganisationId) return;
    try {
      await apiRequest<MemberNotificationOut>(
        `/member/notifications/${notificationId}/read`,
        {
          method: "POST",
          token,
          companyId: activeOrganisationId,
        },
      );
      await loadNotifications();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { code: err.code, message: err.message }
          : { message: "Unable to mark notification as read." },
      );
    }
  };

  const handleMarkAllRead = async () => {
    if (!token || !activeOrganisationId) return;
    setBusy(true);
    try {
      const updated = await apiRequest<MemberNotificationListOut>(
        "/member/notifications/read-all",
        {
          method: "POST",
          token,
          companyId: activeOrganisationId,
        },
      );
      setData(updated);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { code: err.code, message: err.message }
          : { message: "Unable to mark all notifications as read." },
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <MobilePortalShell
      portalLabel={activeMembership?.organisation_name ?? "Member Portal"}
      title="Notifications"
      subtitle="Payment verification updates, official receipt alerts, and reversal notices."
      backTo="/member/dashboard"
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setFilter("ALL")}
            className={`px-3 py-1.5 rounded-full text-label-md font-semibold cursor-pointer ${
              filter === "ALL"
                ? "bg-primary text-on-primary"
                : "bg-surface-container-lowest border border-outline-variant text-on-surface-variant"
            }`}
          >
            All ({data?.total ?? 0})
          </button>
          <button
            type="button"
            onClick={() => setFilter("UNREAD")}
            className={`px-3 py-1.5 rounded-full text-label-md font-semibold cursor-pointer ${
              filter === "UNREAD"
                ? "bg-primary text-on-primary"
                : "bg-surface-container-lowest border border-outline-variant text-on-surface-variant"
            }`}
          >
            Unread ({data?.unread_count ?? 0})
          </button>
        </div>

        {(data?.unread_count ?? 0) > 0 && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleMarkAllRead()}
            className="text-label-md font-semibold text-secondary underline cursor-pointer disabled:opacity-60"
          >
            Mark All Read
          </button>
        )}
      </div>

      {error && <ErrorBanner code={error.code} message={error.message} />}

      {loading ? (
        <LoadingState label="Loading alerts..." />
      ) : (data?.items.length ?? 0) === 0 ? (
        <EmptyState
          title="No notifications to show"
          description="You will receive alerts here whenever your company approves, rejects, or reverses a payment."
        />
      ) : (
        <div className="flex flex-col gap-3">
          {data?.items.map((item) => (
            <article
              key={item.id}
              className={`rounded-xl border p-4 shadow-sm flex flex-col gap-2 ${
                item.is_read
                  ? "bg-surface-container-lowest border-outline-variant/50"
                  : "bg-secondary-container/25 border-secondary/50"
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2 min-w-0">
                  <IconBell className="w-4 h-4 text-primary shrink-0" />
                  <strong className="font-headline text-title-md text-on-surface truncate">
                    {item.title}
                  </strong>
                </div>
                {!item.is_read && (
                  <span className="w-2.5 h-2.5 rounded-full bg-secondary shrink-0 mt-1" />
                )}
              </div>
              <p className="text-body-sm text-on-surface-variant">{item.body}</p>
              <div className="flex items-center justify-between gap-2 pt-1 text-[11px] text-on-surface-variant">
                <span>{formatDateTime(item.created_at)}</span>
                <div className="flex items-center gap-3">
                  {item.category === "PAYMENT_APPROVED" ? (
                    <Link
                      to="/member/receipts"
                      className="text-label-md font-semibold text-primary underline"
                    >
                      Open Receipts
                    </Link>
                  ) : (
                    <Link
                      to="/member/payments"
                      className="text-label-md font-semibold text-primary underline"
                    >
                      View Payments
                    </Link>
                  )}
                  {!item.is_read && (
                    <button
                      type="button"
                      onClick={() => void handleMarkRead(item.id)}
                      className="text-label-md font-semibold text-secondary underline cursor-pointer"
                    >
                      Mark Read
                    </button>
                  )}
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
    </MobilePortalShell>
  );
}
