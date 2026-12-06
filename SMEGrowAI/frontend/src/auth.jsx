import { createContext, useContext, useEffect, useState } from "react";
import api from "./api";

const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  // on page load: if a token is saved, ask the backend who it belongs to
  useEffect(() => {
    if (!localStorage.getItem("token")) {
      setLoading(false);
      return;
    }
    api.get("/api/auth/me")
      .then((res) => setUser(res.data))
      .catch(() => localStorage.removeItem("token"))
      .finally(() => setLoading(false));
  }, []);

  async function authenticate(path, payload) {
    const res = await api.post(`/api/auth/${path}`, payload);
    localStorage.setItem("token", res.data.access_token);
    setUser(res.data.user);
  }

  const login = (email, password) => authenticate("login", { email, password });
  const signup = (email, password, business_name) =>
    authenticate("signup", { email, password, business_name });

  function logout() {
    localStorage.removeItem("token");
    setUser(null);
  }
  const refresh = () => api.get("/api/auth/me").then((res) => setUser(res.data));
  return (
    <AuthContext.Provider value={{ user, loading, login, signup, logout , refresh}}>
      {children}
    </AuthContext.Provider>
  );
}