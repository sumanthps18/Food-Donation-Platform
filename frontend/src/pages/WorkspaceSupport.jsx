import { useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  Bell,
  CheckCheck,
  Heart,
  Leaf,
  Truck,
  Users,
  Utensils,
} from "lucide-react";
import { api, errorMessage, uploadFile } from "../lib/api";
import { useApi } from "../hooks/useApi";
import { useToast } from "../context/ToastContext";
import {
  Badge,
  EmptyState,
  ErrorState,
  Field,
  PageHeading,
  Pagination,
  PrivateAsset,
  Spinner,
} from "../components/UI";
import { date, number, titleCase } from "../lib/format";

export function Notifications() {
  const [page, setPage] = useState(1);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const { data, loading, error, reload } = useApi("/notifications", {
    page,
    page_size: 20,
  });
  const markRead = async (id) => {
    setBusy(true);
    try {
      if (id) await api.patch(`/notifications/${id}/read`);
      else await api.post("/notifications/read-all");
      reload();
      window.dispatchEvent(new Event("notifications-updated"));
    } catch (failure) {
      toast(errorMessage(failure), "error");
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <PageHeading
        eyebrow="STAY CONNECTED"
        title="Your notifications"
        description="Updates on your donations, pickups, and community activity."
        action={
          <button
            className="btn btn-outline"
            disabled={busy || !data?.unread_count}
            onClick={() => markRead()}
          >
            <CheckCheck size={18} /> Mark all as read
          </button>
        }
      />
      {loading ? (
        <Spinner />
      ) : error ? (
        <ErrorState message={error} retry={reload} />
      ) : (
        <>
          <p className="muted" aria-live="polite">
            {number(data?.unread_count || 0)} unread notifications
          </p>
          {data?.items?.length ? (
            <div className="panel stack-list">
              {data.items.map((item) => (
                <article className="list-item" key={item.id}>
                  <Bell size={20} aria-hidden="true" />
                  <div>
                    <h3>{item.title}</h3>
                    <p>{item.message}</p>
                    <small className="muted">
                      {date(item.created_at)} ·{" "}
                      {titleCase(item.notification_type)}
                    </small>
                  </div>
                  {!item.is_read && (
                    <button
                      className="btn btn-small btn-outline"
                      disabled={busy}
                      onClick={() => markRead(item.id)}
                      aria-label={`Mark ${item.title} as read`}
                    >
                      Mark as read
                    </button>
                  )}
                </article>
              ))}
            </div>
          ) : (
            <EmptyState
              title="You're all caught up"
              description="Your next donation or pickup update will appear here."
            />
          )}
          <Pagination
            page={page}
            total={data?.total || 0}
            pageSize={20}
            onChange={setPage}
          />
        </>
      )}
    </>
  );
}

const reportCategories = [
  "FOOD_QUALITY",
  "PICKUP_ISSUE",
  "VOLUNTEER_ISSUE",
  "NGO_ISSUE",
  "DONOR_ISSUE",
  "FAKE_DONATION",
  "OTHER",
];

export function Complaints() {
  const toast = useToast();
  const [search] = useSearchParams();
  const [page, setPage] = useState(1);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [file, setFile] = useState(null);
  const [attachmentId, setAttachmentId] = useState(null);
  const fileInput = useRef(null);
  const [form, setForm] = useState(() => ({
    category: "FOOD_QUALITY",
    description: "",
    donation_id: search.get("donation_id") || "",
  }));
  const reports = useApi("/complaints", { page, page_size: 12 });
  const donations = useApi("/donations", { mine: true, page_size: 100 });
  const selectedDonation = useApi(
    `/donations/${form.donation_id}`,
    {},
    Boolean(form.donation_id) &&
      !donations.data?.items?.some((item) => item.id === form.donation_id),
  );
  const donationOptions = [
    ...(donations.data?.items || []),
    ...(selectedDonation.data?.id &&
    !donations.data?.items?.some((item) => item.id === selectedDonation.data.id)
      ? [selectedDonation.data]
      : []),
  ];
  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      let imageId = attachmentId;
      if (file && !imageId) {
        imageId = (await uploadFile(file, "COMPLAINT")).id;
        setAttachmentId(imageId);
      }
      await api.post("/complaints", {
        ...form,
        donation_id: form.donation_id || null,
        image_id: imageId,
      });
      setForm({ category: "FOOD_QUALITY", description: "", donation_id: "" });
      setFile(null);
      setAttachmentId(null);
      if (fileInput.current) fileInput.current.value = "";
      setPage(1);
      reports.reload();
      toast("Your report has been sent to the platform administrators.");
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <PageHeading
        eyebrow="WE'RE HERE TO HELP"
        title="Support & reports"
        description="Tell us about a food, pickup, or community issue. Your report is visible to you and the administrators."
      />
      <section className="panel">
        <h2>Report an issue</h2>
        <form onSubmit={submit}>
          <div className="form-grid">
            <Field label="Issue category">
              <select
                value={form.category}
                onChange={(event) =>
                  setForm({ ...form, category: event.target.value })
                }
              >
                {reportCategories.map((category) => (
                  <option value={category} key={category}>
                    {titleCase(category)}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Related donation (optional)">
              <select
                value={form.donation_id}
                onChange={(event) =>
                  setForm({ ...form, donation_id: event.target.value })
                }
              >
                <option value="">General community report</option>
                {donationOptions.map((donation) => (
                  <option value={donation.id} key={donation.id}>
                    {donation.title} · {titleCase(donation.status)}
                  </option>
                ))}
              </select>
            </Field>
          </div>
          {donations.error && (
            <p className="muted">
              Your donations could not be loaded. You can still submit a general
              report.
            </p>
          )}
          <Field
            label="What happened?"
            hint="Include relevant details so our team can follow up."
          >
            <textarea
              required
              minLength={10}
              maxLength={5000}
              rows={5}
              value={form.description}
              onChange={(event) =>
                setForm({ ...form, description: event.target.value })
              }
            />
          </Field>
          <Field
            label="Photo (optional)"
            hint="JPEG, PNG, or WebP. Maximum 5 MB."
          >
            <input
              ref={fileInput}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={(event) => {
                setFile(event.target.files[0] || null);
                setAttachmentId(null);
              }}
            />
          </Field>
          {error && (
            <p className="alert alert-danger" role="alert">
              {error}
            </p>
          )}
          <div className="form-actions">
            <button className="btn btn-primary" disabled={busy}>
              {busy ? "Sending report…" : "Submit report"}
            </button>
          </div>
        </form>
      </section>
      <section className="recent-section">
        <h2>Your reports</h2>
        {reports.loading ? (
          <Spinner />
        ) : reports.error ? (
          <ErrorState message={reports.error} retry={reports.reload} />
        ) : reports.data?.items?.length ? (
          <>
            <div className="stack-list">
              {reports.data.items.map((report) => (
                <article key={report.id} className="panel">
                  <div className="section-row">
                    <h3>{titleCase(report.category)}</h3>
                    <Badge value={report.status} />
                  </div>
                  <p style={{ whiteSpace: "pre-wrap" }}>{report.description}</p>
                  {report.donation_id && (
                    <p>
                      <Link
                        className="text-link"
                        to={`/app/donations/${report.donation_id}`}
                      >
                        View related donation
                      </Link>
                    </p>
                  )}
                  {report.image_id && (
                    <PrivateAsset id={report.image_id} download />
                  )}
                  {report.admin_response && (
                    <div className="alert alert-info">
                      <div>
                        <strong>Administrator response</strong>
                        <p style={{ whiteSpace: "pre-wrap" }}>
                          {report.admin_response}
                        </p>
                      </div>
                    </div>
                  )}
                  <small className="muted">
                    Submitted {date(report.created_at)}
                  </small>
                </article>
              ))}
            </div>
            <Pagination
              page={page}
              total={reports.data.total}
              onChange={setPage}
            />
          </>
        ) : (
          <EmptyState
            title="No reports yet"
            description="Reports you submit and updates from the team will appear here."
          />
        )}
      </section>
    </>
  );
}

const impactMetrics = [
  ["meals_donated", "Meals shared", Heart],
  ["food_distributed_kg", "Food distributed (kg)", Leaf],
  ["completed_pickups", "Completed pickups", Truck],
  ["ngos_helped", "NGOs supported", Users],
  ["total_donations", "Donations posted", Utensils],
  ["volunteers", "Active volunteers", Users],
];

export function Impact() {
  const { data, loading, error, reload } = useApi("/impact");
  return (
    <>
      <PageHeading
        eyebrow="GOOD THAT ADDS UP"
        title="Our shared impact"
        description="Every completed rescue brings good food to a community that can use it."
      />
      {loading ? (
        <Spinner />
      ) : error ? (
        <ErrorState message={error} retry={reload} />
      ) : (
        <>
          <div className="stats-grid">
            {impactMetrics.map(([key, label, Icon], index) => (
              <article className={`stat-card stat-${index % 4}`} key={key}>
                <div>
                  <span>{label}</span>
                  <span className="stat-icon">
                    <Icon size={20} />
                  </span>
                </div>
                <strong>{number(data?.[key] || 0)}</strong>
              </article>
            ))}
          </div>
          <section className="panel">
            <h2>
              {number(data?.food_waste_prevented_kg || 0)} kg of food put to
              good use
            </h2>
            <p>
              Meals, food weight, supported NGOs, and completed pickups are
              counted after the receiving NGO confirms completion. Donation
              totals include all posted donations; active volunteers are
              currently active accounts.
            </p>
            <p className="muted">
              These figures reflect recorded platform activity. Food quantities
              and servings are provided by donors.
            </p>
            <Link className="btn btn-outline" to="/food-safety">
              Share food safely
            </Link>
          </section>
        </>
      )}
    </>
  );
}
