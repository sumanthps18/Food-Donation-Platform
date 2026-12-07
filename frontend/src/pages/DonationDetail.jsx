import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { useApi } from "../hooks/useApi";
import { api, errorMessage } from "../lib/api";
import { date, number, titleCase } from "../lib/format";
import {
  Badge,
  EmptyState,
  ErrorState,
  Field,
  LocationMap,
  Modal,
  PageHeading,
  PrivateAsset,
  Spinner,
} from "../components/UI";

const beforePickup = [
  "AVAILABLE",
  "REQUESTED",
  "ACCEPTED",
  "VOLUNTEER_ASSIGNED",
  "VOLUNTEER_ACCEPTED",
];
const nextPickup = {
  VOLUNTEER_ASSIGNED: ["VOLUNTEER_ACCEPTED", "Accept pickup"],
  VOLUNTEER_ACCEPTED: ["PICKED_UP", "Confirm collection"],
  PICKED_UP: ["IN_TRANSIT", "Start delivery"],
  IN_TRANSIT: ["DELIVERED", "Mark delivered"],
};

export default function DonationDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const toast = useToast();
  const { data: d, loading, error, reload } = useApi(`/donations/${id}`);
  const reviews = useApi(
    "/reviews",
    { donation_id: id, page_size: 100 },
    d?.status === "COMPLETED",
  );
  const volunteers = useApi(
    "/volunteers",
    {},
    user.role === "ADMIN" && d?.status === "ACCEPTED" && d?.ngo_confirmed,
  );
  const ngos = useApi(
    "/admin/ngos",
    { verification_status: "VERIFIED", page_size: 100 },
    user.role === "ADMIN" && ["AVAILABLE", "REQUESTED"].includes(d?.status),
  );
  const [action, setAction] = useState(null);
  const [input, setInput] = useState("");
  const [rating, setRating] = useState("5");
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");
  const open = (config) => {
    setAction(config);
    setInput("");
    setActionError("");
  };
  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setActionError("");
    try {
      const payload = { ...action.body };
      if (action.field) payload[action.field] = input;
      if (action.review)
        Object.assign(payload, {
          donation_id: id,
          rating: Number(rating),
          comment: input,
        });
      await api.post(action.path, payload);
      setAction(null);
      reload();
      reviews.reload();
      toast(action.success || "Donation updated.");
    } catch (err) {
      setActionError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }
  if (loading) return <Spinner />;
  if (error) return <ErrorState message={error} retry={reload} />;
  if (!d) return null;
  const owner = d.donor_id === user.id;
  const receiver = d.ngo_id === user.id;
  const driver = d.volunteer_id === user.id;
  const admin = user.role === "ADMIN";
  const editable = owner && ["AVAILABLE", "REQUESTED"].includes(d.status);
  const myRequest = d.requests?.find((r) => r.ngo_id === user.id);
  const requestable =
    user.role === "NGO" &&
    user.profile?.verification_status === "VERIFIED" &&
    ["AVAILABLE", "REQUESTED"].includes(d.status) &&
    !myRequest;
  const reasonAction = (title, path) =>
    open({
      title,
      path,
      field: "reason",
      label: "Reason",
      required: true,
      min: 5,
    });
  const actionButton = (title, path, body = {}) => (
    <button
      className="btn btn-primary"
      onClick={() => open({ title, path, body })}
    >
      {title}
    </button>
  );
  return (
    <>
      <Link
        className="text-link"
        to={user.role === "VOLUNTEER" ? "/app/pickups" : "/app/donations"}
      >
        Back to {user.role === "VOLUNTEER" ? "pickup tasks" : "donations"}
      </Link>
      <PageHeading
        eyebrow={d.category}
        title={d.title}
        description={`${d.city} · Shared ${date(d.created_at)}`}
        action={<Badge value={d.status} />}
      />
      <div className="detail-grid">
        <div className="detail-main">
          <section className="panel donation-overview">
            {d.image_id && (
              <PrivateAsset
                id={d.image_id}
                alt={d.title}
                className="detail-photo"
              />
            )}
            <div className="detail-metrics">
              <div>
                <strong>{number(d.servings)}</strong>
                <span>servings</span>
              </div>
              <div>
                <strong>{number(d.quantity_kg)} kg</strong>
                <span>food to share</span>
              </div>
              <div>
                <Badge value={d.dietary_type} />
                <span>{d.food_type}</span>
              </div>
            </div>
            <h2>About this food</h2>
            <p className="preserve-lines">
              {d.description || "The donor has not added more details."}
            </p>
            <dl className="details-list">
              <div>
                <dt>Prepared</dt>
                <dd>{date(d.prepared_at)}</dd>
              </div>
              <div>
                <dt>Consume before</dt>
                <dd>{date(d.expires_at)}</dd>
              </div>
              <div>
                <dt>Pickup window</dt>
                <dd>
                  {date(d.pickup_start)} – {date(d.pickup_end)}
                </dd>
              </div>
              <div>
                <dt>Declared allergens</dt>
                <dd>
                  {d.allergens?.length
                    ? d.allergens.join(", ")
                    : "None declared. Confirm with the donor if needed."}
                </dd>
              </div>
            </dl>
            {d.safety_confirmed && (
              <p className="alert alert-info">
                The donor has confirmed safe storage and accurate food details.
              </p>
            )}
            {d.special_instructions && (
              <>
                <h3>Pickup instructions</h3>
                <p className="preserve-lines">{d.special_instructions}</p>
              </>
            )}
            {d.cancellation_reason && (
              <p className="alert alert-warning">
                Cancellation reason: {d.cancellation_reason}
              </p>
            )}
          </section>
          <section className="panel">
            <h2>Pickup and destination</h2>
            <LocationMap
              latitude={d.latitude}
              longitude={d.longitude}
              label="Pickup location"
              address={d.pickup_address}
            />
            {d.ngo?.profile?.address && (
              <div className="destination">
                <LocationMap
                  latitude={d.ngo.profile.latitude}
                  longitude={d.ngo.profile.longitude}
                  label={
                    d.ngo.profile.organization_name || "Receiving organization"
                  }
                  address={d.ngo.profile.address}
                />
                <p>{d.ngo.profile.address}</p>
              </div>
            )}
          </section>
          {(owner || admin) && d.requests?.length > 0 && (
            <section className="panel">
              <h2>Community requests</h2>
              <div className="stack-list">
                {d.requests.map((request) => (
                  <article className="list-item" key={request.id}>
                    <div>
                      <strong>
                        {request.ngo?.profile?.organization_name ||
                          request.ngo?.name}
                      </strong>
                      <p className="preserve-lines">
                        {request.message || "No message added."}
                      </p>
                      <span className="muted text-small">
                        {date(request.created_at)}
                      </span>
                    </div>
                    <div className="item-actions">
                      <Badge value={request.status} />
                      {request.status === "PENDING" &&
                        d.status === "REQUESTED" && (
                          <button
                            className="btn btn-small btn-primary"
                            onClick={() =>
                              open({
                                title: "Accept this NGO request?",
                                path: `/donations/${id}/accept`,
                                body: { request_id: request.id },
                                description:
                                  "The other requests will be declined and a volunteer can arrange collection.",
                              })
                            }
                          >
                            Accept request
                          </button>
                        )}
                    </div>
                  </article>
                ))}
              </div>
            </section>
          )}
          {d.events?.length > 0 && (
            <section className="panel">
              <h2>Donation journey</h2>
              <ol className="timeline">
                {d.events.map((event) => (
                  <li key={event.id}>
                    <strong>{titleCase(event.action)}</strong>
                    <span>{date(event.created_at)}</span>
                    {event.details?.reason && <p>{event.details.reason}</p>}
                  </li>
                ))}
              </ol>
            </section>
          )}
          {d.status === "COMPLETED" && (
            <section className="panel">
              <h2>Community feedback</h2>
              {reviews.loading ? (
                <Spinner />
              ) : reviews.error ? (
                <ErrorState message={reviews.error} retry={reviews.reload} />
              ) : reviews.data?.items?.length ? (
                <div className="stack-list">
                  {reviews.data.items.map((review) => (
                    <article className="list-item" key={review.id}>
                      <div>
                        <strong>{review.rating} / 5</strong>
                        <p className="preserve-lines">{review.comment}</p>
                        <small>{date(review.created_at)}</small>
                      </div>
                    </article>
                  ))}
                </div>
              ) : (
                <p>No feedback yet.</p>
              )}
              {(owner || receiver) &&
                reviews.data &&
                !reviews.data.items.some((r) => r.reviewer_id === user.id) && (
                  <button
                    className="btn btn-outline"
                    onClick={() =>
                      open({
                        title: "Share feedback",
                        path: "/reviews",
                        review: true,
                      })
                    }
                  >
                    Leave a review
                  </button>
                )}
            </section>
          )}
        </div>
        <aside className="detail-side">
          <section className="panel">
            <h2>Next steps</h2>
            <div className="action-stack">
              {editable && (
                <Link
                  className="btn btn-outline"
                  to={`/app/donations/${id}/edit`}
                >
                  Edit donation
                </Link>
              )}
              {requestable && (
                <button
                  className="btn btn-primary"
                  onClick={() =>
                    open({
                      title: "Request this donation",
                      path: `/donations/${id}/requests`,
                      field: "message",
                      label: "Message to the donor (optional)",
                      success: "Your request has been sent to the donor.",
                    })
                  }
                >
                  Request donation
                </button>
              )}
              {myRequest && (
                <p>
                  Your request: <Badge value={myRequest.status} />
                </p>
              )}
              {receiver &&
                d.status === "ACCEPTED" &&
                !d.ngo_confirmed &&
                actionButton(
                  "Confirm assigned donation",
                  `/donations/${id}/confirm`,
                )}
              {user.role === "NGO" &&
                ((myRequest?.status === "PENDING" &&
                  d.status === "REQUESTED") ||
                  (receiver &&
                    [
                      "ACCEPTED",
                      "VOLUNTEER_ASSIGNED",
                      "VOLUNTEER_ACCEPTED",
                    ].includes(d.status))) && (
                  <button
                    className="btn btn-outline"
                    onClick={() =>
                      reasonAction(
                        "Withdraw from this donation",
                        `/donations/${id}/reject`,
                      )
                    }
                  >
                    Withdraw donation request
                  </button>
                )}
              {user.role === "VOLUNTEER" &&
                d.status === "ACCEPTED" &&
                d.ngo_confirmed &&
                actionButton("Claim pickup", `/pickups/${id}/claim`)}
              {driver &&
                nextPickup[d.status] &&
                actionButton(
                  nextPickup[d.status][1],
                  `/pickups/${id}/transition`,
                  { status: nextPickup[d.status][0] },
                )}
              {(driver || admin) &&
                ["VOLUNTEER_ASSIGNED", "VOLUNTEER_ACCEPTED"].includes(
                  d.status,
                ) && (
                  <button
                    className="btn btn-outline"
                    onClick={() =>
                      reasonAction("Release pickup", `/pickups/${id}/cancel`)
                    }
                  >
                    Release pickup
                  </button>
                )}
              {(receiver || admin) &&
                d.status === "DELIVERED" &&
                actionButton(
                  "Confirm food received",
                  `/donations/${id}/complete`,
                )}
              {admin && ["AVAILABLE", "REQUESTED"].includes(d.status) && (
                <button
                  className="btn btn-outline"
                  disabled={!ngos.data?.items?.some((n) => n.is_active)}
                  onClick={() =>
                    open({
                      title: "Offer donation to an NGO",
                      path: `/admin/donations/${id}/assign-ngo`,
                      field: "ngo_id",
                      label: "Receiving NGO",
                      options: ngos.data.items
                        .filter((n) => n.is_active)
                        .map((n) => [n.id, n.profile.organization_name]),
                      required: true,
                      description:
                        "The NGO must confirm before a volunteer can collect this donation.",
                    })
                  }
                >
                  Assign an NGO
                </button>
              )}
              {admin && d.status === "ACCEPTED" && d.ngo_confirmed && (
                <button
                  className="btn btn-outline"
                  disabled={!volunteers.data?.items?.length}
                  onClick={() =>
                    open({
                      title: "Assign a volunteer",
                      path: `/pickups/${id}/assign`,
                      field: "volunteer_id",
                      label: "Volunteer",
                      options: volunteers.data.items.map((v) => [
                        v.id,
                        `${v.name} · ${v.profile.city}`,
                      ]),
                      required: true,
                    })
                  }
                >
                  Assign volunteer
                </button>
              )}
              {(owner || admin) && beforePickup.includes(d.status) && (
                <button
                  className="btn btn-danger"
                  onClick={() =>
                    reasonAction(
                      "Cancel this donation",
                      `/donations/${id}/cancel`,
                    )
                  }
                >
                  Cancel donation
                </button>
              )}
              {ngos.error && (
                <ErrorState message={ngos.error} retry={ngos.reload} />
              )}
              {volunteers.error && (
                <ErrorState
                  message={volunteers.error}
                  retry={volunteers.reload}
                />
              )}
              {d.status === "ACCEPTED" && d.ngo_confirmed && (
                <p>Waiting for a volunteer to accept collection.</p>
              )}
              {d.status === "DELIVERED" && !receiver && !admin && (
                <p>Waiting for the receiving NGO to confirm receipt.</p>
              )}
              {["COMPLETED", "CANCELLED", "EXPIRED"].includes(d.status) && (
                <p>This donation is {titleCase(d.status).toLowerCase()}.</p>
              )}
              {user.role === "NGO" &&
                user.profile?.verification_status !== "VERIFIED" && (
                  <p>
                    Complete NGO verification before requesting food.{" "}
                    <Link className="text-link" to="/app/profile">
                      View profile
                    </Link>
                  </p>
                )}
              <Link
                className="text-link"
                to={`/app/complaints?donation_id=${id}`}
              >
                Report an issue
              </Link>
            </div>
          </section>
          <section className="panel">
            <h2>People making it happen</h2>
            {[
              ["Donor", d.donor],
              ["Receiving NGO", d.ngo],
              ["Volunteer", d.volunteer],
            ]
              .filter(([, person]) => person)
              .map(([label, person]) => (
                <div className="participant" key={label}>
                  <span>{label}</span>
                  <strong>
                    {person.profile?.organization_name || person.name}
                  </strong>
                  {person.phone && (
                    <a href={`tel:${person.phone}`}>{person.phone}</a>
                  )}
                </div>
              ))}
          </section>
        </aside>
      </div>
      {action && (
        <Modal
          title={action.title}
          onClose={() => {
            if (!busy) setAction(null);
          }}
        >
          <form onSubmit={submit}>
            {action.description && <p>{action.description}</p>}
            {actionError && (
              <div className="alert alert-danger" role="alert">
                {actionError}
              </div>
            )}
            {action.field && (
              <Field label={action.label}>
                {action.options ? (
                  <select
                    required
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                  >
                    <option value="">Choose an option</option>
                    {action.options.map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                ) : (
                  <textarea
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    required={action.required}
                    minLength={action.min}
                    maxLength={2000}
                    rows={4}
                  />
                )}
              </Field>
            )}
            {action.review && (
              <>
                <Field label="Rating">
                  <select
                    value={rating}
                    onChange={(e) => setRating(e.target.value)}
                  >
                    {[5, 4, 3, 2, 1].map((r) => (
                      <option key={r} value={r}>
                        {r} / 5
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label="Your experience (optional)">
                  <textarea
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    maxLength={2000}
                    rows={4}
                  />
                </Field>
              </>
            )}
            <div className="modal-actions">
              <button
                type="button"
                className="btn btn-outline"
                disabled={busy}
                onClick={() => setAction(null)}
              >
                Go back
              </button>
              <button className="btn btn-primary" disabled={busy}>
                {busy ? "Saving…" : "Confirm"}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}
