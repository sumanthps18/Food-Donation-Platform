import { Link } from "react-router-dom";
import { Utensils, MapPin, Clock, Leaf, Users } from "lucide-react";
import { Badge, PrivateAsset } from "./UI";
import { expiry, number, titleCase } from "../lib/format";
export default function DonationCard({ donation }) {
  const d = donation;
  const time = expiry(d.expires_at);
  return (
    <article className="donation-card">
      <Link
        to={`/app/donations/${d.id}`}
        className="donation-photo"
        aria-label={`View ${d.title}`}
      >
        {d.image_id ? (
          <PrivateAsset id={d.image_id} alt={d.title} />
        ) : (
          <div
            className={`donation-art art-${(d.category || "").toLowerCase().replaceAll(" ", "-")}`}
          >
            <Utensils size={42} />
            <span>{d.category}</span>
          </div>
        )}
        <div className="donation-photo-badges">
          <Badge
            value={
              d.dietary_type === "NON_VEGETARIAN"
                ? "Non vegetarian"
                : d.dietary_type === "VEGAN"
                  ? "Vegan"
                  : "Vegetarian"
            }
            kind={d.dietary_type === "NON_VEGETARIAN" ? "warning" : "success"}
          />
          {d.match_score != null && (
            <span className="match-badge">
              {Math.round(d.match_score)}% match
            </span>
          )}
        </div>
      </Link>
      <div className="donation-card-body">
        <div className="donation-card-meta">
          <span>{d.category}</span>
          <Badge value={d.status} />
        </div>
        <Link to={`/app/donations/${d.id}`}>
          <h3>{d.title}</h3>
        </Link>
        <p className="donation-location">
          <MapPin size={14} />
          {d.city || "Location shared after acceptance"}
          {d.distance_km != null && <span>· {number(d.distance_km)} km</span>}
        </p>
        <div className="donation-quantities">
          <span>
            <Users size={16} />
            {number(d.servings)} servings
          </span>
          <span>{number(d.quantity_kg)} kg</span>
        </div>
        <div className="donation-card-footer">
          <span className={`expiry-label ${time.kind}`}>
            <Clock size={14} />
            {["COMPLETED", "CANCELLED"].includes(d.status)
              ? titleCase(d.status)
              : time.label}
          </span>
          <Link to={`/app/donations/${d.id}`}>View details</Link>
        </div>
      </div>
    </article>
  );
}
