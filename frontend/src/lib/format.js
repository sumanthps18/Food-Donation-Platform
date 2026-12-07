export const CATEGORIES = [
  "Cooked meals",
  "Rice",
  "Bread",
  "Fruits",
  "Vegetables",
  "Packaged food",
  "Bakery",
  "Dairy",
  "Beverages",
  "Other",
];
export const TERMINAL = ["COMPLETED", "CANCELLED", "EXPIRED"];
export const titleCase = (value) =>
  String(value || "")
    .toLowerCase()
    .replaceAll("_", " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
export const number = (value) =>
  Number(value || 0).toLocaleString("en-IN", { maximumFractionDigits: 1 });
export const date = (value) =>
  value
    ? new Date(value).toLocaleString("en-IN", {
        dateStyle: "medium",
        timeStyle: "short",
      })
    : "Not provided";
export function expiry(value) {
  const mins = Math.ceil((new Date(value) - new Date()) / 60000);
  if (mins <= 0) return { label: "Expired", kind: "danger" };
  if (mins < 60) return { label: `${mins} min left`, kind: "warning" };
  if (mins < 180)
    return {
      label: `${Math.floor(mins / 60)}h ${mins % 60}m left`,
      kind: "warning",
    };
  return { label: `${Math.ceil(mins / 60)} hours left`, kind: "success" };
}
export function localDateTime(value = new Date()) {
  const d = new Date(value);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 16);
}
