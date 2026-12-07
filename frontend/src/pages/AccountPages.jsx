import { useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { useApi } from "../hooks/useApi";
import { api, errorMessage, uploadFile } from "../lib/api";
import ProfileFields, {
  emptyProfile,
  normalizeProfile,
} from "../components/ProfileFields";
import DonationCard from "../components/DonationCard";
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

export function Pickups() {
  const { user } = useAuth();
  const [search, setSearch] = useSearchParams();
  const mine = search.get("tab") === "mine";
  const [page, setPage] = useState(1);
  const { data, loading, error, reload } = useApi("/pickups", {
    mine,
    page,
    page_size: 12,
  });
  return (
    <>
      <PageHeading
        eyebrow="MAKE THE CONNECTION"
        title={user.role === "ADMIN" ? "Pickup operations" : "Pickup tasks"}
        description="Open a task to coordinate collection, delivery, and handover."
      />
      {user.role === "VOLUNTEER" && (
        <div className="tabs">
          {[
            [false, "Available pickups"],
            [true, "My pickups"],
          ].map(([value, label]) => (
            <button
              key={label}
              className={mine === value ? "active" : ""}
              onClick={() => {
                setSearch(value ? { tab: "mine" } : {});
                setPage(1);
              }}
            >
              {label}
            </button>
          ))}
        </div>
      )}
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
              mine ? "No pickup tasks yet" : "No available pickups right now"
            }
            description="Food appears here once a donor and NGO agree on a handover."
          />
        </div>
      )}
    </>
  );
}

export function Profile() {
  const { user, setUser } = useAuth();
  const toast = useToast();
  const [name, setName] = useState(user.name);
  const [phone, setPhone] = useState(user.phone || "");
  const [profile, setProfile] = useState(() =>
    Object.fromEntries(
      Object.entries(emptyProfile(user.role)).map(([key, value]) => [
        key,
        user.profile?.[key] ?? value,
      ]),
    ),
  );
  const [document, setDocument] = useState(null);
  const [documentId, setDocumentId] = useState(null);
  const documentInput = useRef(null);
  const rating = useApi(
    `/reviews/summary/${user.id}`,
    {},
    ["NGO", "VOLUNTEER"].includes(user.role),
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const payload = { name, phone };
      if (user.role !== "ADMIN") payload.profile = normalizeProfile(profile);
      if (document) {
        payload.profile.verification_document_id =
          documentId || (await uploadFile(document, "VERIFICATION")).id;
        setDocumentId(payload.profile.verification_document_id);
      }
      const { data } = await api.patch("/users/me", payload);
      setUser(data);
      setDocument(null);
      setDocumentId(null);
      if (documentInput.current) documentInput.current.value = "";
      toast("Your profile has been updated.");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageHeading
        eyebrow="YOUR PLACE IN THE COMMUNITY"
        title="My profile"
        description="Keep your contact and location details up to date for easier coordination."
      />
      {rating.data && (
        <section className="panel">
          <h2>Community rating</h2>
          <p>
            {rating.data.total
              ? `${rating.data.average_rating} / 5 from ${rating.data.total} completed donation review${rating.data.total === 1 ? "" : "s"}`
              : "Feedback will appear after your first reviewed donation."}
          </p>
        </section>
      )}
      <form onSubmit={submit} className="panel workspace-form">
        {error && (
          <div className="alert alert-danger" role="alert">
            {error}
          </div>
        )}
        <div className="form-grid">
          <Field label="Full name">
            <input
              required
              minLength={2}
              maxLength={100}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </Field>
          <Field label="Email address">
            <input type="email" value={user.email} disabled />
          </Field>
          <Field label="Phone number">
            <input
              type="tel"
              required
              minLength={8}
              maxLength={20}
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
            />
          </Field>
          <Field label="Role">
            <input value={user.role} disabled />
          </Field>
        </div>
        {user.role !== "ADMIN" && (
          <ProfileFields
            role={user.role}
            value={profile}
            onChange={setProfile}
          />
        )}
        {user.role === "NGO" && (
          <section className="profile-verification">
            <h2>Organization verification</h2>
            <Badge value={user.profile?.verification_status} />
            {user.profile?.verification_reason && (
              <p className="alert alert-warning">
                {user.profile.verification_reason}
              </p>
            )}
            {user.profile?.verification_document_id && (
              <PrivateAsset
                id={user.profile.verification_document_id}
                download
              />
            )}
            <Field
              label="Upload verification document"
              hint="PDF, JPG, PNG, or WebP up to 5 MB. Updating verification details may require a fresh review."
            >
              <input
                ref={documentInput}
                type="file"
                accept=".pdf,.jpg,.jpeg,.png,.webp"
                onChange={(e) => {
                  setDocument(e.target.files?.[0] || null);
                  setDocumentId(null);
                }}
              />
            </Field>
          </section>
        )}
        <div className="form-actions">
          <button className="btn btn-primary" disabled={busy}>
            {busy ? "Saving…" : "Save profile"}
          </button>
        </div>
      </form>
    </>
  );
}
