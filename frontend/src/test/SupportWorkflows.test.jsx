import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  cleanup,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { Complaints, Notifications } from "../pages/WorkspaceSupport";
import AdminPage from "../pages/AdminPage";

const mocks = vi.hoisted(() => ({
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn() },
  uploadFile: vi.fn(),
  useApi: vi.fn(),
  toast: vi.fn(),
  reload: vi.fn(),
}));
vi.mock("../lib/api", () => ({
  api: mocks.api,
  uploadFile: mocks.uploadFile,
  errorMessage: (error) => error.message,
}));
vi.mock("../hooks/useApi", () => ({ useApi: mocks.useApi }));
vi.mock("../context/ToastContext", () => ({ useToast: () => mocks.toast }));

const result = (data) => ({
  data,
  loading: false,
  error: "",
  reload: mocks.reload,
});
const renderPage = (page) => render(<MemoryRouter>{page}</MemoryRouter>);

beforeEach(() => {
  vi.resetAllMocks();
  mocks.api.get.mockResolvedValue({ data: new Blob(["image"]) });
  mocks.api.post.mockResolvedValue({ data: {} });
  mocks.api.patch.mockResolvedValue({ data: {} });
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
  URL.createObjectURL = vi.fn(() => "blob:test-image");
  URL.revokeObjectURL = vi.fn();
});
afterEach(cleanup);

describe("support workflows", () => {
  it("updates the notification inbox and notifies the navigation after marking all read", async () => {
    mocks.useApi.mockReturnValue(
      result({
        items: [
          {
            id: "n1",
            title: "Pickup accepted",
            message: "Your volunteer is ready.",
            is_read: false,
            notification_type: "PICKUP",
          },
        ],
        unread_count: 1,
        total: 1,
      }),
    );
    const updated = vi.fn();
    window.addEventListener("notifications-updated", updated);
    renderPage(<Notifications />);
    await userEvent.click(
      screen.getByRole("button", { name: "Mark all as read" }),
    );
    expect(mocks.api.post).toHaveBeenCalledWith("/notifications/read-all");
    expect(mocks.reload).toHaveBeenCalledOnce();
    expect(updated).toHaveBeenCalledOnce();
    window.removeEventListener("notifications-updated", updated);
  });

  it("reuses a successful photo upload when sending a report needs to be retried", async () => {
    mocks.useApi.mockImplementation((path) =>
      result(
        path === "/donations"
          ? {
              items: [
                {
                  id: "donation-1",
                  title: "Community lunch",
                  status: "ACCEPTED",
                },
              ],
            }
          : { items: [], total: 0 },
      ),
    );
    mocks.uploadFile.mockResolvedValue({ id: "photo-1" });
    mocks.api.post
      .mockRejectedValueOnce(
        new Error("The server is temporarily unavailable."),
      )
      .mockResolvedValueOnce({ data: {} });
    renderPage(<Complaints />);
    await userEvent.selectOptions(
      screen.getByLabelText("Related donation (optional)"),
      "donation-1",
    );
    await userEvent.type(
      screen.getByLabelText(/What happened/),
      "Packaging was damaged before the pickup.",
    );
    const file = new File(["image"], "package.png", { type: "image/png" });
    await userEvent.upload(screen.getByLabelText(/Photo \(optional\)/), file);
    await userEvent.click(
      screen.getByRole("button", { name: "Submit report" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "temporarily unavailable",
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Submit report" }),
    );
    await waitFor(() =>
      expect(mocks.toast).toHaveBeenCalledWith(
        "Your report has been sent to the platform administrators.",
      ),
    );
    expect(mocks.uploadFile).toHaveBeenCalledExactlyOnceWith(file, "COMPLAINT");
    expect(mocks.api.post).toHaveBeenLastCalledWith("/complaints", {
      category: "FOOD_QUALITY",
      description: "Packaging was damaged before the pickup.",
      donation_id: "donation-1",
      image_id: "photo-1",
    });
    expect(screen.getByLabelText(/What happened/)).toHaveValue("");
  });

  it("requires a document for NGO approval and submits the administrator rejection reason", async () => {
    mocks.useApi.mockReturnValue(
      result({
        items: [
          {
            id: "ngo-1",
            name: "Maya",
            email: "maya@example.org",
            is_active: true,
            profile: {
              organization_name: "Community Kitchen",
              verification_status: "PENDING",
              daily_capacity: 100,
            },
          },
        ],
        total: 1,
      }),
    );
    renderPage(<AdminPage />);
    expect(
      screen.getByRole("button", { name: "Verify organization" }),
    ).toBeDisabled();
    await userEvent.click(
      screen.getByRole("button", { name: "Reject verification" }),
    );
    const reason = screen.getByLabelText("Reason for rejection");
    expect(reason).toBeRequired();
    await userEvent.type(
      reason,
      "Please provide a readable registration document.",
    );
    await userEvent.click(screen.getByRole("button", { name: "Save change" }));
    expect(mocks.api.post).toHaveBeenCalledWith("/admin/ngos/ngo-1/verify", {
      status: "REJECTED",
      reason: "Please provide a readable registration document.",
    });
    expect(mocks.reload).toHaveBeenCalledOnce();
  });

  it("keeps resolved reports closed while allowing the administrator to clarify the response", async () => {
    mocks.useApi.mockImplementation((path) =>
      result(
        path === "/admin/complaints"
          ? {
              items: [
                {
                  id: "report-1",
                  category: "FOOD_QUALITY",
                  status: "RESOLVED",
                  description: "Damaged food container",
                  admin_response: "Guidance was shared.",
                },
              ],
              total: 1,
            }
          : { items: [], total: 0 },
      ),
    );
    renderPage(<AdminPage />);
    await userEvent.click(
      screen.getByRole("button", { name: "Reports", exact: true }),
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Respond to report" }),
    );
    expect(screen.getByLabelText("Report status")).toHaveValue("RESOLVED");
    expect(
      within(screen.getByLabelText("Report status")).queryByRole("option", {
        name: "Open",
        exact: true,
      }),
    ).not.toBeInTheDocument();
    await userEvent.clear(screen.getByLabelText("Response to the reporter"));
    await userEvent.type(
      screen.getByLabelText("Response to the reporter"),
      "A replacement container was provided.",
    );
    await userEvent.click(screen.getByRole("button", { name: "Save change" }));
    expect(mocks.api.patch).toHaveBeenCalledWith("/admin/complaints/report-1", {
      status: "RESOLVED",
      admin_response: "A replacement container was provided.",
    });
  });
});
