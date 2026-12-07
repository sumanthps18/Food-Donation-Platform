import { useState } from "react";
import { Link, Navigate, NavLink, Outlet, useLocation } from "react-router-dom";
import {
  LayoutDashboard,
  Utensils,
  Compass,
  Truck,
  BarChart3,
  Bell,
  MessageSquare,
  UserRound,
  Settings,
  LogOut,
  Menu,
  X,
  Plus,
  Heart,
  ShieldCheck,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useNotifications } from "../hooks/useNotifications";
import { useToast } from "../context/ToastContext";
import { Brand, Spinner } from "./UI";
import { titleCase } from "../lib/format";
export function ProtectedRoute({ children, roles }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <Spinner label="Opening your workspace…" />;
  if (!user)
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  if (roles && !roles.includes(user.role))
    return <Navigate to="/app" replace />;
  return children;
}
export default function AppLayout() {
  const { user, logout } = useAuth();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const { data: notifications } = useNotifications();
  const links = [
    ["/app", "Overview", LayoutDashboard],
    ...(user.role === "NGO"
      ? [
          ["/app/discover", "Discover food", Compass],
          ["/app/donations", "My donations", Utensils],
        ]
      : user.role === "VOLUNTEER"
        ? [["/app/pickups", "Pickup tasks", Truck]]
        : [
            [
              "/app/donations",
              user.role === "ADMIN" ? "All donations" : "My donations",
              Utensils,
            ],
          ]),
    ...(user.role === "ADMIN"
      ? [
          ["/app/pickups", "Pickup operations", Truck],
          ["/app/admin", "Administration", ShieldCheck],
        ]
      : []),
    ["/app/impact", "Our impact", BarChart3],
  ];
  const signOut = async () => {
    try {
      await logout();
    } catch {
      toast(
        "You have been signed out on this device. Server session will expire automatically.",
        "error",
      );
    }
  };
  return (
    <div className="app-shell">
      <a className="skip-link" href="#workspace">
        Skip to content
      </a>
      {open && (
        <button
          className="sidebar-backdrop"
          aria-label="Close navigation"
          onClick={() => setOpen(false)}
        />
      )}
      <aside className={`app-sidebar ${open ? "sidebar-open" : ""}`}>
        <div className="sidebar-brand">
          <Brand />
          <button
            className="icon-button sidebar-close"
            aria-label="Close navigation"
            onClick={() => setOpen(false)}
          >
            <X size={20} />
          </button>
        </div>
        <div className="workspace-label">
          <span>
            {user.role === "NGO" ? "NGO" : titleCase(user.role)} workspace
          </span>
          <span className="workspace-role">{user.role.charAt(0)}</span>
        </div>
        <div className="sidebar-links">
          <span className="nav-section-label">YOUR WORKSPACE</span>
          {links.map(([to, label, Icon]) => (
            <NavLink
              to={to}
              end={to === "/app"}
              key={to}
              onClick={() => setOpen(false)}
            >
              <Icon size={19} />
              <span>{label}</span>
            </NavLink>
          ))}
          <span className="nav-section-label nav-section-second">
            STAY CONNECTED
          </span>
          <NavLink to="/app/notifications" onClick={() => setOpen(false)}>
            <Bell size={19} />
            <span>Notifications</span>
            {notifications?.unread_count > 0 && (
              <span className="nav-count">{notifications.unread_count}</span>
            )}
          </NavLink>
          <NavLink to="/app/complaints" onClick={() => setOpen(false)}>
            <MessageSquare size={19} />
            <span>Support & reports</span>
          </NavLink>
          <NavLink to="/app/profile" onClick={() => setOpen(false)}>
            <Settings size={19} />
            <span>My profile</span>
          </NavLink>
        </div>
        <div className="sidebar-bottom">
          <div className="sidebar-kindness">
            <Heart size={21} />
            <strong>A little good goes far.</strong>
            <p>Thank you for being part of a more caring community.</p>
            <Link to="/food-safety">Food safety guidelines</Link>
          </div>
          <button className="sidebar-user" onClick={signOut} title="Log out">
            <span className="avatar">{user.name?.charAt(0)}</span>
            <span>
              <strong>{user.name}</strong>
              <small>
                {user.role === "NGO" ? "NGO" : titleCase(user.role)}
              </small>
            </span>
            <LogOut size={18} />
          </button>
        </div>
      </aside>
      <div className="app-main">
        <header className="app-topbar">
          <div>
            <button
              className="icon-button app-menu"
              aria-label="Open navigation"
              onClick={() => setOpen(true)}
            >
              <Menu />
            </button>
            <span className="topbar-breadcrumb">
              Your community <span>/</span> <strong>Second Serve</strong>
            </span>
          </div>
          <div className="topbar-actions">
            <span className="today-label">
              {new Date().toLocaleDateString("en-IN", {
                day: "numeric",
                month: "short",
                year: "numeric",
              })}
            </span>
            <Link
              to="/app/notifications"
              className="notification-button icon-button"
              aria-label={`Notifications${notifications?.unread_count ? `, ${notifications.unread_count} unread` : ""}`}
            >
              <Bell size={20} />
              {notifications?.unread_count > 0 && <i />}
            </Link>
            <Link
              to="/app/profile"
              className="avatar avatar-small"
              aria-label="My profile"
            >
              {user.name?.charAt(0)}
            </Link>
          </div>
        </header>
        <main className="workspace-content" id="workspace">
          {user.role === "NGO" &&
            user.profile?.verification_status !== "VERIFIED" && (
              <div className="alert alert-warning">
                <ShieldCheck size={22} />
                <div>
                  <strong>
                    {user.profile?.verification_status === "REJECTED"
                      ? "Your NGO verification needs attention"
                      : "Your NGO verification is pending"}
                  </strong>
                  <p>
                    {user.profile?.verification_status === "REJECTED"
                      ? "Review the administrator’s feedback and update your details and document."
                      : "Complete your organization profile and upload a verification document. You can request donations once approved."}{" "}
                    <Link to="/app/profile" className="inline-link">
                      View profile
                    </Link>
                  </p>
                </div>
              </div>
            )}
          <Outlet />
        </main>
        <footer className="app-footer">
          <span>Second Serve · Every portion matters.</span>
          <Link to="/food-safety">Share safely</Link>
        </footer>
      </div>
    </div>
  );
}
