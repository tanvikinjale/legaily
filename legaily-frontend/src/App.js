import React from "react";
import { BrowserRouter as Router, Navigate, Route, Routes } from "react-router-dom";
import Header from "./components/Header"; // Import Header component
import QueryPage from "./components/QueryPage"; // Import QueryPage component
import Translate from "./components/Translate"; // Import Translate component
import ShareDocument from "./components/ShareDocument";
import Profile from "./components/Profile";
import Home from "./components/Home";
import Docai from "./components/Docai";
import SignUp from "./components/Signup";
import SignIn from "./components/SignIn";
import AvailableDocuments from "./components/AvailableDocuments";
import CaseDetail from "./components/CaseDetail";
import Drafts from "./components/Drafts";
import AdvDiary from "./components/AdvDiary";
import PrivateRoute from "./components/PrivateRoutes"; // Import PrivateRoute

const App = () => {
  return (
    <Router>
      <Header /> {/* Display the header on all pages */}
      <Routes>
        {/* Route for the home page */}
        <Route path="/idk" element={<Translate />} />
        <Route path="/" element={<Home />} />
        <Route path="/home" element={<Home />} />
        <Route path="/available-documents" element={<AvailableDocuments />} />
        {/* In-app judgment reader, reached from a search result */}
        <Route path="/case/:tid" element={<CaseDetail />} />
        {/* Route for QueryPage */}
        <Route path="/query-page" element={<QueryPage />} />
        <Route path="/doc.ai" element={<Docai />} />
        <Route path="/sign-up" element={<SignUp />} />
        <Route path="/sign-in" element={<SignIn />} />
        <Route path="/adv.diary" element={<AdvDiary />} />
        {/* Protected Routes */}
        <Route
          path="/share"
          element={
            <PrivateRoute>
              <ShareDocument />
            </PrivateRoute>
          }
        />
        <Route
          path="/profile"
          element={
            <PrivateRoute>
              <Profile />
            </PrivateRoute>
          }
        />
        {/* /judge-view and /lawyer-view were one feature split across two
            screens by role, with nothing enforcing the roles. Both now
            redirect rather than 404, so old links keep working. */}
        <Route path="/judge-view" element={<Navigate to="/share" replace />} />
        <Route path="/lawyer-view" element={<Navigate to="/share" replace />} />
        <Route
          path="/drafts"
          element={
            <PrivateRoute>
              <Drafts />
            </PrivateRoute>
          }
        />
      </Routes>
    </Router>
  );
};

export default App;
