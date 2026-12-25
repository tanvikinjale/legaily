import React, { useState } from "react";
import { useLocation, Link } from "react-router-dom";
import { describeResetError, resetPassword } from "../auth/AuthContext";
import AuthCard from "./AuthCard";

const ForgotPassword = () => {
  const location = useLocation();
  // Carried over from the sign-in form, so it needn't be typed twice.
  const [email, setEmail] = useState(location.state?.email ?? "");
  const [sentTo, setSentTo] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await resetPassword(email);
      setSentTo(email);
    } catch (err) {
      setError(describeResetError(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthCard
      title="Reset your password"
      pitch="Sign in to upload your document"
    >
      {sentTo ? (
        <div role="status" className="mt-2 text-[14px] text-ink-muted">
          <p>
            If <strong className="break-all text-ink">{sentTo}</strong> has an
            account, a link to set a new password is on its way.
          </p>
          <p className="mt-2">
            It can take a few minutes. Check your spam folder too.
          </p>
          <button
            type="button"
            onClick={() => setSentTo("")}
            className="mt-4 font-semibold text-brand-dark hover:underline"
          >
            Use a different email or send again
          </button>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="mt-2 flex flex-col">
          <p className="text-[14px] text-ink-muted">
            Enter your email and we&apos;ll send you a link to set a new
            password.
          </p>
          <label htmlFor="reset-email" className="mt-5 field-label">
            Email
          </label>
          <input
            autoFocus
            id="reset-email"
            type="email"
            name="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            placeholder="Email"
            className="field mt-1.5"
          />
          {error && (
            <p role="alert" className="mt-4 text-[14px] text-red-600">
              {error}
            </p>
          )}
          <button type="submit" disabled={busy} className="btn mt-6 w-full">
            {busy ? "Sending…" : "Send reset link"}
          </button>
        </form>
      )}

      <p className="mt-6 text-center text-[14px] text-ink-muted">
        <Link
          to="/sign-in"
          replace
          state={{ ...location.state, email }}
          className="font-semibold text-brand-dark hover:underline"
        >
          Back to sign in
        </Link>
      </p>
    </AuthCard>
  );
};

export default ForgotPassword;
