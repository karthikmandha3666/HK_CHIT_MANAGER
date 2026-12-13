import { useEffect } from "react";
import { Capacitor } from "@capacitor/core";
import { App as CapacitorApp } from "@capacitor/app";
import { Network } from "@capacitor/network";
import { useLocation, useNavigate } from "react-router-dom";

const ROOT_EXIT_ROUTES = new Set([
  "/login",
  "/select-company",
  "/company/dashboard",
  "/agent/members",
  "/member/dashboard",
  "/admin/organisations",
]);

export function CapacitorBridge() {
  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    if (!Capacitor.isNativePlatform()) {
      return;
    }

    const backPromise = CapacitorApp.addListener("backButton", ({ canGoBack }) => {
      if (ROOT_EXIT_ROUTES.has(location.pathname) || !canGoBack) {
        void CapacitorApp.minimizeApp();
      } else {
        navigate(-1);
      }
    });

    const netPromise = Network.addListener("networkStatusChange", (status) => {
      window.dispatchEvent(new Event(status.connected ? "online" : "offline"));
    });

    return () => {
      void backPromise.then((handle) => handle.remove());
      void netPromise.then((handle) => handle.remove());
    };
  }, [location.pathname, navigate]);

  return null;
}
