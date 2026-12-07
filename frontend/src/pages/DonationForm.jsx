import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { useApi } from "../hooks/useApi";
import { api, errorMessage, uploadFile } from "../lib/api";
import { localDateTime } from "../lib/format";
import { ClientValidationError } from "../lib/validation";
import { Field, PageHeading, Spinner, ErrorState } from "../components/UI";

const dateFields = ["prepared_at", "expires_at", "pickup_start", "pickup_end"];
export function donationPayload(values) {
  const payload = {
    ...values,
    allergens: values.allergens
      .split(",")
      .map((v) => v.trim())
      .filter(Boolean),
  };
  for (const key of ["quantity_kg", "servings", "latitude", "longitude"]) {
    if (payload[key] === "" || !Number.isFinite(Number(payload[key])))
      throw new ClientValidationError(
        "Enter valid quantities and pickup coordinates.",
      );
    payload[key] = Number(payload[key]);
  }
  if (
    payload.quantity_kg <= 0 ||
    !Number.isInteger(payload.servings) ||
    payload.servings < 1
  )
    throw new ClientValidationError(
      "Enter a positive food weight and a whole number of servings.",
    );
  for (const key of dateFields) {
    const timestamp = new Date(payload[key]);
    if (!Number.isFinite(timestamp.getTime()))
      throw new ClientValidationError(
        "Provide all preparation, pickup and consume-before times.",
      );
    payload[key] = timestamp.toISOString();
  }
  const times = Object.fromEntries(
    dateFields.map((key) => [key, new Date(payload[key]).getTime()]),
  );
  if (times.prepared_at > Date.now())
    throw new ClientValidationError(
      "Preparation time cannot be in the future.",
    );
  if (times.expires_at <= Date.now() || times.pickup_end <= Date.now())
    throw new ClientValidationError(
      "The pickup window and consume-before time must end in the future.",
    );
  if (!(
    times.prepared_at <= times.pickup_start &&
    times.pickup_start < times.pickup_end &&
    times.pickup_end <= times.expires_at
  ))
    throw new ClientValidationError(
      "Pickup must start after preparation and finish before the consume-before time.",
    );
  if (!payload.safety_confirmed)
    throw new ClientValidationError(
      "Confirm the food details and safe handling before publishing.",
    );
  return payload;
}
export default function DonationForm() {
  const { id } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const existing = useApi(`/donations/${id}`, {}, Boolean(id));
  const categories = useApi("/categories");
  const [values, setValues] = useState(() => ({
    title: "",
    category: "",
    food_type: "Freshly prepared",
    quantity_kg: "",
    servings: "",
    dietary_type: "VEGETARIAN",
    prepared_at: localDateTime(),
    pickup_start: localDateTime(),
    pickup_end: localDateTime(Date.now() + 2 * 3600000),
    expires_at: localDateTime(Date.now() + 3 * 3600000),
    description: "",
    pickup_address: user.profile?.address || "",
    city: user.profile?.city || "",
    latitude: user.profile?.latitude ?? "",
    longitude: user.profile?.longitude ?? "",
    image_id: null,
    special_instructions: "",
    allergens: "",
    safety_confirmed: false,
  }));
  const [file, setFile] = useState(null);
  const [uploadedImageId, setUploadedImageId] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!existing.data) return;
    const data = existing.data;
    setValues((previous) =>
      Object.fromEntries(
        Object.keys(previous).map((key) => [
          key,
          dateFields.includes(key)
            ? localDateTime(data[key])
            : key === "allergens"
              ? (data[key] || []).join(", ")
              : (data[key] ?? previous[key]),
        ]),
      ),
    );
  }, [existing.data]);
  const set = (key, value) =>
    setValues((previous) => ({ ...previous, [key]: value }));
  const input = (key, label, type = "text", props = {}) => (
    <Field label={label}>
      <input
        type={type}
        value={values[key]}
        onChange={(e) => set(key, e.target.value)}
        required
        {...props}
      />
    </Field>
  );
  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const payload = donationPayload(values);
      if (file) {
        payload.image_id =
          uploadedImageId || (await uploadFile(file, "FOOD_IMAGE")).id;
        setUploadedImageId(payload.image_id);
      }
      const response = id
        ? await api.patch(`/donations/${id}`, payload)
        : await api.post("/donations", payload);
      toast(
        id
          ? "Donation updated."
          : "Your donation is ready to find a community.",
      );
      navigate(`/app/donations/${response.data.id}`);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }
  if (existing.loading) return <Spinner />;
  if (existing.error)
    return <ErrorState message={existing.error} retry={existing.reload} />;
  if (
    id &&
    existing.data &&
    (existing.data.donor_id !== user.id ||
      !["AVAILABLE", "REQUESTED"].includes(existing.data.status))
  )
    return <ErrorState message="This donation can no longer be edited." />;
  return (
    <>
      <PageHeading
        eyebrow="TURN SURPLUS INTO POSSIBILITY"
        title={id ? "Edit donation" : "Share your extra food"}
        description="Accurate details help communities arrange a safe, timely pickup."
      />
      <form className="panel workspace-form" onSubmit={submit}>
        {error && (
          <div className="alert alert-danger" role="alert">
            {error}
          </div>
        )}
        <h2>What are you sharing?</h2>
        <div className="form-grid">
          {input("title", "Donation title", "text", {
            minLength: 3,
            maxLength: 180,
          })}
          <Field label="Food category">
            <select
              value={values.category}
              onChange={(e) => set("category", e.target.value)}
              required
            >
              <option value="">Choose a category</option>
              {categories.data?.map((c) => (
                <option key={c.id}>{c.name}</option>
              ))}
            </select>
          </Field>
          {input("food_type", "Food description", "text", {
            maxLength: 80,
            placeholder: "Freshly prepared, sealed packs…",
          })}
          <Field label="Dietary type">
            <select
              value={values.dietary_type}
              onChange={(e) => set("dietary_type", e.target.value)}
            >
              <option value="VEGETARIAN">Vegetarian</option>
              <option value="VEGAN">Vegan</option>
              <option value="NON_VEGETARIAN">Non vegetarian</option>
            </select>
          </Field>
          {input("quantity_kg", "Quantity (kg)", "number", {
            min: 0.01,
            max: 100000,
            step: "any",
          })}
          {input("servings", "Servings", "number", { min: 1, max: 100000 })}
        </div>
        {categories.error && (
          <ErrorState message={categories.error} retry={categories.reload} />
        )}
        <Field label="Food details">
          <textarea
            value={values.description}
            onChange={(e) => set("description", e.target.value)}
            rows={3}
            maxLength={5000}
          />
        </Field>
        <Field
          label="Allergens"
          hint="Separate allergens with commas. List all known allergens."
        >
          <input
            value={values.allergens}
            onChange={(e) => set("allergens", e.target.value)}
            placeholder="Milk, wheat, peanuts"
          />
        </Field>
        <Field
          label={id ? "Replace food photo (optional)" : "Food photo (optional)"}
          hint="JPG, PNG, or WebP, up to 5 MB."
        >
          <input
            type="file"
            accept="image/jpeg,image/png,image/webp"
            onChange={(e) => {
              setFile(e.target.files?.[0] || null);
              setUploadedImageId(null);
            }}
          />
        </Field>
        <h2>Timing and pickup</h2>
        <p className="field-hint">
          Times use your device's local timezone. Pickup must finish before the
          consume-before time.
        </p>
        <div className="form-grid">
          {input("prepared_at", "Prepared at", "datetime-local")}
          {input("expires_at", "Consume before", "datetime-local")}
          {input("pickup_start", "Pickup window starts", "datetime-local")}
          {input("pickup_end", "Pickup window ends", "datetime-local")}
          {input("pickup_address", "Pickup address", "text", {
            minLength: 5,
            maxLength: 1000,
          })}
          {input("city", "City", "text", { minLength: 2, maxLength: 100 })}
          {input("latitude", "Latitude", "number", {
            min: -90,
            max: 90,
            step: "any",
          })}
          {input("longitude", "Longitude", "number", {
            min: -180,
            max: 180,
            step: "any",
          })}
        </div>
        <Field label="Pickup instructions">
          <textarea
            value={values.special_instructions}
            onChange={(e) => set("special_instructions", e.target.value)}
            rows={3}
            maxLength={2000}
          />
        </Field>
        <div className="alert alert-warning">
          <div>
            <strong>A safe donation starts with accurate details.</strong>
            <p>
              Do not donate spoiled or contaminated food. Provide the actual
              preparation time and a realistic consume-before time, package food
              securely, and declare known allergens.{" "}
              <Link to="/food-safety" target="_blank" rel="noreferrer">
                Read the food safety principles
              </Link>
              .
            </p>
          </div>
        </div>
        <label className="check-label">
          <input
            type="checkbox"
            required
            checked={values.safety_confirmed}
            onChange={(e) => set("safety_confirmed", e.target.checked)}
          />
          I confirm the food is suitable for sharing, safely stored and
          packaged, and the details are accurate.
        </label>
        <div className="form-actions">
          <Link
            className="btn btn-outline"
            to={id ? `/app/donations/${id}` : "/app/donations"}
          >
            Cancel
          </Link>
          <button
            className="btn btn-primary"
            disabled={busy || categories.loading || !categories.data?.length}
          >
            {busy ? "Saving…" : id ? "Save changes" : "Publish donation"}
          </button>
        </div>
      </form>
    </>
  );
}
