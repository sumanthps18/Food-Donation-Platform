import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { PrivateAsset } from "../components/UI";

const mocks = vi.hoisted(() => ({ api: { get: vi.fn() } }));
vi.mock("../lib/api", () => ({ api: mocks.api }));

const signedUrl = "https://private-bucket.example/file.png?signature=test-only";
const imageBlob = new Blob(["sample image"], { type: "image/png" });
const descriptor = (download_url = signedUrl) => ({
  data: { download_url, filename: "donated-food.png" },
});
const deferred = () => {
  let resolve;
  const promise = new Promise((done) => {
    resolve = done;
  });
  return { promise, resolve };
};

beforeEach(() => {
  vi.resetAllMocks();
  mocks.api.get.mockResolvedValue(descriptor());
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({
      ok: true,
      blob: vi.fn().mockResolvedValue(imageBlob),
    }),
  );
  URL.createObjectURL = vi.fn(() => "blob:private-image");
  URL.revokeObjectURL = vi.fn();
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("private attachments", () => {
  it("downloads a signed URL without API authentication or cookies and keeps its filename", async () => {
    render(<PrivateAsset id="file-1" download />);
    const link = await screen.findByRole("link", {
      name: /Download attachment/,
    });
    expect(link).toHaveAttribute("href", "blob:private-image");
    expect(link).toHaveAttribute("download", "donated-food.png");
    expect(mocks.api.get).toHaveBeenCalledTimes(1);
    expect(mocks.api.get).toHaveBeenCalledWith("/uploads/file-1/access", {
      signal: expect.any(AbortSignal),
    });
    expect(fetch).toHaveBeenCalledWith(signedUrl, {
      credentials: "omit",
      mode: "cors",
      redirect: "error",
      referrerPolicy: "no-referrer",
      signal: expect.any(AbortSignal),
    });
    expect(fetch.mock.calls[0][1]).not.toHaveProperty("headers");
  });

  it("retrieves local content through the authenticated API after authorization", async () => {
    mocks.api.get
      .mockResolvedValueOnce(descriptor(null))
      .mockResolvedValueOnce({ data: imageBlob });
    render(<PrivateAsset id="local-file" alt="Donated food" />);
    expect(
      await screen.findByRole("img", { name: "Donated food" }),
    ).toHaveAttribute("src", "blob:private-image");
    expect(mocks.api.get).toHaveBeenNthCalledWith(2, "/uploads/local-file", {
      responseType: "blob",
      signal: expect.any(AbortSignal),
    });
    expect(fetch).not.toHaveBeenCalled();
  });

  it("does not contact storage if the access request is unauthorized", async () => {
    mocks.api.get.mockRejectedValue({ response: { status: 404 } });
    render(<PrivateAsset id="private-file" />);
    expect(
      await screen.findByText("Attachment unavailable"),
    ).toBeInTheDocument();
    expect(fetch).not.toHaveBeenCalled();
    expect(URL.createObjectURL).not.toHaveBeenCalled();
  });

  it.each(["http", "network"])(
    "shows an unavailable attachment for an external %s failure",
    async (failure) => {
      if (failure === "http")
        fetch.mockResolvedValue({ ok: false, status: 403 });
      else fetch.mockRejectedValue(new TypeError("Failed to fetch"));
      render(<PrivateAsset id="file-1" />);
      expect(
        await screen.findByText("Attachment unavailable"),
      ).toBeInTheDocument();
      expect(URL.createObjectURL).not.toHaveBeenCalled();
    },
  );

  it("aborts a pending authorization request without starting a download after unmount", async () => {
    const access = deferred();
    mocks.api.get.mockReturnValue(access.promise);
    const { unmount } = render(<PrivateAsset id="file-1" />);
    const signal = mocks.api.get.mock.calls[0][1].signal;
    unmount();
    expect(signal.aborted).toBe(true);
    await act(async () => {
      access.resolve(descriptor());
    });
    expect(fetch).not.toHaveBeenCalled();
    expect(URL.createObjectURL).not.toHaveBeenCalled();
  });

  it("discards a stale blob after the attachment changes and revokes the current URL on unmount", async () => {
    const oldBody = deferred();
    fetch.mockResolvedValueOnce({ ok: true, blob: () => oldBody.promise });
    const { rerender, unmount } = render(
      <PrivateAsset id="old" alt="Current file" />,
    );
    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(1));
    const staleSignal = fetch.mock.calls[0][1].signal;
    rerender(<PrivateAsset id="new" alt="Current file" />);
    expect(staleSignal.aborted).toBe(true);
    expect(
      await screen.findByRole("img", { name: "Current file" }),
    ).toHaveAttribute("src", "blob:private-image");
    await act(async () => {
      oldBody.resolve(imageBlob);
    });
    expect(URL.createObjectURL).toHaveBeenCalledTimes(1);
    unmount();
    expect(URL.revokeObjectURL).toHaveBeenCalledExactlyOnceWith(
      "blob:private-image",
    );
  });

  it("aborts an external download after 20 seconds", async () => {
    vi.useFakeTimers();
    fetch.mockImplementation(
      (_, { signal }) =>
        new Promise((resolve, reject) => {
          signal.addEventListener("abort", () =>
            reject(new DOMException("Aborted", "AbortError")),
          );
        }),
    );
    render(<PrivateAsset id="slow-file" />);
    await act(async () => {
      await Promise.resolve();
    });
    expect(fetch).toHaveBeenCalledTimes(1);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(20000);
    });
    expect(fetch.mock.calls[0][1].signal.aborted).toBe(true);
    expect(screen.getByText("Attachment unavailable")).toBeInTheDocument();
    expect(URL.createObjectURL).not.toHaveBeenCalled();
  });
});
