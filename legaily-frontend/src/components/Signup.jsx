import React, { useState } from "react";
import { useLocation, Link } from "react-router-dom";
import { describeSignUpError, signUp } from "../auth/AuthContext";
import GoogleButton from "./GoogleButton";
import AuthCard from "./AuthCard";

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

  const fieldClass = "field mt-1.5";
  const labelClass = "field-label";

  return (
    <AuthCard
      title="Create your account"
      pitch="Create an account to upload your document"
    >
      <form onSubmit={handleSubmit} className="mt-6 flex flex-col">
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
          <p role="alert" className="mt-4 text-[14px] text-red-600">
            {error}
          </p>
        )}

        <button type="submit" disabled={busy} className="btn mt-6 w-full">
          {busy ? "Creating account…" : "Create account"}
        </button>
      </form>

      <GoogleButton busy={busy} setBusy={setBusy} setError={setError} />

      <p className="mt-6 text-center text-[14px] text-ink-muted">
        Already have an account?{" "}
        <Link
          to="/sign-in"
          replace
          state={location.state}
          className="font-semibold text-brand-dark hover:underline"
        >
          Sign in
        </Link>
      </p>
    </AuthCard>
  );
};

export default SignUp;
