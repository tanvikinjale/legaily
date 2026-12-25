import { initializeApp } from "firebase/app";
import { getAuth } from "firebase/auth";

// The Firebase Web API key identifies the project; it is not a secret and is
// visible in any Firebase web app.
// authDomain hosts the page Google's sign-in popup returns to; email/password
// works without it.
const apiKey = process.env.REACT_APP_FIREBASE_API_KEY;
const authDomain = process.env.REACT_APP_FIREBASE_AUTH_DOMAIN;

// null when unconfigured, rather than letting getAuth() throw at import time
// and blank the whole app: the sign-in page can then say what's missing.
export const auth = apiKey ? getAuth(initializeApp({ apiKey, authDomain })) : null;

export const googleEnabled = Boolean(auth && authDomain);
