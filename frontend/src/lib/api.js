import axios from "axios";
import { ClientValidationError, validateFile } from "./validation";
export const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "/api",
  timeout: 20000,
});
api.interceptors.request.use((config) => {
  const token = sessionStorage.getItem("secondserve_token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (
      error.response?.status === 401 &&
      !error.config?.url?.includes("/auth/login")
    ) {
      sessionStorage.removeItem("secondserve_token");
      window.dispatchEvent(new Event("auth-expired"));
    }
    return Promise.reject(error);
  },
);
export function errorMessage(error) {
  if (error instanceof ClientValidationError) return error.message;
  const detail = error?.response?.data?.detail;
  if (Array.isArray(detail))
    return detail
      .map((e) => `${e.loc?.slice(1).join(" ")}: ${e.msg}`)
      .join(". ");
  if (typeof detail === "string") return detail;
  return error?.response
    ? "Something went wrong. Please try again."
    : "We could not reach the server. Check your connection and try again.";
}
export async function uploadFile(file, purpose) {
  validateFile(file, purpose);
  const form = new FormData();
  form.append("file", file);
  form.append("purpose", purpose);
  return (await api.post("/uploads", form)).data;
}
