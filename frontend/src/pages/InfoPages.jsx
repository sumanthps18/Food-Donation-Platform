import { Link } from "react-router-dom";
import {
  Leaf,
  ShieldCheck,
  Clock,
  PackageCheck,
  AlertTriangle,
  HandHeart,
  Truck,
  Utensils,
  MessageSquare,
  HelpCircle,
  UserRound,
  Check,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
export default function InfoPage({ type }) {
  const { user } = useAuth();
  const info = {
    about: [
      "OUR MISSION",
      "Good food deserves a second chance.",
      "We connect people who have surplus with people who can put it to good use.",
    ],
    "how-it-works": [
      "A SHARED EFFORT",
      "From extra portions to meaningful action.",
      "A transparent food rescue journey, with a role for everyone.",
    ],
    "food-safety": [
      "CARE COMES FIRST",
      "Share food with confidence.",
      "Honest information, thoughtful handling, and timely handovers are the foundation of every donation.",
    ],
    contact: [
      "LET’S HELP",
      "A little support goes a long way.",
      "Find the right next step for your question or concern.",
    ],
  }[type];
  return (
    <div className="info-page">
      <section className="info-hero container">
        <p className="eyebrow">{info[0]}</p>
        <h1>{info[1]}</h1>
        <p>{info[2]}</p>
      </section>
      <section className="container info-content">
        {type === "about" && (
          <>
            <div className="prose">
              <h2>A better destination for surplus.</h2>
              <p>
                Food can be available in one place and needed just a few streets
                away. Second Serve closes that gap by bringing donors, verified
                NGOs, and volunteers into one coordinated network.
              </p>
              <p>
                Restaurants, home kitchens, hotels, supermarkets, event
                organizers, and local businesses can share food that is still
                suitable to eat. NGOs request donations that meet their needs,
                and volunteers help move it safely.
              </p>
            </div>
            <div className="three-columns">
              <article className="panel">
                <Leaf className="text-green" />
                <h3>Less waste</h3>
                <p>
                  Give surplus food a useful destination before its
                  consume-before time.
                </p>
              </article>
              <article className="panel">
                <HandHeart className="text-green" />
                <h3>More connection</h3>
                <p>
                  Build relationships between donors and the organizations
                  serving their communities.
                </p>
              </article>
              <article className="panel">
                <ShieldCheck className="text-green" />
                <h3>Clear accountability</h3>
                <p>
                  Follow each request, pickup, delivery, and confirmation in one
                  place.
                </p>
              </article>
            </div>
            <div className="inline-cta">
              <h3>Your part can make a difference.</h3>
              <Link className="btn btn-primary" to="/register">
                Join Second Serve
              </Link>
            </div>
          </>
        )}
        {type === "how-it-works" && (
          <>
            <div className="journey-list">
              {[
                [
                  Utensils,
                  "Donors share surplus",
                  "Create a food listing with quantity, ingredients, allergens, preparation time, consume-before time, and pickup details. Keep it accurate and safely packaged.",
                ],
                [
                  HandHeart,
                  "Verified NGOs request food",
                  "NGOs register and submit a verification document. Once approved, they can explore nearby listings and receive recommendations based on needs, capacity, distance, and urgency.",
                ],
                [
                  Check,
                  "Donors confirm the match",
                  "The donor reviews requests and accepts the most suitable NGO. The donation becomes an available volunteer pickup.",
                ],
                [
                  Truck,
                  "Volunteers collect and deliver",
                  "A volunteer claims the task, follows the pickup instructions, and updates progress from collection through delivery.",
                ],
                [
                  Leaf,
                  "NGOs confirm the handover",
                  "The receiving NGO confirms completion. The completed meals contribute to real impact statistics, and participants can leave a review.",
                ],
              ].map(([Icon, title, body]) => (
                <article key={title}>
                  <span>
                    <Icon size={25} />
                  </span>
                  <div>
                    <h2>{title}</h2>
                    <p>{body}</p>
                  </div>
                </article>
              ))}
            </div>
            <Link className="btn btn-primary" to="/register">
              Take your first step
            </Link>
          </>
        )}
        {type === "food-safety" && (
          <>
            <div className="alert alert-warning">
              <AlertTriangle />
              <p>
                Only offer food you can confidently describe and safely share.
                Never donate spoiled, contaminated, or recalled food. If you are
                unsure about its condition, do not list it.
              </p>
            </div>
            <div className="two-columns">
              {[
                [
                  Clock,
                  "Be precise about time",
                  "Record the actual preparation time and a realistic consume-before time. Set a pickup window that leaves enough time for delivery and consumption.",
                ],
                [
                  PackageCheck,
                  "Package with care",
                  "Use clean, food-safe containers. Keep different foods separate, secure lids, and label the contents. Maintain suitable temperatures during storage and transport.",
                ],
                [
                  ShieldCheck,
                  "Share what’s inside",
                  "Declare known allergens, ingredients, and vegetarian or non-vegetarian status. Avoid describing food as allergen-free unless you can verify it.",
                ],
                [
                  HandHeart,
                  "Check at handover",
                  "Donors, volunteers, and NGOs should check the food and packaging. Decline a pickup or report a concern if food appears unsafe. Never rely on the app’s freshness label as a safety guarantee.",
                ],
              ].map(([Icon, title, body]) => (
                <article className="panel" key={title}>
                  <Icon className="text-green" />
                  <h3>{title}</h3>
                  <p>{body}</p>
                </article>
              ))}
            </div>
            <div className="prose">
              <h2>Keep safety local and practical.</h2>
              <p>
                These are platform sharing principles, not a substitute for
                applicable food safety requirements. Donors and receiving
                organizations remain responsible for safe handling and for
                following the rules that apply to their food and location.
              </p>
              <p>
                Expired listings cannot receive new requests. Timing labels
                describe the donor’s declared consume-before time; they do not
                independently certify food quality.
              </p>
            </div>
          </>
        )}
        {type === "contact" && (
          <>
            <div className="three-columns">
              <article className="panel">
                <MessageSquare className="text-green" />
                <h3>Report a concern</h3>
                <p>
                  Food quality, a missed pickup, or another transaction issue?
                  Submit a report so an administrator can review it.
                </p>
                <Link
                  className="btn btn-outline"
                  to={user ? "/app/complaints" : "/login"}
                >
                  {user ? "Open support center" : "Log in to report"}
                </Link>
              </article>
              <article className="panel">
                <UserRound className="text-green" />
                <h3>Account & verification</h3>
                <p>
                  Update your details and upload your NGO verification document
                  from your profile. Your review status appears there.
                </p>
                <Link
                  className="btn btn-outline"
                  to={user ? "/app/profile" : "/login"}
                >
                  Manage your account
                </Link>
              </article>
              <article className="panel">
                <HelpCircle className="text-green" />
                <h3>New to food rescue?</h3>
                <p>
                  Explore how donors, NGOs, and volunteers work together, from
                  the first listing to the final handover.
                </p>
                <Link className="btn btn-outline" to="/how-it-works">
                  See how it works
                </Link>
              </article>
            </div>
            <div className="faq">
              <h2>A few helpful answers</h2>
              {[
                [
                  "Is Second Serve free to join?",
                  "Yes. You can create a donor, NGO, or volunteer account and begin using the platform.",
                ],
                [
                  "Why does my NGO account need verification?",
                  "Administrators review organization details and the submitted document before an NGO can request donations. This helps build trust across the network.",
                ],
                [
                  "Can I change a food listing?",
                  "Donors can edit listings before acceptance. Once a donation has been accepted, follow its pickup workflow or contact support about an issue.",
                ],
                [
                  "Where can I see my report response?",
                  "Open Support & reports in your dashboard. Each report shows its status and any administrator response.",
                ],
              ].map(([q, a]) => (
                <details key={q}>
                  <summary>{q}</summary>
                  <p>{a}</p>
                </details>
              ))}
            </div>
          </>
        )}
      </section>
    </div>
  );
}
