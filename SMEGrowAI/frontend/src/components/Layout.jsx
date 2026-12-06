import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../auth";

export default function Layout() {
  const { user, logout } = useAuth();
  return (
    <div className="page">
      <header className="topbar">
        <strong>{user.business.name}</strong>
        <nav>
          <NavLink to="/" end>Dashboard</NavLink>
          <NavLink to="/data">Data</NavLink>
          <NavLink to="/settings">Settings</NavLink>
        </nav>
        <button className="secondary" onClick={logout}>Log out</button>
      </header>
      <Outlet />
    </div>
  );
}