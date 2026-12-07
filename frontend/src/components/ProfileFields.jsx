import { Field, ErrorState } from "./UI";
import { CATEGORIES } from "../lib/format";
import { useApi } from "../hooks/useApi";
import { ClientValidationError } from "../lib/validation";
export const emptyProfile = (role) => ({
  address: "",
  city: "",
  latitude: "",
  longitude: "",
  ...(role !== "DONOR" ? { district: "" } : {}),
  ...(role === "NGO"
    ? {
        organization_name: "",
        registration_number: "",
        contact_person: "",
        state: "",
        pincode: "",
        description: "",
        daily_capacity: 100,
        required_categories: [],
      }
    : role === "VOLUNTEER"
      ? { vehicle_type: "Bicycle", availability: "Weekends", service_area: "" }
      : { organization_name: "" }),
});
export function normalizeProfile(profile) {
  const value = { ...profile };
  for (const key of ["latitude", "longitude"])
    value[key] =
      value[key] === "" || value[key] == null ? null : Number(value[key]);
  if ((value.latitude == null) !== (value.longitude == null))
    throw new ClientValidationError("Provide both latitude and longitude, or leave both empty.");
  if (value.latitude != null && (!Number.isFinite(value.latitude) || !Number.isFinite(value.longitude) || Math.abs(value.latitude) > 90 || Math.abs(value.longitude) > 180))
    throw new ClientValidationError("Enter valid latitude and longitude coordinates.");
  if ("daily_capacity" in value)
    value.daily_capacity = Number(value.daily_capacity);
  return value;
}
export default function ProfileFields({
  role,
  value,
  onChange,
  requireLocation = false,
}) {
  const catalog = useApi("/categories", {}, role === "NGO");
  const categories = [...new Set([...(Array.isArray(catalog.data) ? catalog.data.map(category => category.name) : CATEGORIES), ...(value.required_categories || [])])];
  const set = (key, v) => onChange({ ...value, [key]: v });
  const input = (name, label, required = false, type = "text", props = {}) => (
    <Field label={label} key={name}>
      <input
        type={type}
        value={value[name] ?? ""}
        onChange={(e) => set(name, e.target.value)}
        required={required}
        {...props}
      />
    </Field>
  );
  return (
    <>
      <div className="form-grid">
        {role === "DONOR" &&
          input("organization_name", "Organization or business (optional)")}
        {role === "NGO" && (
          <>
            {input("organization_name", "NGO name", true)}
            {input("registration_number", "Registration number", true)}
            {input("contact_person", "Contact person", true)}
            {input(
              "daily_capacity",
              "Daily capacity (servings)",
              true,
              "number",
              { min: 1, max: 100000 },
            )}
          </>
        )}
        {input("address", "Address", role !== "DONOR")}
        {input("city", "City", true)}
        {role !== "DONOR" && input("district", "District", true)}
        {role === "NGO" && (
          <>
            {input("state", "State", true)}
            {input("pincode", "Pincode", true, "text", {
              pattern: "[0-9]{6}",
              maxLength: 6,
            })}
          </>
        )}
        {role === "VOLUNTEER" && (
          <>
            <Field label="Vehicle type">
              <select
                value={value.vehicle_type || "Bicycle"}
                onChange={(e) => set("vehicle_type", e.target.value)}
              >
                {[
                  "Bicycle",
                  "Motorcycle",
                  "Car",
                  "Van",
                  "On foot",
                  "Other",
                ].map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </Field>
            {input("availability", "Availability", true)}
            {input("service_area", "Preferred service area", true)}
          </>
        )}
        {input("latitude", "Latitude", requireLocation, "number", {
          min: -90,
          max: 90,
          step: "any",
          placeholder: "e.g. 12.9716",
        })}
        {input("longitude", "Longitude", requireLocation, "number", {
          min: -180,
          max: 180,
          step: "any",
          placeholder: "e.g. 77.5946",
        })}
      </div>
      <p className="field-hint">
        Coordinates help match nearby donations. Exact addresses are shared only
        with authorized participants.
      </p>
      {role === "NGO" && (
        <>
          <Field label="About your organization">
            <textarea
              rows="3"
              value={value.description || ""}
              onChange={(e) => set("description", e.target.value)}
              required
            />
          </Field>
          <fieldset className="checkbox-group">
            <legend>Food categories you need</legend>
            {categories.map((category) => (
              <label className="check-label" key={category}>
                <input
                  type="checkbox"
                  checked={(value.required_categories || []).includes(category)}
                  onChange={(e) =>
                    set(
                      "required_categories",
                      e.target.checked
                        ? [...(value.required_categories || []), category]
                        : value.required_categories.filter(
                            (c) => c !== category,
                          ),
                    )
                  }
                />
                {category}
              </label>
            ))}
          </fieldset>
          {catalog.error && <ErrorState message="The category catalog could not be refreshed. Your current selections are preserved." retry={catalog.reload}/>}
        </>
      )}
    </>
  );
}
