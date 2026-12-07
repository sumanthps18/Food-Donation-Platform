import { useState } from "react";
import { Link } from "react-router-dom";
import {
  Search,
  SlidersHorizontal,
  Plus,
  Sparkles,
  X,
  MapPin,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useApi } from "../hooks/useApi";
import {
  PageHeading,
  Spinner,
  ErrorState,
  EmptyState,
  Pagination,
  Field,
} from "../components/UI";
import DonationCard from "../components/DonationCard";

export default function DonationList({ discover = false }) {
  const { user } = useAuth();
  const categories = useApi("/categories");
  const [draft, setDraft] = useState("");
  const [q, setQ] = useState("");
  const [filters, setFilters] = useState({
    category: "",
    city: "",
    dietary_type: "",
    sort: "recent",
    status: "",
    min_servings: "",
    max_hours: "",
    max_distance_km: "",
  });
  const [expanded, setExpanded] = useState(false);
  const [recommended, setRecommended] = useState(false);
  const [page, setPage] = useState(1);
  const params = {
    page,
    page_size: 12,
    ...Object.fromEntries(Object.entries(filters).filter(([, v]) => v !== "")),
    q,
    ...(!discover && user.role !== "ADMIN" ? { mine: true } : {}),
  };
  const { data, loading, error, reload } = useApi("/donations", {
    ...params,
    sort: recommended ? "recommended" : filters.sort,
  });
  const set = (key, value) => {
    setFilters({ ...filters, [key]: value });
    setPage(1);
  };
  return (
    <>
      <PageHeading
        eyebrow={
          discover ? "GOOD FOOD, CLOSE TO YOU" : "EVERY DONATION HAS A STORY"
        }
        title={
          discover
            ? "Discover food"
            : user.role === "ADMIN"
              ? "All donations"
              : "My donations"
        }
        description={
          discover
            ? "Find surplus food that fits your community’s needs."
            : "Keep up with every listing, request, and handover."
        }
        action={
          user.role === "DONOR" && (
            <Link className="btn btn-primary" to="/app/donations/new">
              <Plus size={18} /> Donate food
            </Link>
          )
        }
      />
      {discover && (
        <div className="discover-banner">
          <Sparkles size={25} />
          <div>
            <strong>Good matches make a greater impact.</strong>
            <p>
              Recommendations balance distance, category preferences, capacity,
              and time. Keep your profile up to date for more useful results.
            </p>
          </div>
          <button
            className={`btn btn-small ${recommended ? "btn-primary" : "btn-outline"}`}
            onClick={() => {
              setRecommended(!recommended);
              setPage(1);
            }}
          >
            {recommended ? "Show all donations" : "Recommended for me"}
          </button>
        </div>
      )}
      <section className="filter-panel">
        <form
          className="search-row"
          onSubmit={(e) => {
            e.preventDefault();
            setQ(draft);
            setPage(1);
          }}
        >
          <div className="search-input">
            <Search size={18} />
            <input
              aria-label="Search donations"
              placeholder="Search food, ingredients, or a donation…"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
            />
          </div>
          <button className="btn btn-primary" type="submit">
            Search
          </button>
          <button
            className={`btn btn-outline ${expanded ? "selected" : ""}`}
            type="button"
            onClick={() => setExpanded(!expanded)}
            aria-expanded={expanded}
          >
            <SlidersHorizontal size={17} />
            <span>Filters</span>
          </button>
        </form>
        <div className="filter-row">
          <select
            aria-label="Food category"
            value={filters.category}
            onChange={(e) => set("category", e.target.value)}
          >
            <option value="">All categories</option>
            {(categories.data || []).map((c) => (
              <option key={c.id}>{c.name}</option>
            ))}
          </select>
          <div className="location-filter">
            <MapPin size={17} />
            <input
              aria-label="City"
              placeholder="Filter by city"
              value={filters.city}
              onChange={(e) => set("city", e.target.value)}
            />
          </div>
          <select
            aria-label="Dietary type"
            value={filters.dietary_type}
            onChange={(e) => set("dietary_type", e.target.value)}
          >
            <option value="">All food types</option>
            <option value="VEGETARIAN">Vegetarian</option>
            <option value="VEGAN">Vegan</option>
            <option value="NON_VEGETARIAN">Non vegetarian</option>
          </select>
          <select
            aria-label="Sort donations"
            value={recommended ? "recommended" : filters.sort}
            onChange={(e) => {
              setRecommended(false);
              set("sort", e.target.value);
            }}
          >
            {recommended && (
              <option value="recommended">Recommended for me</option>
            )}
            <option value="recent">Recently added</option>
            <option value="expiring">Expiring soon</option>
            <option value="quantity">Largest quantity</option>
            <option value="nearest">Nearest first</option>
          </select>
        </div>
        {expanded && (
          <div className="advanced-filters">
            <Field label="Minimum servings">
              <input
                type="number"
                min="1"
                value={filters.min_servings}
                onChange={(e) => set("min_servings", e.target.value)}
                placeholder="Any quantity"
              />
            </Field>
            <Field label="Expires within (hours)">
              <input
                type="number"
                min="1"
                max="720"
                value={filters.max_hours}
                onChange={(e) => set("max_hours", e.target.value)}
                placeholder="Any time"
              />
            </Field>
            <Field label="Within distance (km)">
              <input
                type="number"
                min="1"
                max="1000"
                value={filters.max_distance_km}
                onChange={(e) => set("max_distance_km", e.target.value)}
                placeholder="Any distance"
              />
            </Field>
            <button
              className="btn btn-ghost"
              onClick={() => {
                setFilters({
                  category: "",
                  city: "",
                  dietary_type: "",
                  sort: "recent",
                  status: "",
                  min_servings: "",
                  max_hours: "",
                  max_distance_km: "",
                });
                setQ("");
                setDraft("");
                setPage(1);
              }}
            >
              <X size={16} /> Clear filters
            </button>
          </div>
        )}
      </section>
      {!discover && (
        <div className="tabs">
          {[
            ["", "All donations"],
            ["AVAILABLE", "Available"],
            ["REQUESTED", "Requested"],
            ["ACCEPTED", "Accepted"],
            ["COMPLETED", "Completed"],
            ["EXPIRED", "Expired"],
            ["CANCELLED", "Cancelled"],
          ].map(([value, label]) => (
            <button
              className={filters.status === value ? "active" : ""}
              key={label}
              onClick={() => set("status", value)}
            >
              {label}
            </button>
          ))}
        </div>
      )}
      <div className="results-heading">
        <span>
          {loading
            ? "Finding donations…"
            : `${data?.total || 0} ${recommended ? "recommended " : ""}donations`}
        </span>
        {discover && (
          <span>Exact pickup details are shared after acceptance.</span>
        )}
      </div>
      {loading ? (
        <Spinner />
      ) : error ? (
        <ErrorState message={error} retry={reload} />
      ) : data?.items?.length ? (
        <>
          <div className="donation-grid">
            {data.items.map((d) => (
              <DonationCard key={d.id} donation={d} />
            ))}
          </div>
          <Pagination page={page} total={data.total} onChange={setPage} />
        </>
      ) : (
        <div className="panel">
          <EmptyState
            title={
              discover
                ? "No matching donations right now"
                : "Your next good deed starts here"
            }
            description={
              discover
                ? "Try broadening your filters or check back for fresh opportunities nearby."
                : "Create your first listing, or take part in a donation to see it here."
            }
            action={
              user.role === "DONOR" && (
                <Link className="btn btn-primary" to="/app/donations/new">
                  Donate food
                </Link>
              )
            }
          />
        </div>
      )}
    </>
  );
}
