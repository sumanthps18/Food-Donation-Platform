import { useEffect } from "react";
import { useApi } from "./useApi";

export function useNotifications() {
  const inbox = useApi("/notifications", { page_size: 1 });
  const { reload } = inbox;

  useEffect(() => {
    const refreshWhenVisible = () => {
      if (document.visibilityState === "visible") reload();
    };
    const interval = window.setInterval(refreshWhenVisible, 30000);
    window.addEventListener("notifications-updated", reload);
    window.addEventListener("focus", refreshWhenVisible);
    document.addEventListener("visibilitychange", refreshWhenVisible);
    return () => {
      window.clearInterval(interval);
      window.removeEventListener("notifications-updated", reload);
      window.removeEventListener("focus", refreshWhenVisible);
      document.removeEventListener("visibilitychange", refreshWhenVisible);
    };
  }, [reload]);

  return inbox;
}
