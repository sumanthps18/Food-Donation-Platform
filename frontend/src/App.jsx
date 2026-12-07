import { Routes, Route } from "react-router-dom";
import PublicLayout from "./components/PublicLayout";
import AppLayout, { ProtectedRoute } from "./components/AppLayout";
import Home from "./pages/Home";
import InfoPage from "./pages/InfoPages";
import AuthPage from "./pages/AuthPages";
import Dashboard from "./pages/Dashboard";
import DonationList from "./pages/DonationList";
import DonationForm from "./pages/DonationForm";
import DonationDetail from "./pages/DonationDetail";
import { Pickups, Profile } from "./pages/AccountPages";
import { Notifications, Complaints, Impact } from "./pages/WorkspaceSupport";
import AdminPage from "./pages/AdminPage";
import { EmptyState } from "./components/UI";
const protect = (page, roles) => (
  <ProtectedRoute roles={roles}>{page}</ProtectedRoute>
);
export default function App() {
  return (
    <Routes>
      <Route element={<PublicLayout />}>
        <Route index element={<Home />} />
        {["about", "how-it-works", "food-safety", "contact"].map((type) => (
          <Route key={type} path={type} element={<InfoPage type={type} />} />
        ))}
        <Route path="login" element={<AuthPage />} />
        <Route path="register" element={<AuthPage mode="register" />} />
        <Route
          path="*"
          element={
            <EmptyState
              title="This page isn't on our route"
              description="Return home and find your next step."
              action={
                <a className="btn btn-primary" href="/">
                  Back to home
                </a>
              }
            />
          }
        />
      </Route>
      <Route path="app" element={protect(<AppLayout />)}>
        <Route index element={<Dashboard />} />
        <Route path="donations" element={<DonationList />} />
        <Route
          path="discover"
          element={protect(<DonationList discover />, ["NGO"])}
        />
        <Route
          path="donations/new"
          element={protect(<DonationForm />, ["DONOR"])}
        />
        <Route
          path="donations/:id/edit"
          element={protect(<DonationForm />, ["DONOR"])}
        />
        <Route path="donations/:id" element={<DonationDetail />} />
        <Route
          path="pickups"
          element={protect(<Pickups />, ["VOLUNTEER", "ADMIN"])}
        />
        <Route path="profile" element={<Profile />} />
        <Route path="notifications" element={<Notifications />} />
        <Route path="complaints" element={<Complaints />} />
        <Route path="impact" element={<Impact />} />
        <Route path="admin" element={protect(<AdminPage />, ["ADMIN"])} />
        <Route
          path="*"
          element={
            <EmptyState
              title="Workspace page not found"
              action={
                <a className="btn btn-primary" href="/app">
                  Back to overview
                </a>
              }
            />
          }
        />
      </Route>
    </Routes>
  );
}
