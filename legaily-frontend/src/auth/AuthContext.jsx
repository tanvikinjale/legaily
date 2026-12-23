import React, { createContext, useContext, useEffect, useState } from "react";
import {
  GoogleAuthProvider,
  createUserWithEmailAndPassword,
  onAuthStateChanged,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signInWithPopup,
  signOut,
} from "firebase/auth";
import { auth } from "../api/firebase";

const AuthContext = createContext({ user: null, loading: false });

export const useAuth = () => useContext(AuthContext);

/** Firebase owns the session (stored and refreshed by its SDK); this mirrors
 *  it into React. `loading` is true until the stored session has been read,
 *  so a page refresh doesn't briefly look signed out. */
export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(Boolean(auth));

  useEffect(() => {
    // Left behind by the old scheme, where these two keys WERE the session.
    localStorage.removeItem("userId");
    localStorage.removeItem("email");

    if (!auth) return undefined;
    return onAuthStateChanged(auth, (next) => {
      setUser(next);
      setLoading(false);
    });
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading }}>
      {children}
    </AuthContext.Provider>
  );
};

const requireAuth = () => {
  if (!auth) {
    throw new Error("Sign-in is not configured (REACT_APP_FIREBASE_API_KEY).");
  }
  return auth;
};

export const signIn = async (email, password) => {
  await signInWithEmailAndPassword(requireAuth(), email, password);
};

/** Creates the account and signs in to it. */
export const signUp = async (email, password) => {
  await createUserWithEmailAndPassword(requireAuth(), email, password);
};

/** Signs in with Google, creating the account on first use. */
export const signInWithGoogle = async () => {
  const provider = new GoogleAuthProvider();
  // Always offer the account chooser; otherwise a shared computer silently
  // reuses whichever Google account is signed in to the browser.
  provider.setCustomParameters({ prompt: "select_account" });
  await signInWithPopup(requireAuth(), provider);
};

/** Emails a reset link; Firebase hosts the page that sets the new password.
 *  An unknown address counts as success, so the form can't be used to find
 *  out which emails are registered. */
export const resetPassword = async (email) => {
  try {
    await sendPasswordResetEmail(requireAuth(), email);
  } catch (error) {
    if (error.code !== "auth/user-not-found") throw error;
  }
};

export const logOut = async () => {
  if (auth) await signOut(auth);
};

const MESSAGES = {
  "auth/network-request-failed":
    "Could not reach the sign-in service. Check your connection and try again.",
  "auth/too-many-requests":
    "Too many attempts. Please wait a few minutes and try again.",
};

/** Bad email, unknown account and wrong password share one message, so the
 *  form doesn't reveal which emails are registered. */
export const describeSignInError = (error) => {
  if (!error.code) return error.message;
  return MESSAGES[error.code] || "Invalid credentials, please try again.";
};

const SIGN_UP_MESSAGES = {
  ...MESSAGES,
  "auth/email-already-in-use":
    "An account with this email already exists. Try signing in instead.",
  "auth/invalid-email": "That doesn't look like a valid email address.",
  "auth/weak-password": "Please choose a password of at least 6 characters.",
};

export const describeSignUpError = (error) => {
  if (!error.code) return error.message;
  return (
    SIGN_UP_MESSAGES[error.code] ||
    "Could not create your account. Please try again."
  );
};

const GOOGLE_MESSAGES = {
  ...MESSAGES,
  "auth/popup-blocked":
    "Your browser blocked the Google window. Allow popups for this site and try again.",
  "auth/unauthorized-domain":
    "Google sign-in isn't enabled for this website address yet.",
};

/** Returns "" when the user simply closed Google's window: not an error. */
export const describeGoogleError = (error) => {
  if (
    error.code === "auth/popup-closed-by-user" ||
    error.code === "auth/cancelled-popup-request"
  ) {
    return "";
  }
  if (!error.code) return error.message;
  return (
    GOOGLE_MESSAGES[error.code] ||
    "Could not sign in with Google. Please try again."
  );
};

export const describeResetError = (error) => {
  if (!error.code) return error.message;
  if (error.code === "auth/invalid-email") {
    return SIGN_UP_MESSAGES[error.code];
  }
  return (
    MESSAGES[error.code] || "Could not send the reset email. Please try again."
  );
};
