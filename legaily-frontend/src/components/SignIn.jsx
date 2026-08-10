import React, { useState } from "react";
import axios from "axios";
import signinImage from "../assets/signin.png";
import logo from "../assets/logo.png";
import { useNavigate, Link } from "react-router-dom"; // Import useNavigate
import { API_BASE_URL } from "../api/config";

const SignIn = () => {
  const navigate = useNavigate();

  const [formData, setFormData] = useState({
    email: "",
    password: "",
  });

  const handleChange = (e) => {
    setFormData({ ...formData, [e.target.name]: e.target.value });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    try {
      const user = await axios.post(
        `${API_BASE_URL}/api/auth/login`,
        {
          email: formData.email,
          password: formData.password,
        }
      );
      // This is the single place session state is written — Signup.jsx
      // deliberately writes none, since registering is not signing in.
      // Guarded because storing `undefined` here would still satisfy
      // PrivateRoutes.jsx's `!!localStorage.getItem('userId')` check and
      // fake a logged-in state.
      const account = user.data?.user;
      if (!account?.uid) {
        throw new Error("Unexpected response from server.");
      }
      localStorage.setItem("userId", account.uid);
      localStorage.setItem("email", account.email ?? "");
      navigate("/home");
    } catch (error) {
      // error.response is undefined when the request never reached the
      // server (network down, CORS, wrong REACT_APP_API_URL) — reading
      // .data off it threw and masked the real cause.
      console.error("Login error:", error.response?.data ?? error);
      alert(
        error.response?.data?.error ||
          "Invalid credentials, please try again."
      );
    }
  };

  // Visual layer follows the Figma "login" frame (node 37:536): a centred
  // card floating on a dimmed backdrop, peach illustration panel on the
  // left, form on the right. Design has no Figma variables, so colours and
  // type come from the tokens in tailwind.config.js.
  return (
    <div className="min-h-[92vh] w-full bg-white flex items-center justify-center p-4 font-jakarta">
      <div className="w-full max-w-[802px] overflow-hidden rounded-[32px] md:rounded-card bg-white shadow-brand-card flex flex-col md:flex-row">
        {/* Left: illustration panel */}
        <div className="relative w-full md:w-[43%] bg-brand-soft flex flex-col justify-center items-center px-6 py-8">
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

            <button
              type="submit"
              className="mt-7 h-[35px] w-full rounded-[4px] bg-brand text-[15px] font-bold text-white transition-opacity hover:opacity-90"
            >
              Login
            </button>
          </form>

          <div className="mt-6 flex items-center gap-3">
            <span className="h-px flex-1 bg-ink-faint/40" />
            <span className="text-[15px] text-ink-faint/60">Or</span>
            <span className="h-px flex-1 bg-ink-faint/40" />
          </div>

          <p className="mt-8 text-center text-[12px] text-ink-faint">
            Do not have an account?{" "}
            <Link to="/sign-up" className="text-brand hover:underline">
              Create a new account
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
};

export default SignIn;
