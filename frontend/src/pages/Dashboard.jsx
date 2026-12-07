import { Link } from "react-router-dom";
import {
  Plus,
  Utensils,
  CheckCircle2,
  Clock,
  Heart,
  Truck,
  Users,
  Leaf,
  ShieldCheck,
  Compass,
  HandHeart,
  TrendingUp,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useApi } from "../hooks/useApi";
import {
  PageHeading,
  Spinner,
  ErrorState,
  EmptyState,
  Badge,
} from "../components/UI";
import { BarChart, HorizontalChart } from "../components/Charts";
import DonationCard from "../components/DonationCard";
import { number, date } from "../lib/format";
const roles = {
  DONOR: {
    sub: "Your generosity is making room for good.",
    stats: [
      ["total_donations", "Total donations", Utensils],
      ["active_donations", "Active donations", Clock],
      ["completed_donations", "Completed donations", CheckCircle2],
      ["meals_donated", "Meals shared", Heart],
    ],
  },
  NGO: {
    sub: "Find the right food for the people you care for.",
    stats: [
      ["available_donations", "Available donations", Utensils],
      ["requested_donations", "Your requests", Clock],
      ["completed_donations", "Completed donations", CheckCircle2],
      ["meals_received", "Meals received", Heart],
    ],
  },
  VOLUNTEER: {
    sub: "Your next pickup could make someone’s day.",
    stats: [
      ["available_pickups", "Available pickups", Truck],
      ["completed_pickups", "Completed pickups", CheckCircle2],
      ["total_distance_km", "Distance contributed (km)", Compass],
      ["food_distributed_kg", "Food delivered (kg)", Leaf],
    ],
  },
  ADMIN: {
    sub: "A clear view of your food rescue community.",
    stats: [
      ["total_users", "Community members", Users],
      ["total_donations", "Total donations", Utensils],
      ["meals_donated", "Meals shared", Heart],
      ["pending_verifications", "Pending verifications", ShieldCheck],
    ],
  },
};
export function StatCard({ label, value, icon: Icon, index = 0 }) {
  return (
    <article className={`stat-card stat-${index}`}>
      <div>
        <span>{label}</span>
        <span className="stat-icon">
          <Icon size={19} />
        </span>
      </div>
      <strong>{number(value)}</strong>
      <span className="stat-caption">From your platform activity</span>
    </article>
  );
}
export default function Dashboard() {
  const { user } = useAuth();
  const config = roles[user.role];
  const { data, loading, error, reload } = useApi("/dashboard");
  const recommendations = useApi(
    "/ngos/recommendations",
    { page_size: 3 },
    user.role === "NGO" && user.profile?.verification_status === "VERIFIED",
  );
  const action =
    user.role === "DONOR" ? (
      <Link className="btn btn-primary" to="/app/donations/new">
        <Plus size={18} /> Donate food
      </Link>
    ) : user.role === "NGO" ? (
      <Link className="btn btn-primary" to="/app/discover">
        <Compass size={18} /> Discover food
      </Link>
    ) : user.role === "VOLUNTEER" ? (
      <Link className="btn btn-primary" to="/app/pickups">
        <Truck size={18} /> Find a pickup
      </Link>
    ) : (
      <Link className="btn btn-primary" to="/app/admin">
        Manage community
      </Link>
    );
  return (
    <>
      <PageHeading
        eyebrow="A LITTLE GOOD, EVERY DAY"
        title={`Hello, ${user.name.split(" ")[0]}.`}
        description={config.sub}
        action={action}
      />
      {loading ? (
        <Spinner />
      ) : error ? (
        <ErrorState message={error} retry={reload} />
      ) : (
        <>
          <div className="stats-grid">
            {config.stats.map(([key, label, Icon], i) => (
              <StatCard
                key={key}
                label={label}
                value={data?.stats?.[key]}
                icon={Icon}
                index={i}
              />
            ))}
          </div>
          <div className="dashboard-banner">
            <div className="banner-icon">
              <HandHeart size={33} />
            </div>
            <div>
              <span>GOOD FOOD. SHARED PURPOSE.</span>
              <h2>
                {user.role === "VOLUNTEER"
                  ? "You’re the connection that makes it happen."
                  : user.role === "NGO"
                    ? "Nourishing communities starts with connection."
                    : user.role === "ADMIN"
                      ? "Keep care at the center of every rescue."
                      : "The best thing to do with extra food? Share it."}
              </h2>
              <p>
                {user.role === "DONOR"
                  ? "A few simple details can turn today’s surplus into someone’s next meal."
                  : "Every thoughtful handover makes our food rescue community stronger."}
              </p>
            </div>
            <Leaf className="banner-leaf" size={105} />
          </div>
          <div className="dashboard-columns">
            <section className="panel chart-panel">
              <div className="panel-heading">
                <div>
                  <h3>
                    {user.role === "VOLUNTEER"
                      ? "Your rescue activity"
                      : "Donation activity"}
                  </h3>
                  <p>Recorded donations by month</p>
                </div>
                <span className="chart-legend">
                  <i /> Donations
                </span>
              </div>
              <BarChart items={data?.monthly || []} />
            </section>
            <section className="panel chart-panel">
              <div className="panel-heading">
                <div>
                  <h3>Food that goes further</h3>
                  <p>Donations by category</p>
                </div>
                <Leaf size={20} />
              </div>
              <HorizontalChart items={data?.categories || []} />
            </section>
          </div>
          {user.role === "ADMIN" && (
            <>
              <div className="admin-stat-strip">
                {[
                  ["total_donors", "Donors"],
                  ["total_ngos", "NGOs"],
                  ["total_volunteers", "Volunteers"],
                  ["active_donations", "Active donations"],
                  ["expired_donations", "Expired donations"],
                  ["total_pickups", "Pickups"],
                ].map(([key, label]) => (
                  <div key={key}>
                    <strong>{number(data?.stats?.[key])}</strong>
                    <span>{label}</span>
                  </div>
                ))}
              </div>
              <div className="dashboard-columns">
                <section className="panel">
                  <div className="panel-heading">
                    <h3>Donations by location</h3>
                  </div>
                  <HorizontalChart items={data?.locations || []} />
                </section>
                <section className="panel">
                  <div className="panel-heading">
                    <h3>Volunteer activity</h3>
                  </div>
                  <HorizontalChart items={data?.volunteers || []} />
                </section>
              </div>
              <section className="panel">
                <div className="panel-heading">
                  <h3>Completed vs cancelled</h3>
                </div>
                <BarChart
                  label="Donation outcomes"
                  items={[
                    {
                      label: "Completed",
                      value: data?.stats?.completed_donations,
                    },
                    {
                      label: "Cancelled",
                      value:
                        data?.stats?.cancelled_donations ||
                        (data?.monthly || []).reduce(
                          (n, m) => n + (m.cancelled || 0),
                          0,
                        ),
                    },
                  ]}
                />
              </section>
            </>
          )}
          <section className="recent-section">
            <div className="section-row">
              <div>
                <h2>
                  {user.role === "VOLUNTEER"
                    ? "Recent pickup activity"
                    : "Your recent donations"}
                </h2>
                <p>Every journey, all in one place.</p>
              </div>
              <Link
                className="text-link"
                to={
                  user.role === "VOLUNTEER"
                    ? "/app/pickups?tab=mine"
                    : "/app/donations"
                }
              >
                View all
              </Link>
            </div>
            {data?.recent_donations?.length ? (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Donation</th>
                      <th>Quantity</th>
                      <th>Location</th>
                      <th>Status</th>
                      <th>Added</th>
                      <th>
                        <span className="sr-only">Details</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.recent_donations.slice(0, 5).map((d) => (
                      <tr key={d.id}>
                        <td>
                          <Link
                            to={`/app/donations/${d.id}`}
                            className="table-title"
                          >
                            {d.title}
                          </Link>
                          <span className="table-subtext">{d.category}</span>
                        </td>
                        <td>{number(d.servings)} servings</td>
                        <td>{d.city}</td>
                        <td>
                          <Badge value={d.status} />
                        </td>
                        <td className="text-small muted">
                          {date(d.created_at)}
                        </td>
                        <td>
                          <Link
                            className="text-link"
                            to={`/app/donations/${d.id}`}
                          >
                            View
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="panel">
                <EmptyState
                  title="A fresh start for something good"
                  description="Your donation and pickup activity will appear here as soon as your first rescue begins."
                  action={action}
                />
              </div>
            )}
          </section>
          {user.role === "NGO" && recommendations.data?.items?.length > 0 && (
            <section className="recent-section">
              <div className="section-row">
                <div>
                  <h2>Recommended for you</h2>
                  <p>Matched to your needs, location, and capacity.</p>
                </div>
                <Link className="text-link" to="/app/discover">
                  Explore all
                </Link>
              </div>
              <div className="donation-grid">
                {recommendations.data.items.map((d) => (
                  <DonationCard key={d.id} donation={d} />
                ))}
              </div>
            </section>
          )}
          <div className="dashboard-safety">
            <ShieldCheck size={25} />
            <div>
              <strong>A little care makes a big difference.</strong>
              <p>
                Keep food details accurate, follow safe handling practices, and
                communicate at every step.
              </p>
            </div>
            <Link to="/food-safety">Safety guidelines</Link>
          </div>
        </>
      )}
    </>
  );
}
