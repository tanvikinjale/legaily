import React, { useState } from "react";
import { useLocation, Link } from "react-router-dom";
import signinImage from "../assets/signin.png";
import logo from "../assets/logo.png";
import { describeResetError, resetPassword } from "../auth/AuthContext";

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
    <div className="flex w-full max-w-[802px] flex-col overflow-hidden rounded-[32px] bg-white shadow-brand-card md:flex-row md:rounded-card">
      <div className="hidden w-full flex-col items-center justify-center bg-brand-soft px-6 py-8 md:flex md:w-[43%]">
        <img
          src={signinImage}
          alt=""
          className="w-full max-w-[300px] object-contain"
        />
      </div>

      <div className="flex w-full flex-col px-8 py-8 sm:px-12 md:w-[57%]">
        <img src={logo} alt="Legaily" className="h-[72px] w-auto self-center" />
        <h2 className="mt-4 text-[18px] font-bold text-ink">
          Reset your password
        </h2>

        {sentTo ? (
          <div role="status" className="mt-2 text-[13px] text-ink-muted">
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
              className="mt-4 text-brand hover:underline"
            >
              Use a different email or send again
            </button>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="mt-2 flex flex-col">
            <p className="text-[13px] text-ink-muted">
              Enter your email and we&apos;ll send you a link to set a new
              password.
            </p>
            <label
              htmlFor="reset-email"
              className="mt-5 text-[11px] font-bold text-ink"
            >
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
              className="mt-1.5 h-[30px] w-full rounded-[4px] border border-brand px-2 text-[11px] text-ink placeholder:text-ink-faint focus:outline-none focus:ring-1 focus:ring-brand"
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
              {busy ? "Sending…" : "Send reset link"}
            </button>
          </form>
        )}

        <p className="mt-6 text-center text-[12px] text-ink-faint">
          <Link
            to="/sign-in"
            replace
            state={{ ...location.state, email }}
            className="text-brand hover:underline"
          >
            Back to sign in
          </Link>
        </p>
      </div>
    </div>
  );
};

export default ForgotPassword;
