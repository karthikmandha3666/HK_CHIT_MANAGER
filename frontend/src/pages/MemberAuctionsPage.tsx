import { useEffect, useState } from "react";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  MobilePortalShell,
  StatusBadge,
} from "../components/common/AppUI";
import { useAuth } from "../contexts/AuthContext";
import { ApiError, apiRequest } from "../lib/apiClient";
import { formatDateShort, formatInr } from "../lib/formatters";
import type { MemberOwnAuctionSummaryOut } from "../types/api";

export function MemberAuctionsPage() {
  const { token, activeOrganisationId } = useAuth();
  const [data, setData] = useState<MemberOwnAuctionSummaryOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ code?: string; message: string } | null>(null);

  useEffect(() => {
    async function load() {
      if (!token || !activeOrganisationId) return;
      setLoading(true);
      setError(null);
      try {
        const res = await apiRequest<MemberOwnAuctionSummaryOut>("/member/auctions", {
          token,
          companyId: activeOrganisationId,
        });
        setData(res);
      } catch (err) {
        if (err instanceof ApiError) {
          setError({ code: err.code, message: err.message });
        } else {
          setError({ message: "Failed to load your auction dividends and payouts." });
        }
      } finally {
        setLoading(false);
      }
    }
    void load();
  }, [token, activeOrganisationId]);

  return (
    <MobilePortalShell
      portalLabel="Member Self-Service"
      title="My Auctions & Dividends"
      subtitle="Dividends credited to your enrolled tickets and status of your own prize payouts."
      backTo="/member/dashboard"
    >
      {error && <ErrorBanner code={error.code} message={error.message} />}
      {loading ? (
        <LoadingState label="Loading your auction history..." />
      ) : !data ? null : (
        <div className="flex flex-col gap-4">
          <div className="grid grid-cols-2 gap-3">
            <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-3.5 shadow-sm">
              <span className="text-label-sm text-on-surface-variant block">
                Total Dividends Credited
              </span>
              <strong className="font-headline text-headline-md text-secondary tabular-nums block mt-1">
                {formatInr(data.total_dividends_credited_inr)}
              </strong>
            </div>
            <div className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-3.5 shadow-sm">
              <span className="text-label-sm text-on-surface-variant block">
                My Prized Tickets
              </span>
              <strong className="font-headline text-headline-md text-primary tabular-nums block mt-1">
                {data.won_auctions_count}
              </strong>
            </div>
          </div>

          {data.items.length === 0 ? (
            <EmptyState
              title="No Auction Records Yet"
              description="Monthly dividends and prize status for your enrolled chit tickets will appear here after auctions."
            />
          ) : (
            <div className="flex flex-col gap-3">
              {data.items.map((item) => (
                <div
                  key={`${item.auction_id}-${item.ticket_number}`}
                  className="bg-surface-container-lowest rounded-xl border border-outline-variant/50 p-4 shadow-sm flex flex-col gap-2"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <span className="text-title-md text-on-surface font-semibold block">
                        {item.scheme_name} · Cycle #{item.instalment_number}
                      </span>
                      <span className="text-body-sm text-on-surface-variant">
                        Ticket #{item.ticket_number} · {formatDateShort(item.auction_date)} ·{" "}
                        {item.auction_reference}
                      </span>
                    </div>
                    <StatusBadge status={item.auction_status} />
                  </div>

                  <div className="flex justify-between text-body-sm border-t border-outline-variant/30 pt-2">
                    <span className="text-on-surface-variant">My Ticket Dividend</span>
                    <span className="font-semibold text-secondary tabular-nums">
                      {formatInr(item.per_ticket_dividend_inr)}{" "}
                      {item.applied_to_next_due ? "(Applied to next due)" : ""}
                    </span>
                  </div>

                  {item.is_my_winning_ticket && (
                    <div className="p-2.5 rounded-lg bg-primary/5 border border-primary/20 flex flex-col gap-1">
                      <div className="flex items-center justify-between">
                        <span className="text-label-md text-primary font-semibold">
                          My Prize Payout ({item.my_payout_reference})
                        </span>
                        {item.my_payout_status && (
                          <StatusBadge status={item.my_payout_status} />
                        )}
                      </div>
                      <span className="text-body-sm text-on-surface">
                        Net Prize Payable:{" "}
                        <strong className="tabular-nums">
                          {formatInr(item.my_net_payout_inr ?? "0")}
                        </strong>
                        {item.my_bank_transfer_ref
                          ? ` · Bank Ref: ${item.my_bank_transfer_ref}`
                          : " · Subject to surety verification & company disbursement"}
                      </span>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </MobilePortalShell>
  );
}
