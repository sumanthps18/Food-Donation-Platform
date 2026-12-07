import { createContext, useContext, useEffect, useState } from "react";
import { api } from "../lib/api";
const AuthContext = createContext();
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const refresh = async () => {
    const response = await api.get("/auth/me");
    setUser(response.data);
    return response.data;
  };
  useEffect(() => {
    const expired = () => setUser(null);
    window.addEventListener("auth-expired", expired);
    if (sessionStorage.getItem("secondserve_token"))
      refresh()
        .catch(() => sessionStorage.removeItem("secondserve_token"))
        .finally(() => setLoading(false));
    else setLoading(false);
    return () => window.removeEventListener("auth-expired", expired);
  }, []);
  const login = async (values) => {
    const { data } = await api.post("/auth/login", values);
    sessionStorage.setItem("secondserve_token", data.access_token);
    setUser(data.user);
    return data.user;
  };
  const logout = async () => {
    try {
      await api.post("/auth/logout");
    } finally {
      sessionStorage.removeItem("secondserve_token");
      setUser(null);
    }
  };
  return (
    <AuthContext.Provider
      value={{ user, loading, login, logout, refresh, setUser }}
    >
      {children}
    </AuthContext.Provider>
  );
}
export const useAuth = () => useContext(AuthContext);
