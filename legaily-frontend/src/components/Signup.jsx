import React, { useState } from "react";
import axios from "axios";
import signupImage from "../assets/signup.png";
import logo from "../assets/logo.png";
import { useNavigate, Link } from "react-router-dom"; // Import useNavigate
import { API_BASE_URL } from "../api/config";

const SignUp = () => {
  const navigate = useNavigate();
  const [formData, setFormData] = useState({
    email: "",
    password: "",
    confirmPassword: "",
  });

  const handleChange = (e) => {
    setFormData({ ...formData, [e.target.name]: e.target.value });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (formData.password !== formData.confirmPassword) {
      alert("Passwords do not match");
      return;
    }
    try {
      await axios.post(`${API_BASE_URL}/api/auth/register`, {
        email: formData.email,
        password: formData.password,
      });
      // Registration does not establish a session — this navigates to
      // /sign-in, and SignIn.jsx is the single place that writes session
      // state. Previously this stored `response.data.userId`, a field the
      // API has never returned (the shape is {message, user:{uid,...}}),
      // so localStorage got the string "undefined" — enough for
      // PrivateRoutes.jsx to treat you as logged in with a garbage id,
      // while `email` (needed by JudgeView/LawyerView) was never set at all.
      alert("Registered successfully — please sign in.");
      navigate("/sign-in");
    } catch (error) {
      // error.response is undefined when the request never reached the
      // server (network down, CORS, wrong REACT_APP_API_URL). Reading
      // .data off it threw, which masked the real failure with a
      // TypeError in the error handler itself.
      const message =
        error.response?.data?.error ||
        error.response?.data?.detail ||
        error.message ||
        "Registration failed. Please try again.";
      console.error("Registration error:", error.response?.data ?? error);
      alert(message);
    }
  };

  // Visual layer mirrors the Figma "signup" frame (node 84:32), which is the
  // login card with an extra confirm-password field. Tokens live in
  // tailwind.config.js.
  const fieldClass =
    "mt-1.5 h-[30px] w-full rounded-[4px] border border-brand px-2 text-[11px] text-ink placeholder:text-ink-faint focus:outline-none focus:ring-1 focus:ring-brand";
  const labelClass = "text-[11px] font-bold text-ink";

  return (
    <div className="min-h-[92vh] w-full bg-white flex items-center justify-center p-4 font-jakarta">
      <div className="w-full max-w-[802px] overflow-hidden rounded-[32px] md:rounded-card bg-white shadow-brand-card flex flex-col md:flex-row">
        {/* Left: illustration panel */}
        <div className="relative w-full md:w-[43%] bg-brand-soft flex flex-col justify-center items-center px-6 py-8">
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

            <button
              type="submit"
              className="mt-6 h-[35px] w-full rounded-[4px] bg-brand text-[15px] font-bold text-white transition-opacity hover:opacity-90"
            >
              Sign Up
            </button>
          </form>

          <div className="mt-5 flex items-center gap-3">
            <span className="h-px flex-1 bg-ink-faint/40" />
            <span className="text-[15px] text-ink-faint/60">Or</span>
            <span className="h-px flex-1 bg-ink-faint/40" />
          </div>

          <p className="mt-6 text-center text-[12px] text-ink-faint">
            Already have an account?{" "}
            <Link to="/sign-in" className="text-brand hover:underline">
              Sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
};

export default SignUp;
