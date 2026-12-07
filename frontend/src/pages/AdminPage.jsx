import { useState } from "react";
import { Link } from "react-router-dom";
import { Plus, Search } from "lucide-react";
import { api, errorMessage } from "../lib/api";
import { date, titleCase } from "../lib/format";
import { useApi } from "../hooks/useApi";
import { useToast } from "../context/ToastContext";
import {
  Badge,
  EmptyState,
  ErrorState,
  Field,
  Modal,
  PageHeading,
  Pagination,
  PrivateAsset,
  Spinner,
} from "../components/UI";

const sections = [
  ["ngos", "NGO verification"],
  ["users", "Community members"],
  ["complaints", "Reports"],
  ["categories", "Food categories"],
  ["audit-logs", "Audit trail"],
];

function OrganizationDetails({ account }) {
  const profile = account.profile || {};
  return (
    <details>
      <summary className="text-link">Review organization details</summary>
      <div className="panel">
        <dl>
          <dt>Registration number</dt>
          <dd>{profile.registration_number || "Not provided"}</dd>
          <dt>Contact person</dt>
          <dd>{profile.contact_person || account.name}</dd>
          <dt>Email and phone</dt>
          <dd>
            {account.email} · {account.phone || "No phone provided"}
          </dd>
          <dt>Address</dt>
          <dd>
            {[
              profile.address,
              profile.city,
              profile.district,
              profile.state,
              profile.pincode,
            ]
              .filter(Boolean)
              .join(", ")}
          </dd>
          <dt>Daily capacity</dt>
          <dd>{profile.daily_capacity} servings</dd>
          <dt>Food preferences</dt>
          <dd>
            {profile.required_categories?.join(", ") ||
              "No preferences specified"}
          </dd>
        </dl>
        {profile.description && <p>{profile.description}</p>}
        {profile.verification_reason && (
          <p>
            <strong>Previous feedback:</strong> {profile.verification_reason}
          </p>
        )}
        {profile.verification_document_id ? (
          <PrivateAsset id={profile.verification_document_id} download />
        ) : (
          <p className="muted">No verification document has been submitted.</p>
        )}
      </div>
    </details>
  );
}

