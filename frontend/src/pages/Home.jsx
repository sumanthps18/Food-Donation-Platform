import { Link } from "react-router-dom";
import {
  Leaf,
  Heart,
  Truck,
  HandHeart,
  Check,
  ShieldCheck,
  Utensils,
  MapPin,
  Sprout,
  Building2,
  PackageCheck,
  Users,
  Plus,
} from "lucide-react";
import { useApi } from "../hooks/useApi";
import { number } from "../lib/format";
const foodPhoto = "/images/hero-food.jpg";
export default function Home() {
  const { data, error } = useApi("/impact");
  const metrics = [
    ["meals_donated", "Meals shared", Utensils],
    ["food_waste_prevented_kg", "kg of food rescued", Leaf],
    ["ngos_helped", "NGOs supported", HandHeart],
    ["volunteers", "Community volunteers", Users],
  ];
  return (
    <>
      <section className="hero">
        <div className="container hero-grid">
          <div className="hero-copy">
            <div className="eyebrow hero-eyebrow">
              <span className="tiny-leaf">
                <Leaf size={14} />
              </span>{" "}
              GOOD FOOD. GREATER PURPOSE.
            </div>
            <h1>
              A little less waste.
              <br />A lot more <span>good.</span>
            </h1>
            <p>
              Your surplus can be someone’s next meal. Connect with local NGOs
              and volunteers to put good food where it belongs.
            </p>
            <div className="hero-actions">
              <Link
                className="btn btn-primary btn-large"
                to="/register?role=DONOR"
              >
                <Plus size={19} /> Donate food
              </Link>
              <Link
                className="btn btn-outline btn-large"
                to="/register?role=VOLUNTEER"
              >
                Become a volunteer
              </Link>
            </div>
            <div className="hero-reassurance">
              <span>
                <Check size={16} /> Free to join
              </span>
              <span>
                <Check size={16} /> Community powered
              </span>
              <span>
                <Check size={16} /> Every portion counts
              </span>
            </div>
            <div className="hero-bottom-note">
              <span className="note-icon">
                <Heart size={19} />
              </span>
              <p>
                From your kitchen.
                <br />
                <strong>To someone’s brighter day.</strong>
              </p>
            </div>
          </div>
          <div className="hero-visual">
            <div className="hero-photo">
              <img
                src={foodPhoto}
                alt="Fresh, colorful vegetables and a nourishing meal ready to share"
              />
              <div className="photo-overlay" />
              <div className="photo-caption">
                <span>GOOD FOOD SHOULD NEVER GO TO WASTE</span>
                <strong>
                  A second chance.
                  <br />A shared table.
                </strong>
              </div>
            </div>
            <div className="rescue-note">
              <span className="rescue-note-icon">
                <Sprout size={23} />
              </span>
              <div>
                <strong>Small act. Real impact.</strong>
                <span>Rescue food. Feed possibility.</span>
              </div>
            </div>
            <div className="circle-stamp">
              <Leaf size={23} />
              <span>
                GOOD FOOD
                <br />
                DOING GOOD
              </span>
            </div>
            <span className="hero-spark spark-one">✳</span>
            <span className="hero-spark spark-two">✳</span>
          </div>
        </div>
      </section>
      <section className="community-strip">
        <div className="container">
          <p>A place for everyone with something to give</p>
          <div>
            <span>
              <Utensils /> Restaurants
            </span>
            <span>
              <Building2 /> Local businesses
            </span>
            <span>
              <Heart /> Home kitchens
            </span>
            <span>
              <HandHeart /> NGOs
            </span>
            <span>
              <Truck /> Volunteers
            </span>
          </div>
        </div>
      </section>
      <section className="section impact-preview">
        <div className="container">
          <div className="section-heading">
            <div>
              <p className="eyebrow">THE DIFFERENCE WE MAKE</p>
              <h2>Good adds up.</h2>
            </div>
            <p>
              Every meal shared is a step toward
              <br />a more caring, less wasteful world.
            </p>
          </div>
          <div className="impact-metrics">
            {metrics.map(([key, label, Icon]) => (
              <div key={key}>
                <Icon size={25} />
                <strong>{data ? number(data[key]) : "—"}</strong>
                <span>{label}</span>
              </div>
            ))}
          </div>
          <p className="data-note">
            {error
              ? "Live impact is temporarily unavailable. Please check back soon."
              : "Live community impact, calculated from platform records. Meals and food rescued count completed donations."}
          </p>
        </div>
      </section>
      <section className="section how-section">
        <div className="container">
          <div className="section-heading centered">
            <p className="eyebrow">LESS FRICTION. MORE SHARING.</p>
            <h2>A simple journey. A meaningful destination.</h2>
            <p>From surplus to support, in a few thoughtful steps.</p>
          </div>
          <div className="steps-grid">
            <article>
              <span className="step-icon">
                <Utensils size={29} />
              </span>
              <h3>Share what you have</h3>
              <p>
                Add your surplus food, quantity, and pickup window. A few
                details can open a world of possibility.
              </p>
              <Link to="/register?role=DONOR">Start donating</Link>
            </article>
            <article>
              <span className="step-icon">
                <HandHeart size={29} />
              </span>
              <h3>Find the right match</h3>
              <p>
                Verified NGOs discover food nearby and request what their
                communities need.
              </p>
              <Link to="/register?role=NGO">Join as an NGO</Link>
            </article>
            <article>
              <span className="step-icon">
                <Truck size={29} />
              </span>
              <h3>Make the connection</h3>
              <p>
                Volunteers collect and deliver. Everyone follows the journey,
                right up to a confirmed handover.
              </p>
              <Link to="/register?role=VOLUNTEER">Volunteer with us</Link>
            </article>
          </div>
        </div>
      </section>
      <section className="section">
        <div className="container mission-split">
          <div className="mission-image">
            <img
              loading="lazy"
                src="/images/community-produce.jpg"
              alt="Fresh produce at a neighborhood food market"
            />
            <div className="mission-image-label">
              <MapPin size={19} /> Local food. Local impact.
            </div>
          </div>
          <div className="mission-copy">
            <p className="eyebrow">BUILT ON CARE</p>
            <h2>
              More than a meal.
              <br />A stronger community.
            </h2>
            <p>
              Good food brings us together. Second Serve helps neighbors,
              businesses, and organizations turn everyday surplus into everyday
              kindness.
            </p>
            <div className="mission-check">
              <ShieldCheck />
              <div>
                <h4>Trust at every handover</h4>
                <p>
                  Verified NGOs, clear food details, and a traceable journey.
                </p>
              </div>
            </div>
            <div className="mission-check">
              <PackageCheck />
              <div>
                <h4>Food safety comes first</h4>
                <p>
                  Preparation times, allergen details, and expiry checks keep
                  care at the center.
                </p>
              </div>
            </div>
            <Link className="btn btn-outline" to="/about">
              Get to know Second Serve
            </Link>
          </div>
        </div>
      </section>
      <section className="container final-cta">
        <div>
          <p className="eyebrow">THERE’S A PLACE FOR YOU HERE</p>
          <h2>
            Let’s make good food
            <br />
            go further.
          </h2>
          <p>One donation. One pickup. One community at a time.</p>
          <Link className="btn btn-lime btn-large" to="/register">
            Find your way to give
          </Link>
        </div>
        <div className="cta-art" aria-hidden="true">
          <span>
            <Leaf size={90} />
          </span>
          <span>
            <Heart size={40} />
          </span>
          <span>
            <Utensils size={42} />
          </span>
        </div>
      </section>
    </>
  );
}
