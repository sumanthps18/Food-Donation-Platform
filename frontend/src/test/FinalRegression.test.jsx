import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { validateFile } from "../lib/validation";
import { donationPayload } from "../pages/DonationForm";
import DonationList from "../pages/DonationList";
import AppLayout from "../components/AppLayout";
import { Profile } from "../pages/AccountPages";

const mocks = vi.hoisted(() => ({
  api: { get: vi.fn(), patch: vi.fn() },
  uploadFile: vi.fn(), useApi: vi.fn(), reload: vi.fn(), toast: vi.fn(),
  setUser: vi.fn(), user: null,
}));
vi.mock("../lib/api", () => ({
  api: mocks.api, uploadFile: mocks.uploadFile, errorMessage: (error) => error.message,
}));
vi.mock("../hooks/useApi", () => ({ useApi: mocks.useApi }));
vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({ user: mocks.user, setUser: mocks.setUser, logout: vi.fn() }),
}));
vi.mock("../context/ToastContext", () => ({ useToast: () => mocks.toast }));

const result = (data) => ({ data, loading: false, error: "", reload: mocks.reload });
const wrap = (element) => <MemoryRouter>{element}</MemoryRouter>;
const validFood = () => ({
  quantity_kg: "12.5", servings: "40", latitude: "18.52", longitude: "73.85",
  allergens: "milk, wheat", prepared_at: "2026-12-06T10:00:00Z",
  pickup_start: "2026-12-06T12:00:00Z", pickup_end: "2026-12-06T13:00:00Z",
  expires_at: "2026-12-06T14:00:00Z", safety_confirmed: true,
});

beforeEach(() => {
  vi.resetAllMocks();
  mocks.user = {
    id: "ngo-1", name: "Sample Coordinator", email: "ngo@example.org", phone: "1234567890", role: "NGO",
    profile: {
      organization_name: "Community Kitchen", registration_number: "NGO-101",
      contact_person: "Sample Coordinator", address: "Sample community address", city: "Pune",
      district: "Pune", state: "Maharashtra", pincode: "411001", daily_capacity: 100,
      required_categories: ["Cooked meals"], verification_status: "PENDING", description: "Community food support in Pune.",
    },
  };
  mocks.useApi.mockImplementation((path) => result(path === "/categories" ? [{ id: "c1", name: "Cooked meals" }] : { items: [], total: 0, unread_count: 0 }));
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("donation safety validation", () => {
  it("accepts timezone-aware food times and keeps numeric quantities distinct from servings", () => {
    vi.spyOn(Date, "now").mockReturnValue(Date.parse("2026-12-06T11:00:00Z"));
    const payload = donationPayload(validFood());
    expect(payload.quantity_kg).toBe(12.5);
    expect(payload.servings).toBe(40);
    expect(payload.allergens).toEqual(["milk", "wheat"]);
    expect(payload.expires_at).toBe("2026-12-06T14:00:00.000Z");
  });

  it.each([
    [{ prepared_at: "2026-12-06T12:00:00Z" }, /Preparation time/],
    [{ expires_at: "2026-12-06T10:00:00Z" }, /end in the future/],
    [{ pickup_end: "2026-12-06T15:00:00Z" }, /before the consume-before/],
    [{ servings: "1.5" }, /whole number/],
    [{ safety_confirmed: false }, /Confirm the food details/],
  ])("rejects unsafe or invalid food input %j", (changes, message) => {
    vi.spyOn(Date, "now").mockReturnValue(Date.parse("2026-12-06T11:00:00Z"));
    expect(() => donationPayload({ ...validFood(), ...changes })).toThrow(message);
  });

  it("rejects empty, oversized, and wrong-purpose uploads before transfer", () => {
    expect(() => validateFile({ name: "food.png", size: 0 }, "FOOD_IMAGE")).toThrow(/not empty/);
    expect(() => validateFile({ name: "food.png", size: 5 * 1024 * 1024 + 1 }, "FOOD_IMAGE")).toThrow(/5 MB/);
    expect(() => validateFile({ name: "document.pdf", size: 100 }, "FOOD_IMAGE")).toThrow(/image/);
    expect(() => validateFile({ name: "document.pdf", size: 100 }, "VERIFICATION")).not.toThrow();
  });
});

describe("workspace integration regressions", () => {
  it("retains the search and food filters when enabling recommendations", async () => {
    render(wrap(<DonationList discover />));
    await userEvent.type(screen.getByLabelText("Search donations"), "rice");
    await userEvent.click(screen.getByRole("button", { name: "Search", exact: true }));
    await userEvent.selectOptions(screen.getByLabelText("Food category"), "Cooked meals");
    await userEvent.type(screen.getByLabelText("City"), "Pune");
    await userEvent.click(screen.getByRole("button", { name: "Recommended for me" }));
    const calls = mocks.useApi.mock.calls.filter(([path]) => path === "/donations");
    expect(calls.at(-1)[1]).toMatchObject({ q: "rice", category: "Cooked meals", city: "Pune", sort: "recommended", page: 1 });
    expect(mocks.useApi.mock.calls.some(([path]) => path === "/ngos/recommendations")).toBe(false);
  });

  it("refreshes the unread navigation badge after an inbox update and removes its listener on unmount", async () => {
    let unread = 3;
    mocks.useApi.mockImplementation(() => result({ items: [], total: unread, unread_count: unread }));
    const view = render(wrap(<AppLayout />));
    expect(screen.getByRole("link", { name: "Notifications, 3 unread" })).toBeInTheDocument();
    act(() => window.dispatchEvent(new Event("notifications-updated")));
    expect(mocks.reload).toHaveBeenCalledOnce();
    unread = 0;
    view.rerender(wrap(<AppLayout />));
    expect(screen.queryByRole("link", { name: /Notifications,.*unread/ })).not.toBeInTheDocument();
    view.unmount();
    act(() => window.dispatchEvent(new Event("notifications-updated")));
    expect(mocks.reload).toHaveBeenCalledOnce();
  });

  it("reuses an uploaded verification document when saving the profile must be retried", async () => {
    mocks.uploadFile.mockResolvedValue({ id: "document-1" });
    mocks.api.patch.mockRejectedValueOnce(new Error("Temporary save failure")).mockResolvedValueOnce({ data: mocks.user });
    render(wrap(<Profile />));
    const file = new File(["test document"], "verification.pdf", { type: "application/pdf" });
    await userEvent.upload(screen.getByLabelText(/Upload verification document/), file);
    await userEvent.click(screen.getByRole("button", { name: "Save profile" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Temporary save failure");
    await userEvent.click(screen.getByRole("button", { name: "Save profile" }));
    await waitFor(() => expect(mocks.setUser).toHaveBeenCalledOnce());
    expect(mocks.uploadFile).toHaveBeenCalledExactlyOnceWith(file, "VERIFICATION");
    expect(mocks.api.patch).toHaveBeenCalledTimes(2);
    for (const [, payload] of mocks.api.patch.mock.calls) expect(payload.profile.verification_document_id).toBe("document-1");
    expect(screen.getByLabelText(/Upload verification document/)).toHaveValue("");
  });
});
