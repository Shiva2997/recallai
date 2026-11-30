import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../App";

const NAV = [
  ["/", "Dashboard"],
  ["/revision", "Revision"],
  ["/subjects", "Subjects"],
  ["/analytics", "Analytics"],
  ["/profile", "Profile"],
];

export default function Layout() {
  const { user, signOut } = useAuth();
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="logo">R</span>
          <div>
            <strong>RecallAI</strong>
            <small>Personalised learning</small>
          </div>
        </div>
        <nav>
          {NAV.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) => (isActive ? "active" : "")}>
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-foot">
          <span>{user?.name}</span>
          <button className="link" onClick={signOut}>Sign out</button>
        </div>
      </aside>
      <main className="content">
        <Outlet />
      </main>
    </div>
  );
}
