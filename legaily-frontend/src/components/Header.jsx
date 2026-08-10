import React from "react";
import { Link, useLocation, useNavigate } from "react-router-dom"; // Import Link, useLocation, and useNavigate from react-router-dom
import logo from "../assets/logo.png"; // Assuming you have a logo image

const Header = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const userId = localStorage.getItem("userId"); // Check for user authentication status

  // Nav items intentionally follow the app's real routes rather than the
  // marketing nav shown on the Figma Home frame (Home/About Us/Contact
  // Us/Help) — those pages don't exist, and swapping them would be a
  // routing change, not a visual one. The Figma login frame shows this
  // same app nav, so the styling below is taken from there (node 37:525).
  //
  // [label, path] rather than deriving the path from the label — "Case Law"
  // lives at /available-documents, and slugifying the label would point the
  // link at a route that doesn't exist. Routes stay as they are so existing
  // links and bookmarks keep working.
  const navItems = [
    ["Home", "/home"],
    ["Doc.AI", "/doc.ai"],
    ["Case Law", "/available-documents"],
    ["Chatbot", "/query-page"],
    // "Judge View" and "Lawyer View" were the same feature split by a role
    // nothing checked; they are one "Share" screen now.
    ["Share", "/share"],
    ["Drafts", "/drafts"],
    ["Adv.Diary", "/adv.diary"],
  ];

  // Function to handle logout
  const handleLogout = () => {
    localStorage.removeItem("userId");
    localStorage.removeItem("email"); // Remove userId from localStorage (or other token)
    navigate("/sign-in"); // Redirect to sign-in page after logout
  };

  return (
    // `sticky` rather than `fixed`: it keeps its 72px of layout space, so the
    // pages that size themselves against the header (Doc.AI and Drafts use
    // `lg:min-h-[calc(100vh-72px)]`) stay correct. `fixed` would remove it
    // from flow and push every one of those a header's height too tall.
    //
    // z-40 sits under the z-50 modals in AdvDiary and Drafts, so a dialog
    // and its backdrop cover the header rather than being sliced by it.
    //
    // The opaque background is load-bearing — content scrolls underneath,
    // and without it text shows through the bar.
    //
    // The hairline edge is a box-shadow, NOT `border-b`, on purpose: a
    // border adds a pixel to the header's height, which would make it 73px
    // and leave those calc(100vh-72px) pages one pixel too tall — exactly
    // the phantom scrollbar that calc was added to remove. A shadow paints
    // outside the box and costs no layout.
    <header className="sticky top-0 z-40 bg-white font-poppins shadow-[0_1px_0_0_rgba(154,154,154,0.25)]">
      <div className="container mx-auto flex items-center justify-between gap-4 px-4 py-2">
        <Link to="/" className="flex-shrink-0">
          <img src={logo} alt="Legaily Logo" className="h-14 w-auto" />
        </Link>

        <nav className="no-scrollbar flex-1 overflow-x-auto">
          <ul className="flex items-center justify-center gap-1 xl:gap-2 py-3">
            {navItems.map(([item, path]) => {
              const isActive = location.pathname === path;
              return (
                <li key={path}>
                  <Link
                    to={path}
                    className={`whitespace-nowrap rounded-full px-3 py-1.5 my-2 text-[15px]  transition-colors duration-200 text-md ${
                      isActive
                        ? "bg-gradient-to-r from-brand-from/25 to-brand-to/30 text-ink"
                        : "text-ink hover:text-brand"
                    }`}
                  >
                    {item}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>

        <div className="flex flex-shrink-0 items-center gap-3">
          {!userId ? (
            <>
              <Link to="/sign-up">
                <button className="h-[42px] w-[112px] rounded-pill border border-ink-muted text-[16px] font-semibold text-black transition-colors hover:bg-black/5">
                  Sign Up
                </button>
              </Link>
              <Link to="/sign-in">
                <button className="h-[42px] w-[112px] rounded-pill bg-brand-gradient text-[15px] font-semibold text-white transition-opacity hover:opacity-90">
                  Sign In
                </button>
              </Link>
            </>
          ) : (
            <div className="flex items-center space-x-2">
              {/* Profile — was a button with no handler; it now goes to the
                  profile page, which is the only thing it ever implied. */}
              <Link
                to="/profile"
                aria-label="Your profile"
                title="Your profile"
                className={`flex h-11 w-11 items-center justify-center rounded-full bg-gradient-to-b from-brand-from/20 to-brand-to/25 transition-opacity hover:opacity-90 ${
                  location.pathname === "/profile" ? "ring-2 ring-brand" : ""
                }`}
              >
                <span className="flex h-6 w-6 items-center justify-center rounded-full bg-ink-muted">
                  {/* User icon */}
                  <svg
                    xmlns="http://www.w3.org/2000/svg"
                    className="h-4 w-4 text-white"
                    viewBox="0 0 20 20"
                    fill="currentColor"
                  >
                    <path
                      fillRule="evenodd"
                      d="M10 9a3 3 0 100-6 3 3 0 000 6zm-7 9a7 7 0 1114 0H3z"
                      clipRule="evenodd"
                    />
                  </svg>
                </span>
              </Link>

              {/* Logout Button */}
              <button
                onClick={handleLogout}
                className="h-[42px] rounded-pill border border-brand px-5 text-[15px] font-semibold text-brand transition-colors hover:bg-brand/5"
              >
                Logout
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
};

export default Header;
