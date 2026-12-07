import { useState } from "react";
import { Link, NavLink, Outlet } from "react-router-dom";
import { Menu, X, Heart, Leaf } from "lucide-react";
import { Brand } from "./UI";
import { useAuth } from "../context/AuthContext";
export default function PublicLayout() {
  const [open, setOpen] = useState(false);
  const { user } = useAuth();
  return (
    <>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <header className="public-header">
        <div className="container header-inner">
          <Brand />
          <nav
            className={`public-nav ${open ? "nav-open" : ""}`}
            aria-label="Main navigation"
          >
            <NavLink to="/" onClick={() => setOpen(false)}>
              Home
            </NavLink>
            <NavLink to="/how-it-works" onClick={() => setOpen(false)}>
              How it works
            </NavLink>
            <NavLink to="/about" onClick={() => setOpen(false)}>
              Our mission
            </NavLink>
            <NavLink to="/food-safety" onClick={() => setOpen(false)}>
              Food safety
            </NavLink>
            <NavLink to="/contact" onClick={() => setOpen(false)}>
              Contact
            </NavLink>
            <div className="mobile-auth">
              <Link
                to={user ? "/app" : "/login"}
                onClick={() => setOpen(false)}
              >
                {user ? "My dashboard" : "Log in"}
              </Link>
            </div>
          </nav>
          <div className="header-actions">
            {user ? (
              <Link className="btn btn-primary" to="/app">
                My dashboard
              </Link>
            ) : (
              <>
                <Link className="login-link" to="/login">
                  Log in
                </Link>
                <Link className="btn btn-primary" to="/register">
                  Join the movement
                </Link>
              </>
            )}
            <button
              className="menu-toggle icon-button"
              aria-label={open ? "Close navigation" : "Open navigation"}
              aria-expanded={open}
              onClick={() => setOpen(!open)}
            >
              {open ? <X /> : <Menu />}
            </button>
          </div>
        </div>
      </header>
      <main id="main">
        <Outlet />
      </main>
      <footer className="public-footer">
        <div className="container">
          <div className="footer-top">
            <div>
              <Brand light />
              <p>
                Good food deserves a second chance.
                <br />
                Let’s make sure it gets one.
              </p>
              <span className="footer-tag">
                <Leaf size={16} /> Less waste. More possibility.
              </span>
            </div>
            <div>
              <h4>Explore</h4>
              <Link to="/about">Our mission</Link>
              <Link to="/how-it-works">How it works</Link>
              <Link to="/food-safety">Food safety</Link>
            </div>
            <div>
              <h4>Get involved</h4>
              <Link to="/register?role=DONOR">Donate food</Link>
              <Link to="/register?role=NGO">Register your NGO</Link>
              <Link to="/register?role=VOLUNTEER">Become a volunteer</Link>
            </div>
            <div>
              <h4>We’re here to help</h4>
              <Link to="/contact">Contact & support</Link>
              <Link to="/login">Your account</Link>
              <p>
                Built around community.
                <br />
                Made for real impact.
              </p>
            </div>
          </div>
          <div className="footer-bottom">
            <span>
              © {new Date().getFullYear()} Second Serve. Every portion matters.
            </span>
            <span>
              Made with purpose <Heart size={14} />
            </span>
          </div>
        </div>
      </footer>
    </>
  );
}
