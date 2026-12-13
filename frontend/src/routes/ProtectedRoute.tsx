import React from "react";
import { Navigate } from "react-router-dom";
import { LoadingState } from "../components/common/AppUI";
import { useAuth } from "../contexts/AuthContext";
import type { OrganisationRole } from "../types/api";

export function RequireAuth({ children }: { children: React.ReactNode }) {
  const { user, isInitializing } = useAuth();
  if (isInitializing) {
    return (
      <div className="min-h-screen bg-surface flex items-center justify-center p-4">
        <LoadingState label="Restoring session..." />
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
}

export function RequireSuperAdmin({ children }: { children: React.ReactNode }) {
  const { user, isInitializing } = useAuth();
  if (isInitializing) {
    return (
      <div className="min-h-screen bg-surface flex items-center justify-center p-4">
        <LoadingState label="Checking privileges..." />
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  if (!user.is_platform_super_admin) {
    return <Navigate to="/select-company" replace />;
  }
  return <>{children}</>;
}

function RequireActiveRole({
  role,
  children,
}: {
  role: OrganisationRole;
  children: React.ReactNode;
}) {
  const { user, activeMembership, isInitializing } = useAuth();
  if (isInitializing) {
    return (
      <div className="min-h-screen bg-surface flex items-center justify-center p-4">
        <LoadingState label="Loading workspace..." />
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  if (user.is_platform_super_admin) {
    return <Navigate to="/admin/organisations" replace />;
  }
  if (
    !activeMembership ||
    activeMembership.membership_status !== "ACTIVE" ||
    activeMembership.organisation_status !== "ACTIVE" ||
    activeMembership.role !== role
  ) {
    return <Navigate to="/select-company" replace />;
  }
  return <>{children}</>;
}

export function RequireActiveCompanyAdmin({
  children,
}: {
  children: React.ReactNode;
}) {
  return <RequireActiveRole role="COMPANY_ADMIN">{children}</RequireActiveRole>;
}

export function RequireActiveAgent({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <RequireActiveRole role="COLLECTION_AGENT">{children}</RequireActiveRole>
  );
}

export function RequireActiveMember({
  children,
}: {
  children: React.ReactNode;
}) {
  return <RequireActiveRole role="MEMBER">{children}</RequireActiveRole>;
}
