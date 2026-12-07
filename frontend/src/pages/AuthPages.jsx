import { useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import {
  Leaf,
  Utensils,
  HandHeart,
  Truck,
  Eye,
  EyeOff,
  ShieldCheck,
  LoaderCircle,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { api, errorMessage, uploadFile } from "../lib/api";
import { Field } from "../components/UI";
import ProfileFields, {
  emptyProfile,
  normalizeProfile,
} from "../components/ProfileFields";
export default function AuthPage({ mode = "login" }) {
  const register = mode === "register";
  const { user, login, refresh } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const [search] = useSearchParams();
  const initialRole = ["DONOR", "NGO", "VOLUNTEER"].includes(search.get("role"))
    ? search.get("role")
    : "DONOR";
  const [role, setRole] = useState(initialRole);
  const [profile, setProfile] = useState(emptyProfile(initialRole));
  const [values, setValues] = useState({
    name: "",
    email: "",
    phone: "",
    password: "",
  });
  const [document, setDocument] = useState(null);
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [step, setStep] = useState(1);
  if (user) return <Navigate to="/app" replace />;
  const set = (e) => setValues({ ...values, [e.target.name]: e.target.value });
  const submit = async (e) => {
    e.preventDefault();
    if (register && step === 1) {
      setStep(2);
      return;
    }
    setBusy(true);
    setError("");
    try {
      if (register)
        await api.post("/auth/register", {
          ...values,
          role,
          profile: normalizeProfile(profile),
        });
      await login({ email: values.email, password: values.password });
      if (register && role === "NGO" && document) {
        try {
          const uploaded = await uploadFile(document, "VERIFICATION");
          await api.patch("/users/me", {
            profile: { verification_document_id: uploaded.id },
          });
          await refresh();
        } catch (uploadError) {
          toast(
            `Account created. ${errorMessage(uploadError)} Upload your document from your profile.`,
            "error",
          );
        }
      }
      if (register)
        toast(
          role === "NGO"
            ? "Welcome! Your NGO will be reviewed after your document is submitted."
            : "Welcome to Second Serve. Let’s make a difference.",
        );
      navigate("/app");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className={`auth-page ${register ? "auth-register" : ""}`}>
      <aside className="auth-story">
        <div className="auth-story-top">
          <Leaf size={36} />
          <span>
            SMALL ACTS.
            <br />
            SHARED POSSIBILITIES.
          </span>
        </div>
        <div>
          <h2>
            {register
              ? "There’s a place for you at this table."
              : "Welcome back to doing good."}
          </h2>
          <p>
            Good food, thoughtful people, and a little coordination. That’s
            where a stronger community begins.
          </p>
          <div className="auth-story-note">
            <HandHeart />
            <span>
              Every portion has potential.
              <br />
              Help it reach someone.
            </span>
          </div>
        </div>
        <span className="auth-story-bottom">
          SECOND SERVE · COMMUNITY POWERED
        </span>
      </aside>
      <section className="auth-form-area">
        <div className="auth-form-inner">
          <p className="eyebrow">
            {register
              ? `JOIN THE MOVEMENT · STEP ${step} OF 2`
              : "YOUR COMMUNITY IS HERE"}
          </p>
          <h1>{register ? "Let’s do some good." : "Good to see you again."}</h1>
          <p className="muted">
            {register
              ? "Choose how you’d like to make a difference."
              : "Log in to pick up where you left off."}
          </p>
          {register && step === 1 && (
            <div className="role-picker">
              {[
                ["DONOR", "Donate food", Utensils],
                ["NGO", "Receive food", HandHeart],
                ["VOLUNTEER", "Volunteer", Truck],
              ].map(([key, label, Icon]) => (
                <button
                  key={key}
                  className={role === key ? "selected" : ""}
                  onClick={() => {
                    setRole(key);
                    setProfile(emptyProfile(key));
                  }}
                >
                  <Icon size={22} />
                  <strong>{label}</strong>
                </button>
              ))}
            </div>
          )}
          <form onSubmit={submit}>
            {error && (
              <div className="alert alert-danger" role="alert">
                {error}
              </div>
            )}
            {!register || step === 1 ? (
              <>
                {register && (
                  <Field label="Full name">
                    <input
                      name="name"
                      value={values.name}
                      onChange={set}
                      autoComplete="name"
                      required
                      minLength={2}
                      maxLength={100}
                    />
                  </Field>
                )}
                <Field label="Email address">
                  <input
                    name="email"
                    type="email"
                    value={values.email}
                    onChange={set}
                    autoComplete="email"
                    required
                    placeholder="you@example.com"
                  />
                </Field>
                {register && (
                  <Field label="Phone number">
                    <input
                      name="phone"
                      type="tel"
                      value={values.phone}
                      onChange={set}
                      autoComplete="tel"
                      required
                      minLength={8}
                      maxLength={20}
                    />
                  </Field>
                )}
                <Field
                  label="Password"
                  hint={
                    register
                      ? "At least 10 characters, with uppercase, lowercase, and a number."
                      : undefined
                  }
                >
                  <span className="password-input">
                    <input
                      name="password"
                      type={show ? "text" : "password"}
                      value={values.password}
                      onChange={set}
                      autoComplete={
                        register ? "new-password" : "current-password"
                      }
                      required
                      minLength={register ? 10 : 1}
                    />
                    <button
                      type="button"
                      onClick={() => setShow(!show)}
                      aria-label={show ? "Hide password" : "Show password"}
                    >
                      {show ? <EyeOff size={18} /> : <Eye size={18} />}
                    </button>
                  </span>
                </Field>
              </>
            ) : (
              <>
                <div className="registration-summary">
                  <strong>{values.name}</strong>
                  <span>
                    {role === "NGO"
                      ? "NGO"
                      : role === "VOLUNTEER"
                        ? "Volunteer"
                        : "Donor"}{" "}
                    account · {values.email}
                  </span>
                </div>
                <ProfileFields
                  role={role}
                  value={profile}
                  onChange={setProfile}
                />
                {role === "NGO" && (
                  <>
                    <Field
                      label="NGO verification document"
                      hint="PDF, JPG, or PNG, up to 5 MB. Private to you and platform administrators."
                    >
                      <input
                        type="file"
                        accept=".pdf,.png,.jpg,.jpeg"
                        onChange={(e) => setDocument(e.target.files[0] || null)}
                        required
                      />
                    </Field>
                    <div className="alert alert-info">
                      <ShieldCheck size={22} />
                      <p>
                        Your account starts pending verification. An
                        administrator must approve your NGO before you can
                        request food.
                      </p>
                    </div>
                  </>
                )}
                <label className="check-label agreement">
                  <input type="checkbox" required />I agree to provide accurate
                  information and follow the{" "}
                  <Link to="/food-safety" target="_blank">
                    food safety principles
                  </Link>
                  .
                </label>
              </>
            )}
            <div className="auth-submit">
              {register && step === 2 && (
                <button
                  type="button"
                  className="btn btn-outline"
                  onClick={() => setStep(1)}
                  disabled={busy}
                >
                  Back
                </button>
              )}
              <button className="btn btn-primary btn-large" disabled={busy}>
                {busy && <LoaderCircle size={18} className="spin" />}
                {busy
                  ? "Please wait…"
                  : register
                    ? step === 1
                      ? "Continue"
                      : "Create account"
                    : "Log in"}
              </button>
            </div>
          </form>
          <p className="auth-switch">
            {register
              ? "Already part of the community?"
              : "New to Second Serve?"}{" "}
            <Link to={register ? "/login" : "/register"}>
              {register ? "Log in" : "Create an account"}
            </Link>
          </p>
          <div className="auth-safe">
            <ShieldCheck size={16} /> Your details are handled with care.
          </div>
        </div>
      </section>
    </div>
  );
}
