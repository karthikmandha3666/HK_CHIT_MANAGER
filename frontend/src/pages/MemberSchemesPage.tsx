import { useEffect, useState } from "react";
import {
  EmptyState,
  ErrorBanner,
  InfoBanner,
  LoadingState,
  MobilePortalShell,
  StatusBadge,
} from "../components/common/AppUI";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest } from "../lib/apiClient";
import { formatDateShort, formatInr } from "../lib/formatters";
import type { MemberSchemeCardOut, MemberSchemeDetailOut } from "../types/api";

export function MemberSchemesPage() {
  const { token, activeOrganisationId } = useAuth();
  const [cards, setCards] = useState<MemberSchemeCardOut[]>([]);
  const [filter, setFilter] = useState<"ALL" | "ACTIVE" | "COMPLETED">("ALL");
  const [expandedDetail, setExpandedDetail] =
    useState<MemberSchemeDetailOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState<{ code?: string; message: string } | null>(
    null,
  );

  useEffect(() => {
    if (!token || !activeOrganisationId) return;
    setLoading(true);
    setError(null);
    void apiRequest<MemberSchemeCardOut[]>("/member/schemes", {
      token,
      companyId: activeOrganisationId,
    })
      .then(setCards)
      .catch((err) => {
        if (err instanceof ApiError) {
          setError({ code: err.code, message: err.message });
        } else {
          setError({ message: "Unable to load your chit schemes." });
        }
      })
      .finally(() => setLoading(false));
  }, [token, activeOrganisationId]);

  const loadScheduleDetail = async (subscriptionId: string) => {
    if (!token || !activeOrganisationId) return;
    if (expandedDetail?.card.subscription_id === subscriptionId) {
      setExpandedDetail(null);
      return;
    }
    setDetailLoading(true);
    try {
      const detail = await apiRequest<MemberSchemeDetailOut>(
        `/member/schemes/${subscriptionId}`,
        {
          token,
          companyId: activeOrganisationId,
        },
      );
      setExpandedDetail(detail);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Unable to load instalment schedule." });
      }
    } finally {
      setDetailLoading(false);
    }
  };

  const visibleCards = cards.filter((c) => {
    if (filter === "ACTIVE") return c.scheme_status !== "CLOSED";
    if (filter === "COMPLETED") return c.scheme_status === "CLOSED";
    return true;
  });

  return (
    <MobilePortalShell
      portalLabel="Member Portal"
      title="My Chit Schemes"
      subtitle="Read-only view of your enrolled tickets, scheme terms, and monthly instalment schedule."
      backTo="/member/profile"
    >
      <InfoBanner
        tone="info"
        message="Schedule & Dues View (Phase 3): Displays your allocated ticket terms and generated instalment dates. Payment submission and approval are scheduled for Phase 4."
      />

      <div className="flex items-center gap-2">
        {(["ALL", "ACTIVE", "COMPLETED"] as const).map((tab) => (
          <button
            key={tab}
            type="button"
            onClick={() => setFilter(tab)}
            className={`px-3.5 py-1.5 rounded-full text-label-md font-semibold cursor-pointer ${
              filter === tab
                ? "bg-primary text-on-primary"
                : "bg-surface-container-lowest border border-outline-variant text-on-surface-variant"
            }`}
          >
            {tab}
          </button>
        ))}
      </div>

      {error && <ErrorBanner code={error.code} message={error.message} />}

      {loading ? (
        <LoadingState label="Loading your chit schemes..." />
      ) : visibleCards.length === 0 ? (
        <EmptyState
          title="No enrolled chit schemes"
          description="Once your company admin allocates a ticket in a chit scheme, it will appear here."
        />
      ) : (
        <div className="flex flex-col gap-4">
          {visibleCards.map((card) => {
            const isExpanded =
              expandedDetail?.card.subscription_id === card.subscription_id;
            return (
              <article
                key={card.subscription_id}
                className="bg-surface-container-lowest rounded-md border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-3"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h2 className="font-headline text-headline-sm text-on-surface">
                      {card.scheme_name}
                    </h2>
                    <span className="font-mono text-mono-md text-on-surface-variant block">
                      {card.scheme_code} • Ticket #
                      {String(card.ticket_number).padStart(2, "0")}
                    </span>
                  </div>
                  <StatusBadge status={card.scheme_status} />
                </div>

                <div className="grid grid-cols-2 gap-3 bg-surface-container-low/50 rounded p-3">
                  <div>
                    <span className="text-body-sm text-on-surface-variant block">
                      Chit Value
                    </span>
                    <span className="text-title-md font-semibold text-on-surface tabular-nums">
                      {formatInr(card.chit_value_inr)}
                    </span>
                  </div>
                  <div>
                    <span className="text-body-sm text-on-surface-variant block">
                      Monthly Due
                    </span>
                    <span className="text-title-md font-semibold text-secondary tabular-nums">
                      {formatInr(card.monthly_instalment_inr)}
                    </span>
                  </div>
                </div>

                <div className="flex items-center justify-between text-body-sm text-on-surface-variant">
                  <span>
                    Next Due:{" "}
                    <strong className="text-on-surface">
                      {formatDateShort(card.next_due_date)}
                    </strong>
                  </span>
                  <span className="tabular-nums">
                    {card.pending_dues_count} / {card.total_dues_count} Upcoming
                  </span>
                </div>

                <button
                  type="button"
                  onClick={() => void loadScheduleDetail(card.subscription_id)}
                  className="w-full py-2 rounded-lg border border-outline-variant text-primary text-label-lg font-semibold hover:bg-surface-container-low cursor-pointer"
                >
                  {isExpanded
                    ? "Hide Instalment Schedule"
                    : "View Full Schedule & Dues"}
                </button>

                {isExpanded &&
                  (detailLoading ? (
                    <LoadingState label="Loading instalment dues..." />
                  ) : expandedDetail ? (
                    <div className="border-t border-outline-variant/40 pt-3 flex flex-col gap-2">
                      <div className="text-body-sm text-on-surface-variant flex justify-between">
                        <span>
                          Commission:{" "}
                          {expandedDetail.current_version.foreman_commission_percent}
                          %
                        </span>
                        <span>
                          Discount Range:{" "}
                          {expandedDetail.current_version.min_bid_discount_percent}
                          %–
                          {expandedDetail.current_version.max_bid_discount_percent}
                          %
                        </span>
                      </div>
                      {expandedDetail.dues.length === 0 ? (
                        <p className="text-body-sm text-on-surface-variant">
                          Instalment cycles will be generated once this draft scheme is activated.
                        </p>
                      ) : (
                        <ul className="divide-y divide-outline-variant/30">
                          {expandedDetail.dues.map((due) => (
                            <li
                              key={due.id}
                              className="py-2 flex items-center justify-between gap-2 text-body-sm"
                            >
                              <div>
                                <span className="font-semibold text-on-surface block">
                                  Instalment #{due.instalment_number}
                                </span>
                                <span className="text-on-surface-variant">
                                  Due {formatDateShort(due.due_date)}
                                </span>
                              </div>
                              <div className="flex items-center gap-2">
                                <span className="font-semibold tabular-nums text-on-surface">
                                  {formatInr(due.amount_due_inr)}
                                </span>
                                <StatusBadge status={due.status} />
                              </div>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  ) : null)}
              </article>
            );
          })}
        </div>
      )}
    </MobilePortalShell>
  );
}
