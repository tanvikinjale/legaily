import React, { useState } from "react";
import signupImage from "../assets/signup.png";
import logo from "../assets/logo.png";
import { useLocation, Link } from "react-router-dom";
import { describeSignUpError, signUp } from "../auth/AuthContext";
import GoogleButton from "./GoogleButton";

const SignUp = () => {
  const location = useLocation();
  const [formData, setFormData] = useState({
    email: "",
    password: "",
    confirmPassword: "",
  });

  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const handleChange = (e) => {
    setFormData({ ...formData, [e.target.name]: e.target.value });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    if (formData.password !== formData.confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      // Also signs you in; AuthModal navigates away once the session appears.
      await signUp(formData.email, formData.password);
    } catch (err) {
      setError(describeSignUpError(err));
      setBusy(false);
    }
  };

  // Visual layer mirrors the Figma "signup" frame (node 84:32), which is the
  // login card with an extra confirm-password field. Tokens live in
  // tailwind.config.js.
  const fieldClass =
    "mt-1.5 h-[30px] w-full rounded-[4px] border border-brand px-2 text-[11px] text-ink placeholder:text-ink-faint focus:outline-none focus:ring-1 focus:ring-brand";
  const labelClass = "text-[11px] font-bold text-ink";

  return (
    <div className="w-full max-w-[802px] overflow-hidden rounded-[32px] md:rounded-card bg-white shadow-brand-card flex flex-col md:flex-row">
      {/* Left: illustration panel */}
      <div className="relative hidden w-full md:w-[43%] bg-brand-soft md:flex flex-col justify-center items-center px-6 py-8">
        <img
          src={signupImage}
          alt=""
          className="w-full max-w-[300px] object-contain"
        />
        <p className="mt-6 font-poppins text-[12px] leading-snug text-black/80">
          Create an account to translate, summarize and simplify your legal
          documents, and keep your case files in one place.
        </p>
      </div>

      {/* Right: form panel */}
      <div className="w-full md:w-[57%] px-8 sm:px-12 py-8 flex flex-col">
        <img src={logo} alt="Legaily" className="h-[72px] w-auto self-center" />

        <form onSubmit={handleSubmit} className="mt-3 flex flex-col">
          {/* Design labels this "Username"; kept as Email because the
              field is bound to an email the API validates as one. */}
          <label htmlFor="signup-email" className={labelClass}>
            Email
          </label>
          <input
            autoFocus
            id="signup-email"
            type="email"
            name="email"
            value={formData.email}
            onChange={handleChange}
            required
            placeholder="Email"
            className={fieldClass}
          />

          <label htmlFor="signup-password" className={`mt-3 ${labelClass}`}>
            Password
          </label>
          <input
            id="signup-password"
            type="password"
            name="password"
            value={formData.password}
            onChange={handleChange}
            required
            placeholder="Password"
            className={fieldClass}
          />

          <label htmlFor="signup-confirm" className={`mt-3 ${labelClass}`}>
            Confirm Password
          </label>
          <input
            id="signup-confirm"
            type="password"
            name="confirmPassword"
            value={formData.confirmPassword}
            onChange={handleChange}
            required
            placeholder="Confirm Password"
            className={fieldClass}
          />

          {error && (
            <p role="alert" className="mt-4 text-[12px] text-red-600">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={busy}
            className="mt-6 h-[35px] w-full rounded-[4px] bg-brand text-[15px] font-bold text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {busy ? "Creating account…" : "Sign Up"}
          </button>
        </form>

        <GoogleButton busy={busy} setBusy={setBusy} setError={setError} />

        <p className="mt-6 text-center text-[12px] text-ink-faint">
          Already have an account?{" "}
          <Link
            to="/sign-in"
            replace
            state={location.state}
            className="text-brand hover:underline"
          >
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
};

export default SignUp;
