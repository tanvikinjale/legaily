import React, { useState } from "react";
import signinImage from "../assets/signin.png";
import logo from "../assets/logo.png";
import { useLocation, Link } from "react-router-dom";
import { describeSignInError, signIn } from "../auth/AuthContext";
import GoogleButton from "./GoogleButton";

const SignIn = () => {
  const location = useLocation();

  const [formData, setFormData] = useState({
    email: location.state?.email ?? "",
    password: "",
  });

  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const handleChange = (e) => {
    setFormData({ ...formData, [e.target.name]: e.target.value });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      // AuthModal navigates away once the session appears.
      await signIn(formData.email, formData.password);
    } catch (err) {
      setError(describeSignInError(err));
      setBusy(false);
    }
  };

  // Visual layer follows the Figma "login" frame (node 37:536): a centred
  // card floating on a dimmed backdrop, peach illustration panel on the
  // left, form on the right. Design has no Figma variables, so colours and
  // type come from the tokens in tailwind.config.js.
  return (
    <div className="w-full max-w-[802px] overflow-hidden rounded-[32px] md:rounded-card bg-white shadow-brand-card flex flex-col md:flex-row">
      {/* Left: illustration panel */}
      <div className="relative hidden w-full md:w-[43%] bg-brand-soft md:flex flex-col justify-center items-center px-6 py-8">
        <img
          src={signinImage}
          alt=""
          className="w-full max-w-[300px] object-contain"
        />
        <p className="mt-6 font-poppins text-[12px] leading-snug text-black/80">
          Translate, summarize and simplify legal documents easily. Upload a
          document to get accurate translations in your regional language.
        </p>
      </div>

      {/* Right: form panel */}
      <div className="w-full md:w-[57%] px-8 sm:px-12 py-8 flex flex-col">
        <img src={logo} alt="Legaily" className="h-[72px] w-auto self-center" />

        <form onSubmit={handleSubmit} className="mt-4 flex flex-col">
          {/* Design labels this "Username", but the field is bound to an
              email and the API validates it as one — labelling it
              "Username" would invite input that always fails. */}
          <label
            htmlFor="signin-email"
            className="text-[11px] font-bold text-ink"
          >
            Email
          </label>
          <input
            autoFocus
            id="signin-email"
            type="email"
            name="email"
            value={formData.email}
            onChange={handleChange}
            required
            placeholder="Email"
            className="mt-1.5 h-[30px] w-full rounded-[4px] border border-brand px-2 text-[11px] text-ink placeholder:text-ink-faint focus:outline-none focus:ring-1 focus:ring-brand"
          />

          <label
            htmlFor="signin-password"
            className="mt-4 text-[11px] font-bold text-ink"
          >
            Password
          </label>
          <input
            id="signin-password"
            type="password"
            name="password"
            value={formData.password}
            onChange={handleChange}
            required
            placeholder="Password"
            className="mt-1.5 h-[30px] w-full rounded-[4px] border border-brand px-2 text-[11px] text-ink placeholder:text-ink-faint focus:outline-none focus:ring-1 focus:ring-brand"
          />

          <Link
            to="/forgot-password"
            replace
            state={{ ...location.state, email: formData.email }}
            className="mt-2 self-end text-[11px] text-brand hover:underline"
          >
            Forgot password?
          </Link>

          {error && (
            <p role="alert" className="mt-4 text-[12px] text-red-600">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={busy}
            className="mt-7 h-[35px] w-full rounded-[4px] bg-brand text-[15px] font-bold text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {busy ? "Signing in…" : "Login"}
          </button>
        </form>

        <GoogleButton busy={busy} setBusy={setBusy} setError={setError} />

        <p className="mt-6 text-center text-[12px] text-ink-faint">
          Do not have an account?{" "}
          <Link
            to="/sign-up"
            replace
            state={location.state}
            className="text-brand hover:underline"
          >
            Create a new account
          </Link>
        </p>
      </div>
    </div>
  );
};

export default SignIn;
