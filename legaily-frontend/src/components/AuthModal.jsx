import React, { useEffect, useRef } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { X } from "lucide-react";
import { useAuth } from "../auth/AuthContext";

const AFTER_SIGN_IN = "/doc.ai";

/** Popup shell for the sign-in and sign-up forms, over a blurred landing page.
 *
 *  A native <dialog>: showModal() makes everything behind it inert, traps
 *  focus and handles Esc, none of which a styled <div> gets for free.
 *
 *  This is also the one place that moves you on after authenticating. The
 *  forms only sign in; once the session shows up here, you go to the page
 *  that sent you (`state.from`) or the default. */
const AuthModal = ({ label, children }) => {
  const { user, loading } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const dialogRef = useRef(null);
  const open = !loading && !user;

  useEffect(() => {
    if (!open) return undefined;
    const dialog = dialogRef.current;
    if (!dialog.open) dialog.showModal();

    // Stop the page behind from scrolling, padding by the scrollbar's width
    // so it doesn't shift sideways when the scrollbar goes.
    const root = document.documentElement;
    const scrollbar = window.innerWidth - root.clientWidth;
    root.style.overflow = "hidden";
    root.style.paddingRight = `${scrollbar}px`;
    return () => {
      root.style.overflow = "";
      root.style.paddingRight = "";
    };
  }, [open]);

  if (user) {
    return <Navigate to={location.state?.from ?? AFTER_SIGN_IN} replace />;
  }
  if (loading) return null;

  const close = () => navigate("/", { replace: true });
  const closeIfOutside = (e) => {
    if (e.target === e.currentTarget) close();
  };

  return (
    <dialog
      ref={dialogRef}
      aria-label={label}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      className="m-0 h-full max-h-none w-full max-w-none overflow-y-auto bg-black/30 p-0 font-jakarta backdrop-blur-md backdrop:bg-transparent"
    >
      {/* mousedown, not click: selecting text in a field and letting go
          outside the card must not close the popup. */}
      <div
        onMouseDown={closeIfOutside}
        className="flex min-h-full items-center justify-center p-4"
      >
        <div className="relative w-full max-w-[802px]">
          {children}
          {/* Last in the DOM so the email field gets the initial focus. */}
          <button
            type="button"
            onClick={close}
            aria-label="Close"
            className="absolute right-5 top-5 flex h-9 w-9 items-center justify-center rounded-full text-ink-muted transition-colors hover:bg-black/5 hover:text-ink"
          >
            <X size={20} />
          </button>
        </div>
      </div>
    </dialog>
  );
};

export default AuthModal;