export default function AdminPage() {
  const [section, setSection] = useState("ngos");
  const [page, setPage] = useState(1);
  const [filter, setFilter] = useState("");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [action, setAction] = useState(null);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");
  const toast = useToast();
  const params =
    section === "categories"
      ? {}
      : {
          page,
          page_size: 20,
          ...(filter && section === "users" ? { role: filter } : {}),
          ...(filter && section === "ngos"
            ? { verification_status: filter }
            : {}),
          ...(filter && section === "complaints" ? { status: filter } : {}),
          ...(query && section === "users" ? { q: query } : {}),
        };
  const { data, loading, error, reload } = useApi(`/admin/${section}`, params);
  const rows =
    section === "categories"
      ? Array.isArray(data)
        ? data
        : []
      : data?.items || [];
  const changeSection = (value) => {
    setSection(value);
    setPage(1);
    setFilter("");
    setQuery("");
    setSearch("");
  };
  const open = (value) => {
    setFailure("");
    setAction(value);
  };
  const close = () => {
    if (!busy) setAction(null);
  };
  const saveAction = async (event) => {
    event.preventDefault();
    setBusy(true);
    setFailure("");
    try {
      if (action.kind === "verify")
        await api.post(`/admin/ngos/${action.record.id}/verify`, {
          status: action.status,
          reason: action.reason || null,
        });
      else if (action.kind === "user")
        await api.patch(`/admin/users/${action.record.id}`, {
          is_active: !action.record.is_active,
        });
      else if (action.kind === "complaint")
        await api.patch(`/admin/complaints/${action.record.id}`, {
          status: action.status,
          admin_response: action.response,
        });
      else if (action.kind === "category") {
        const body = { name: action.name.trim(), is_active: action.active };
        if (action.record)
          await api.patch(`/admin/categories/${action.record.id}`, body);
        else await api.post("/admin/categories", { name: body.name });
      }
      setAction(null);
      reload();
      toast("Your change has been saved.");
    } catch (issue) {
      setFailure(errorMessage(issue));
    } finally {
      setBusy(false);
    }
  };
  const filters =
    section === "users"
      ? ["DONOR", "NGO", "VOLUNTEER", "ADMIN"]
      : section === "ngos"
        ? ["PENDING", "VERIFIED", "REJECTED"]
        : section === "complaints"
          ? ["OPEN", "UNDER_REVIEW", "RESOLVED", "REJECTED"]
          : [];
  return (
    <>
      <PageHeading
        eyebrow="CARE FOR THE COMMUNITY"
        title="Administration"
        description="Review organizations, respond to reports, and keep food rescue running smoothly."
      />
      <nav className="tabs" aria-label="Administration sections">
        {sections.map(([value, label]) => (
          <button
            key={value}
            className={section === value ? "active" : ""}
            aria-pressed={section === value}
            onClick={() => changeSection(value)}
          >
            {label}
          </button>
        ))}
      </nav>
      <div className="section-row">
        {filters.length > 0 && (
          <Field label={section === "users" ? "Role" : "Status"}>
            <select
              value={filter}
              onChange={(event) => {
                setFilter(event.target.value);
                setPage(1);
              }}
            >
              <option value="">
                All {section === "users" ? "roles" : "statuses"}
              </option>
              {filters.map((value) => (
                <option value={value} key={value}>
                  {titleCase(value)}
                </option>
              ))}
            </select>
          </Field>
        )}
        {section === "users" && (
          <form
            className="form-actions"
            onSubmit={(event) => {
              event.preventDefault();
              setQuery(search.trim());
              setPage(1);
            }}
          >
            <Field label="Search members">
              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Name or email"
                maxLength={200}
              />
            </Field>
            <button className="btn btn-outline" type="submit">
              <Search size={17} /> Search
            </button>
          </form>
        )}
        {section === "categories" && (
          <>
            <p className="muted">
              Deactivate a category to hide it from new donations.
            </p>
            <button
              className="btn btn-primary"
              onClick={() => open({ kind: "category", name: "", active: true })}
            >
              <Plus size={17} /> Add category
            </button>
          </>
        )}
      </div>
      {loading ? (
        <Spinner />
      ) : error ? (
        <ErrorState message={error} retry={reload} />
      ) : !rows.length ? (
        <EmptyState
          title="No matching records"
          description="Try another filter, or return after new activity."
        />
      ) : (
        <>
          {section === "ngos" && (
            <div className="stack-list">
              {rows.map((account) => (
                <article className="panel" key={account.id}>
                  <div className="section-row">
                    <div>
                      <h3>
                        {account.profile?.organization_name || account.name}
                      </h3>
                      <p className="muted">
                        {account.profile?.city} · {account.name}
                      </p>
                    </div>
                    <Badge
                      value={account.profile?.verification_status || "PENDING"}
                    />
                  </div>
                  {!account.is_active && (
                    <p className="alert alert-warning">
                      This account is suspended. Reactivate it under Community
                      members before verification.
                    </p>
                  )}
                  <OrganizationDetails account={account} />
                  <div className="form-actions">
                    <button
                      className="btn btn-primary"
                      disabled={
                        !account.is_active ||
                        !account.profile?.verification_document_id ||
                        account.profile?.verification_status === "VERIFIED"
                      }
                      onClick={() =>
                        open({
                          kind: "verify",
                          record: account,
                          status: "VERIFIED",
                          reason: "",
                        })
                      }
                    >
                      Verify organization
                    </button>
                    <button
                      className="btn btn-danger"
                      disabled={
                        account.profile?.verification_status === "REJECTED"
                      }
                      onClick={() =>
                        open({
                          kind: "verify",
                          record: account,
                          status: "REJECTED",
                          reason: "",
                        })
                      }
                    >
                      Reject verification
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}
          {section === "users" && (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Member</th>
                    <th>Role</th>
                    <th>Location</th>
                    <th>Status</th>
                    <th>Joined</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((account) => (
                    <tr key={account.id}>
                      <td>
                        <strong>{account.name}</strong>
                        <span className="table-subtext">{account.email}</span>
                      </td>
                      <td>
                        <Badge value={account.role} />
                      </td>
                      <td>{account.profile?.city || "—"}</td>
                      <td>
                        <Badge
                          value={account.is_active ? "ACTIVE" : "SUSPENDED"}
                          kind={account.is_active ? "success" : "danger"}
                        />
                      </td>
                      <td>{date(account.created_at)}</td>
                      <td>
                        {account.role === "ADMIN" ? (
                          <span className="muted">Administrator</span>
                        ) : (
                          <button
                            className={`btn btn-small ${account.is_active ? "btn-danger" : "btn-outline"}`}
                            onClick={() =>
                              open({ kind: "user", record: account })
                            }
                          >
                            {account.is_active ? "Suspend" : "Reactivate"}
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {section === "complaints" && (
            <div className="stack-list">
              {rows.map((report) => (
                <article className="panel" key={report.id}>
                  <div className="section-row">
                    <h3>{titleCase(report.category)}</h3>
                    <Badge value={report.status} />
                  </div>
                  <p style={{ whiteSpace: "pre-wrap" }}>{report.description}</p>
                  <p className="muted">
                    Submitted {date(report.created_at)} · Reporter:{" "}
                    {report.reporter_id}
                  </p>
                  {report.donation_id && (
                    <p>
                      <Link
                        className="text-link"
                        to={`/app/donations/${report.donation_id}`}
                      >
                        View related donation
                      </Link>
                    </p>
                  )}
                  {report.image_id && (
                    <PrivateAsset id={report.image_id} download />
                  )}
                  {report.admin_response && (
                    <p>
                      <strong>Administrator response:</strong>{" "}
                      {report.admin_response}
                    </p>
                  )}
                  <div className="form-actions">
                    <button
                      className="btn btn-outline"
                      onClick={() =>
                        open({
                          kind: "complaint",
                          record: report,
                          status: ["OPEN", "UNDER_REVIEW"].includes(
                            report.status,
                          )
                            ? "UNDER_REVIEW"
                            : report.status,
                          response: report.admin_response || "",
                        })
                      }
                    >
                      Respond to report
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}
          {section === "categories" && (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Category</th>
                    <th>Status</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((category) => (
                    <tr key={category.id}>
                      <td>{category.name}</td>
                      <td>
                        <Badge
                          value={category.is_active ? "ACTIVE" : "INACTIVE"}
                          kind={category.is_active ? "success" : "neutral"}
                        />
                      </td>
                      <td>
                        <button
                          className="btn btn-small btn-outline"
                          onClick={() =>
                            open({
                              kind: "category",
                              record: category,
                              name: category.name,
                              active: category.is_active,
                            })
                          }
                        >
                          Edit category
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {section === "audit-logs" && (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>When</th>
                    <th>Action</th>
                    <th>Record</th>
                    <th>Details</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((record) => (
                    <tr key={record.id}>
                      <td>{date(record.created_at)}</td>
                      <td>
                        {titleCase(record.action)}
                        <span className="table-subtext">
                          {record.actor_id || "System"}
                        </span>
                      </td>
                      <td>
                        {titleCase(record.entity_type)}
                        <span className="table-subtext">
                          {record.entity_id}
                        </span>
                      </td>
                      <td>
                        <details>
                          <summary>View details</summary>
                          <pre
                            style={{
                              whiteSpace: "pre-wrap",
                              overflowWrap: "anywhere",
                              maxWidth: "28rem",
                            }}
                          >
                            {JSON.stringify(record.details, null, 2)}
                          </pre>
                        </details>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {section !== "categories" && (
            <Pagination
              page={page}
              total={data?.total || 0}
              pageSize={20}
              onChange={setPage}
            />
          )}
        </>
      )}
      {action && (
        <Modal
          title={
            action.kind === "verify"
              ? action.status === "VERIFIED"
                ? "Verify organization"
                : "Reject verification"
              : action.kind === "user"
                ? action.record.is_active
                  ? "Suspend account"
                  : "Reactivate account"
                : action.kind === "complaint"
                  ? "Respond to report"
                  : action.record
                    ? "Edit food category"
                    : "Add food category"
          }
          onClose={close}
        >
          <form onSubmit={saveAction}>
            {action.kind === "verify" && (
              <>
                <p>
                  {action.record.profile?.organization_name ||
                    action.record.name}
                </p>
                {action.status === "VERIFIED" && (
                  <p>
                    Confirm that you have reviewed the organization details and
                    its verification document.
                  </p>
                )}
                <Field
                  label={
                    action.status === "REJECTED"
                      ? "Reason for rejection"
                      : "Review note (optional)"
                  }
                >
                  <textarea
                    rows={3}
                    required={action.status === "REJECTED"}
                    minLength={action.status === "REJECTED" ? 3 : undefined}
                    maxLength={2000}
                    value={action.reason}
                    onChange={(event) =>
                      setAction({ ...action, reason: event.target.value })
                    }
                  />
                </Field>
              </>
            )}
            {action.kind === "user" && (
              <p>
                {action.record.is_active
                  ? `${action.record.name} will be unable to sign in or use the platform while suspended.`
                  : `${action.record.name} will be able to sign in and use the platform again.`}
              </p>
            )}
            {action.kind === "complaint" && (
              <>
                <Field label="Report status">
                  <select
                    value={action.status}
                    onChange={(event) =>
                      setAction({ ...action, status: event.target.value })
                    }
                  >
                    {(action.record.status === "OPEN"
                      ? ["OPEN", "UNDER_REVIEW", "RESOLVED", "REJECTED"]
                      : action.record.status === "UNDER_REVIEW"
                        ? ["UNDER_REVIEW", "RESOLVED", "REJECTED"]
                        : [action.record.status]
                    ).map((status) => (
                      <option key={status} value={status}>
                        {titleCase(status)}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label="Response to the reporter">
                  <textarea
                    required
                    minLength={3}
                    maxLength={5000}
                    rows={5}
                    value={action.response}
                    onChange={(event) =>
                      setAction({ ...action, response: event.target.value })
                    }
                  />
                </Field>
              </>
            )}
            {action.kind === "category" && (
              <>
                <Field label="Category name">
                  <input
                    required
                    minLength={2}
                    maxLength={80}
                    value={action.name}
                    onChange={(event) =>
                      setAction({ ...action, name: event.target.value })
                    }
                  />
                </Field>
                {action.record && (
                  <>
                    <label className="check-label">
                      <input
                        type="checkbox"
                        checked={action.active}
                        onChange={(event) =>
                          setAction({ ...action, active: event.target.checked })
                        }
                      />{" "}
                      Available for new donations
                    </label>
                    <p className="muted">
                      Categories already used by donations cannot be renamed.
                      Deactivate the old category and add a new one instead.
                    </p>
                  </>
                )}
              </>
            )}
            {failure && (
              <p className="alert alert-danger" role="alert">
                {failure}
              </p>
            )}
            <div className="form-actions">
              <button className="btn btn-primary" disabled={busy} type="submit">
                {busy ? "Saving…" : "Save change"}
              </button>
              <button
                className="btn btn-outline"
                disabled={busy}
                type="button"
                onClick={close}
              >
                Cancel
              </button>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}
