import { createContext, useContext, useEffect, useState } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import api from "./api/client";
import Layout from "./components/Layout";
import Analytics from "./pages/Analytics";
import Dashboard from "./pages/Dashboard";
import Login from "./pages/Login";
import Profile from "./pages/Profile";
import Quiz from "./pages/Quiz";
import Revision from "./pages/Revision";
import Subjects from "./pages/Subjects";

const AuthCtx = createContext(null);
export const useAuth = () => useContext(AuthCtx);

export default function App() {
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!localStorage.getItem("recallai_token")) return setReady(true);
    api.get("/auth/me").then((r) => setUser(r.data)).catch(() => {}).finally(() => setReady(true));
  }, []);

  const signIn = (data) => {
    localStorage.setItem("recallai_token", data.access_token);
    setUser(data.user);
  };
  const signOut = () => {
    localStorage.removeItem("recallai_token");
    setUser(null);
  };

  if (!ready) return <div className="center muted">Loading…</div>;

  return (
    <AuthCtx.Provider value={{ user, setUser, signIn, signOut }}>
      <Routes>
        <Route path="/login" element={user ? <Navigate to="/" /> : <Login />} />
        <Route element={user ? <Layout /> : <Navigate to="/login" />}>
          <Route path="/" element={<Dashboard />} />
          <Route path="/subjects" element={<Subjects />} />
          <Route path="/quiz" element={<Quiz />} />
          <Route path="/revision" element={<Revision />} />
          <Route path="/analytics" element={<Analytics />} />
          <Route path="/profile" element={<Profile />} />
        </Route>
        <Route path="*" element={<Navigate to="/" />} />
      </Routes>
    </AuthCtx.Provider>
  );
}
