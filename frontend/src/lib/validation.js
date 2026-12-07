export class ClientValidationError extends Error {
  constructor(message) {
    super(message);
    this.name = "ClientValidationError";
  }
}

export function validateFile(file, purpose) {
  if (!file || file.size === 0)
    throw new ClientValidationError("Choose a file that is not empty.");
  if (file.size > 5 * 1024 * 1024)
    throw new ClientValidationError("Choose a file smaller than 5 MB.");
  const extension = file.name.split(".").pop()?.toLowerCase();
  const allowed =
    purpose === "VERIFICATION"
      ? ["jpg", "jpeg", "png", "webp", "pdf"]
      : ["jpg", "jpeg", "png", "webp"];
  if (!allowed.includes(extension))
    throw new ClientValidationError(
      purpose === "VERIFICATION"
        ? "Use a PDF, JPG, PNG, or WebP verification document."
        : "Use a JPG, PNG, or WebP image.",
    );
}
