import React from "react";
import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";

// Navigation only. What protects user data is the backend verifying the
// Firebase ID token on every request.
const PrivateRoute = () => {
  const location = useLocation();
  const { user, loading } = useAuth();

  if (loading) return null;
  // `from` lets SignIn return you to the page you asked for.
  return user ? (
    <Outlet />
  ) : (
    <Navigate to="/sign-in" replace state={{ from: location }} />
  );
};

export default PrivateRoute;
