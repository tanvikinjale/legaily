import React from "react";
import {
  BrowserRouter as Router,
  Navigate,
  Outlet,
  Route,
  Routes,
} from "react-router-dom";
import Header from "./components/Header"; // Import Header component
import QueryPage from "./components/QueryPage"; // Import QueryPage component
import Translate from "./components/Translate"; // Import Translate component
import ShareDocument from "./components/ShareDocument";
import Profile from "./components/Profile";
import Home from "./components/Home";
import Docai from "./components/Docai";
import SignUp from "./components/Signup";
import SignIn from "./components/SignIn";
import ForgotPassword from "./components/ForgotPassword";
import AvailableDocuments from "./components/AvailableDocuments";
import CaseDetail from "./components/CaseDetail";
import Drafts from "./components/Drafts";
import AdvDiary from "./components/AdvDiary";
import AuthModal from "./components/AuthModal";
import { AuthProvider } from "./auth/AuthContext";
import PrivateRoute from "./components/PrivateRoutes"; // Import PrivateRoute

// The public landing page. Sign-in and sign-up render into the Outlet as
// popups, so the page stays mounted (and keeps its scroll) behind them.
const Landing = () => (
  <>
    <Home />
    <Outlet />
  </>
);

const App = () => {
  return (
    <AuthProvider>
      <Router>
        <Header /> {/* Display the header on all pages */}
        <Routes>
          <Route element={<Landing />}>
            <Route path="/" element={null} />
            <Route
              path="/sign-in"
              element={
                <AuthModal label="Sign in">
                  <SignIn />
                </AuthModal>
              }
            />
            <Route
              path="/forgot-password"
              element={
                <AuthModal label="Reset your password">
                  <ForgotPassword />
                </AuthModal>
              }
            />
            <Route
              path="/sign-up"
              element={
                <AuthModal label="Create an account">
                  <SignUp />
                </AuthModal>
              }
            />
          </Route>
          <Route path="/home" element={<Navigate to="/" replace />} />

          {/* Everything else needs sign-in. Add new pages in here. */}
          <Route element={<PrivateRoute />}>
            <Route path="/idk" element={<Translate />} />
            <Route path="/available-documents" element={<AvailableDocuments />} />
            {/* In-app judgment reader, reached from a search result */}
            <Route path="/case/:tid" element={<CaseDetail />} />
            <Route path="/query-page" element={<QueryPage />} />
            <Route path="/doc.ai" element={<Docai />} />
            <Route path="/adv.diary" element={<AdvDiary />} />
            <Route path="/share" element={<ShareDocument />} />
            <Route path="/profile" element={<Profile />} />
            <Route path="/drafts" element={<Drafts />} />
            {/* /judge-view and /lawyer-view were one feature split across two
                screens by role, with nothing enforcing the roles. Both now
                redirect rather than 404, so old links keep working. */}
            <Route path="/judge-view" element={<Navigate to="/share" replace />} />
            <Route path="/lawyer-view" element={<Navigate to="/share" replace />} />
          </Route>
        </Routes>
      </Router>
    </AuthProvider>
  );
};

export default App;
