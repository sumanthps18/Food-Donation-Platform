import {
  LoaderCircle,
  AlertCircle,
  Inbox,
  X,
  Leaf,
  MapPin,
  ExternalLink,
} from "lucide-react";
import { Link } from "react-router-dom";
import { useEffect, useId, useRef, useState } from "react";
import { titleCase } from "../lib/format";
import { api } from "../lib/api";
export function Brand({ light = false }) {
  return (
    <Link
      to="/"
      className={`brand ${light ? "brand-light" : ""}`}
      aria-label="Second Serve home"
    >
      <span className="brand-mark">
        <Leaf size={24} />
      </span>
      <span>
        second<span className="brand-thin">serve</span>
        <span className="brand-dot">.</span>
      </span>
    </Link>
  );
}
export function Spinner({ label = "Loading…" }) {
  return (
    <div className="loading" role="status">
      <LoaderCircle className="spin" size={25} />
      <span>{label}</span>
    </div>
  );
}
export function ErrorState({ message, retry }) {
  return (
    <div className="alert alert-danger" role="alert">
      <AlertCircle size={21} />
      <div>
        <strong>We couldn’t load this just yet.</strong>
        <p>{message}</p>
        {retry && (
          <button className="btn btn-small btn-outline" onClick={retry}>
            Try again
          </button>
        )}
      </div>
    </div>
  );
}
export function EmptyState({
  title = "Nothing here yet",
  description = "New activity will appear here.",
  action,
}) {
  return (
    <div className="empty-state">
      <span className="empty-icon">
        <Inbox size={30} />
      </span>
      <h3>{title}</h3>
      <p>{description}</p>
      {action}
    </div>
  );
}
export function Badge({ value, kind }) {
  return (
    <span
      className={`badge badge-${kind || { COMPLETED: "success", DELIVERED: "success", VERIFIED: "success", AVAILABLE: "success", EXPIRED: "danger", CANCELLED: "neutral", REJECTED: "danger", PENDING: "warning", REQUESTED: "warning", OPEN: "warning" }[value] || "info"}`}
    >
      {titleCase(value)}
    </span>
  );
}
export function PageHeading({ eyebrow, title, description, action }) {
  return (
    <div className="page-heading">
      <div>
        {eyebrow && <p className="eyebrow">{eyebrow}</p>}
        <h1>{title}</h1>
        {description && <p className="muted">{description}</p>}
      </div>
      {action && <div className="heading-action">{action}</div>}
    </div>
  );
}
export function Field({ label, error, hint, children, className = "" }) {
  return (
    <label className={`field ${className}`}>
      <span>{label}</span>
      {children}
      {hint && <small>{hint}</small>}
      {error && <small className="field-error">{error}</small>}
    </label>
  );
}
export function Pagination({ page, total, pageSize = 12, onChange }) {
  const pages = Math.ceil(total / pageSize);
  return pages > 1 ? (
    <nav className="pagination" aria-label="Pagination">
      <span>
        {total} results · Page {page} of {pages}
      </span>
      <div>
        <button
          className="btn btn-small btn-outline"
          disabled={page <= 1}
          onClick={() => onChange(page - 1)}
        >
          Previous
        </button>
        <button
          className="btn btn-small btn-outline"
          disabled={page >= pages}
          onClick={() => onChange(page + 1)}
        >
          Next
        </button>
      </div>
    </nav>
  ) : null;
}
export function Modal({ title, children, onClose }) {
  const ref = useRef();
  const titleId = useId();
  useEffect(() => {
    const previous = document.activeElement;
    const dialog = ref.current;
    dialog.showModal();
    return () => {
      dialog.close();
      previous?.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className="modal"
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-heading">
        <h2 id={titleId}>{title}</h2>
        <button
          className="icon-button"
          onClick={onClose}
          aria-label="Close dialog"
        >
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}
export function PrivateAsset({ id, alt = "", className, download = false }) {
  const [url, setUrl] = useState("");
  const [filename, setFilename] = useState("");
  const [error, setError] = useState(false);
  useEffect(() => {
    setUrl("");
    setFilename("");
    setError(false);
    if (!id) return;
    let objectUrl;
    let timeout;
    let active = true;
    const controller = new AbortController();
    async function loadAsset() {
      try {
        const { data: access } = await api.get(`/uploads/${id}/access`, {
          signal: controller.signal,
        });
        if (!active) return;
        let blob;
        if (access.download_url === null) {
          const response = await api.get(`/uploads/${id}`, {
            responseType: "blob",
            signal: controller.signal,
          });
          blob = response.data;
        } else if (typeof access.download_url === "string") {
          // Start a new request so the bucket sees the frontend origin. The
          // authenticated API client must never send its JWT to object storage.
          timeout = setTimeout(() => controller.abort(), 20000);
          const response = await fetch(access.download_url, {
            credentials: "omit",
            mode: "cors",
            redirect: "error",
            referrerPolicy: "no-referrer",
            signal: controller.signal,
          });
          if (!response.ok) throw new Error("File download failed");
          blob = await response.blob();
        } else {
          throw new Error("Invalid file access response");
        }
        if (!active || controller.signal.aborted) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
        setFilename(access.filename || "attachment");
      } catch {
        if (active) setError(true);
      } finally {
        clearTimeout(timeout);
      }
    }
    loadAsset();
    return () => {
      active = false;
      controller.abort();
      clearTimeout(timeout);
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [id]);
  if (error) return <span className="muted">Attachment unavailable</span>;
  if (!url)
    return download ? (
      <span>Loading attachment…</span>
    ) : (
      <div className={`image-placeholder ${className || ""}`}>
        <Leaf size={36} />
      </div>
    );
  return download ? (
    <a className="btn btn-small btn-outline" href={url} download={filename}>
      Download attachment <ExternalLink size={15} />
    </a>
  ) : (
    <img className={className} src={url} alt={alt} />
  );
}
export function LocationMap({ latitude, longitude, label, address }) {
  const [show, setShow] = useState(false);
  if (latitude == null || longitude == null)
    return (
      <p className="muted">
        Exact location is shared with confirmed participants.
      </p>
    );
  const lat = Number(latitude),
    lng = Number(longitude);
  const bbox = `${lng - 0.015},${lat - 0.01},${lng + 0.015},${lat + 0.01}`;
  return (
    <div className="location-map">
      <div className="location-caption">
        <MapPin size={19} />
        <div>
          <strong>{label}</strong>
          <p>{address || `${lat.toFixed(4)}, ${lng.toFixed(4)}`}</p>
        </div>
      </div>
      {show ? (
        <>
          <iframe
            title={`${label} map`}
            loading="lazy"
            referrerPolicy="no-referrer"
            src={`https://www.openstreetmap.org/export/embed.html?bbox=${encodeURIComponent(bbox)}&layer=mapnik&marker=${lat},${lng}`}
          />
          <a
            href={`https://www.openstreetmap.org/directions?to=${lat}%2C${lng}`}
            target="_blank"
            rel="noreferrer"
          >
            Open directions <ExternalLink size={14} />
          </a>
        </>
      ) : (
        <button className="map-consent" onClick={() => setShow(true)}>
          <MapPin size={30} />
          <strong>Show location on map</strong>
          <small>
            Loads OpenStreetMap and shares these coordinates with its map
            service.
          </small>
        </button>
      )}
    </div>
  );
}
