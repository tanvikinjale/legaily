import React, { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom"; // Import Link, useLocation, and useNavigate from react-router-dom
import { ChevronDown, LogOut, Menu, User, X } from "lucide-react";
import logo from "../assets/logo.png"; // Assuming you have a logo image
import { logOut, useAuth } from "../auth/AuthContext";

const Header = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const { user, loading } = useAuth();

  // Below `lg` the links don't fit, so they move into a menu.
  const [menuOpen, setMenuOpen] = useState(false);
  const menuButton = useRef(null);

  // location.key changes on every navigation, including Back and a tap on
  // the page you're already on.
  useEffect(() => setMenuOpen(false), [location.key]);

  useEffect(() => {
    if (!menuOpen) return undefined;
    const onKeyDown = (e) => {
      if (e.key !== "Escape") return;
      setMenuOpen(false);
      menuButton.current?.focus();
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [menuOpen]);

  // Nav items intentionally follow the app's real routes rather than the
  // marketing nav shown on the Figma Home frame (Home/About Us/Contact
  // Us/Help) — those pages don't exist, and swapping them would be a
  // routing change, not a visual one. The Figma login frame shows this
  // same app nav, so the styling below is taken from there (node 37:525).
  //
  // [label, path] rather than deriving the path from the label — "Case Search"
  // lives at /available-documents, and slugifying the label would point the
  // link at a route that doesn't exist. Routes stay as they are so existing
  // links and bookmarks keep working.
  const navItems = [
    ["Home", "/"],
    ["Doc.AI", "/doc.ai"],
    ["Case Search", "/available-documents"],
    ["Chatbot", "/query-page"],
    // Sharing (/share) is hidden for now: see "Document sharing" in CLAUDE.md.
    ["Drafts", "/drafts"],
    ["Diary", "/adv.diary"],
  ];

  // Function to handle logout
  const handleLogout = async () => {
    // Leave the private page first: signing out while on it would make
    // PrivateRoute open the sign-in popup.
    navigate("/");
    await logOut();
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
      <div className="mx-auto flex max-w-[1360px] items-center justify-between gap-4 px-4 py-1 sm:px-6 lg:px-12">
        <Link to="/" className="flex-shrink-0">
          <img src={logo} alt="Legaily Logo" className="h-16 w-auto" />
        </Link>

        <nav aria-label="Main" className="hidden flex-1 lg:block">
          {/* Signed out, every one of these would only ask you to sign in;
              the landing page's feature cards cover what the app does. */}
          {user && (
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
          )}
        </nav>

        <div className="flex flex-shrink-0 items-center gap-3">
          {loading ? null : !user ? (
            <>
              <Link to="/sign-up" className="btn-outline sm:min-w-[112px]">
                Sign Up
              </Link>
              <Link to="/sign-in" className="btn sm:min-w-[112px]">
                Sign In
              </Link>
            </>
          ) : (
            <>
              <ProfileMenu key={location.key} onLogout={handleLogout} />

              <button
                ref={menuButton}
                type="button"
                onClick={() => setMenuOpen((open) => !open)}
                aria-expanded={menuOpen}
                aria-controls="mobile-menu"
                aria-label={menuOpen ? "Close menu" : "Open menu"}
                className="flex h-11 w-11 items-center justify-center rounded-full text-ink transition-colors hover:bg-black/5 lg:hidden"
              >
                {menuOpen ? <X size={24} /> : <Menu size={24} />}
              </button>
            </>
          )}
        </div>
      </div>

      {user && menuOpen && (
        <div className="lg:hidden">
          {/* Dims the page; tapping it closes the menu. */}
          <div
            aria-hidden="true"
            onClick={() => setMenuOpen(false)}
            className="fixed inset-x-0 bottom-0 top-[72px] bg-black/30"
          />
          <nav
            id="mobile-menu"
            aria-label="Main"
            className="absolute inset-x-0 top-full max-h-[calc(100vh-72px)] overflow-y-auto rounded-b-[20px] bg-white px-4 pb-4 pt-2 shadow-lg"
          >
            <ul>
              {navItems.map(([item, path]) => (
                <li key={path}>
                  <MenuLink to={path} active={location.pathname === path}>
                    {item}
                  </MenuLink>
                </li>
              ))}
            </ul>
            <div className="mt-2 border-t border-line pt-2">
              <MenuLink to="/profile" active={location.pathname === "/profile"}>
                <User size={18} />
                Your profile
              </MenuLink>
              <button
                type="button"
                onClick={handleLogout}
                className="flex min-h-[48px] w-full items-center gap-3 rounded-[12px] px-4 text-[16px] font-medium text-brand hover:bg-brand/5"
              >
                <LogOut size={18} />
                Logout
              </button>
            </div>
          </nav>
        </div>
      )}
    </header>
  );
};

// Wide screens; below `lg` the same two entries are in the menu.
const ProfileMenu = ({ onLogout }) => {
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  const button = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const onPointerDown = (e) => {
      if (!box.current?.contains(e.target)) setOpen(false);
    };
    const onKeyDown = (e) => {
      if (e.key !== "Escape") return;
      setOpen(false);
      button.current?.focus();
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  return (
    <div
      ref={box}
      className="relative hidden lg:block"
      onBlur={(e) => {
        // Tabbing past the last entry closes it.
        if (e.relatedTarget && !box.current.contains(e.relatedTarget))
          setOpen(false);
      }}
    >
      <button
        ref={button}
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        aria-controls="profile-menu"
        aria-label="Your account"
        className="flex h-11 items-center gap-1 rounded-full bg-brand/10 px-3 text-ink transition-colors hover:bg-brand/20"
      >
        <User size={20} />
        <ChevronDown size={14} />
      </button>
      {open && (
        <div
          id="profile-menu"
          className="absolute right-0 top-full mt-2 w-48 rounded-[12px] border border-line bg-white p-1.5 shadow-lg"
        >
          <Link
            to="/profile"
            className="flex min-h-[42px] items-center gap-3 rounded-[8px] px-3 text-[14px] text-ink hover:bg-black/5"
          >
            <User size={16} />
            Your profile
          </Link>
          <button
            type="button"
            onClick={onLogout}
            className="flex min-h-[42px] w-full items-center gap-3 rounded-[8px] px-3 text-[14px] text-ink hover:bg-black/5"
          >
            <LogOut size={16} />
            Logout
          </button>
        </div>
      )}
    </div>
  );
};

const MenuLink = ({ to, active, children }) => (
  <Link
    to={to}
    aria-current={active ? "page" : undefined}
    className={`flex min-h-[48px] items-center gap-3 rounded-[12px] px-4 text-[16px] font-medium ${
      active ? "bg-brand/10 text-brand" : "text-ink hover:bg-black/5"
    }`}
  >
    {children}
  </Link>
);

export default Header;
