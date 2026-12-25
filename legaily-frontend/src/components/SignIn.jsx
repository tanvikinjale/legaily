import React, { useState } from "react";
import { useLocation, Link } from "react-router-dom";
import { describeSignInError, signIn } from "../auth/AuthContext";
import GoogleButton from "./GoogleButton";
import AuthCard from "./AuthCard";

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

  return (
    <AuthCard title="Sign in" pitch="Sign in to upload your document">
      <form onSubmit={handleSubmit} className="mt-6 flex flex-col">
        {/* Design labels this "Username", but the field is bound to an
              email and the API validates it as one — labelling it
              "Username" would invite input that always fails. */}
        <label htmlFor="signin-email" className="field-label">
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
          className="field mt-1.5"
        />

        <label htmlFor="signin-password" className="mt-4 field-label">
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
          className="field mt-1.5"
        />

        <Link
          to="/forgot-password"
          replace
          state={{ ...location.state, email: formData.email }}
          className="mt-2 self-end text-[14px] font-semibold text-brand-dark hover:underline"
        >
          Forgot password?
        </Link>

        {error && (
          <p role="alert" className="mt-4 text-[14px] text-red-600">
            {error}
          </p>
        )}

        <button type="submit" disabled={busy} className="btn mt-6 w-full">
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>

      <GoogleButton busy={busy} setBusy={setBusy} setError={setError} />

      <p className="mt-6 text-center text-[14px] text-ink-muted">
        Do not have an account?{" "}
        <Link
          to="/sign-up"
          replace
          state={location.state}
          className="font-semibold text-brand-dark hover:underline"
        >
          Create a new account
        </Link>
      </p>
    </AuthCard>
  );
};

export default SignIn;
