import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import toast from "react-hot-toast";
import api, { errorMessage, setSessionExpiredHandler, tokens } from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(Boolean(tokens.get()));
  const [connectionError, setConnectionError] = useState(null);

  const refreshUser = useCallback(async () => {
    const { data } = await api.get("/auth/me/");
    setUser(data);
    return data;
  }, []);

  const restoreSession = useCallback(async () => {
    if (!tokens.get()) return setLoading(false);
    setLoading(true);
    try {
      await refreshUser();
      setConnectionError(null);
    } catch (err) {
      // Only a rejected token ends the session. If the API is unreachable, keep the
      // tokens and offer a retry instead of logging the user out.
      if (err.response?.status === 401) tokens.set(null);
      else setConnectionError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [refreshUser]);

  useEffect(() => {
    setSessionExpiredHandler(() => {
      setUser(null);
      toast("Your session ended. Log in again.");
    });
    restoreSession();
  }, [restoreSession]);

  const login = useCallback(async (username, password) => {
    const { data } = await api.post("/auth/login/", { username, password });
    tokens.set({ access: data.access, refresh: data.refresh });
    setUser(data.user);
    return data.user;
  }, []);

  const register = useCallback(async (form) => {
    const { data } = await api.post("/auth/register/", form);
    tokens.set({ access: data.access, refresh: data.refresh });
    setUser(data.user);
    return data.user;
  }, []);

  const logout = useCallback(async () => {
    const refresh = tokens.get()?.refresh;
    try {
      if (refresh) await api.post("/auth/logout/", { refresh });
    } catch {
      // The token may already be expired; local sign-out still happens.
    }
    tokens.set(null);
    setUser(null);
  }, []);

  const value = useMemo(
    () => ({ user, loading, connectionError, restoreSession, login, register, logout, refreshUser, setUser }),
    [user, loading, connectionError, restoreSession, login, register, logout, refreshUser]
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}
