import axios from "axios";

const TOKEN_KEY = "trustchain.tokens";

export const tokens = {
  get() {
    try {
      return JSON.parse(localStorage.getItem(TOKEN_KEY)) || null;
    } catch {
      return null;
    }
  },
  set(value) {
    if (value) localStorage.setItem(TOKEN_KEY, JSON.stringify(value));
    else localStorage.removeItem(TOKEN_KEY);
  },
};

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "/api",
  timeout: 30000,
});

api.interceptors.request.use((config) => {
  const access = tokens.get()?.access;
  if (access) config.headers.Authorization = `Bearer ${access}`;
  return config;
});

// Refresh the access token once when it expires, then retry the request.
let refreshing = null;
let onSessionExpired = () => {};
export function setSessionExpiredHandler(fn) {
  onSessionExpired = fn;
}

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    const stored = tokens.get();
    const isAuthCall = original?.url?.startsWith("/auth/login") || original?.url?.startsWith("/auth/refresh");
    if (error.response?.status === 401 && stored?.refresh && !original._retry && !isAuthCall) {
      original._retry = true;
      try {
        refreshing =
          refreshing ||
          axios
            .post(`${api.defaults.baseURL}/auth/refresh/`, { refresh: stored.refresh })
            .then(({ data }) => {
              tokens.set({ access: data.access, refresh: data.refresh || stored.refresh });
              return data.access;
            })
            .finally(() => {
              refreshing = null;
            });
        const access = await refreshing;
        original.headers.Authorization = `Bearer ${access}`;
        return api(original);
      } catch {
        tokens.set(null);
        onSessionExpired();
      }
    }
    return Promise.reject(error);
  }
);

const UNREACHABLE = "Cannot reach the TrustChain API. Is the Django server running on port 8000?";

/**
 * Human-readable message from an API error. The backend always sends {detail, code, errors};
 * never returns an empty string, because callers treat an empty message as "no error".
 */
export function errorMessage(error, fallback = "Something went wrong. Try again.") {
  if (!error) return fallback;
  if (error.code === "ERR_NETWORK") return UNREACHABLE;
  if (error.code === "ECONNABORTED") return "The server took too long to respond.";
  const status = error.response?.status;
  const data = error.response?.data;
  if (typeof data?.detail === "string" && data.detail.trim()) return data.detail;
  // Django always answers with JSON. An empty or HTML 5xx comes from the dev proxy when Django is down.
  if (status >= 500 && (!data || typeof data === "string")) return UNREACHABLE;
  if (typeof data === "string" && data.trim() && data.length < 200) return data;
  return error.message || fallback;
}

export function fieldErrors(error) {
  const errors = error?.response?.data?.errors;
  if (!errors || typeof errors !== "object") return {};
  const out = {};
  for (const [key, value] of Object.entries(errors)) {
    out[key] = Array.isArray(value) ? String(value[0]) : typeof value === "string" ? value : "";
  }
  return out;
}

export default api;
