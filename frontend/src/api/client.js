const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000/api";

function getToken() {
  return localStorage.getItem("token");
}

export async function api(endpoint, options = {}) {
  const token = getToken();
  const headers = {
    "Content-Type": "application/json",
    ...(token && { Authorization: `Bearer ${token}` }),
    ...options.headers,
  };
  const res = await fetch(`${API_BASE}${endpoint}`, { ...options, headers });
  if (res.status === 401) {
    localStorage.removeItem("token");
    window.location.href = "/login";
    throw new Error("Unauthorized");
  }
  if (!res.ok) {
    // FastAPI errors arrive as `{ detail: ... }` where `detail` is one of:
    //   string    → unauthenticated / not-found / generic abort
    //   object    → app-level structured failure with at least `.message`
    //   array     → request validation errors (one entry per failed field)
    const payload = await res.json().catch(() => null);
    const detail = payload?.detail;

    let humanMessage;
    if (typeof detail === "string" && detail.length > 0) {
      humanMessage = detail;
    } else if (detail && typeof detail === "object" && !Array.isArray(detail)) {
      humanMessage = detail.message ?? `Request failed (${res.status})`;
    } else if (Array.isArray(detail)) {
      humanMessage = detail
        .map((entry) => entry?.msg ?? entry?.message ?? "validation error")
        .join("; ");
    } else {
      humanMessage = res.statusText || `Request failed (${res.status})`;
    }

    const failure = new Error(humanMessage);
    failure.status = res.status;
    failure.detail = detail;
    throw failure;
  }
  if (res.status === 204) return;
  return res.json();
}

export const authApi = {
  login: (email, password) =>
    api("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  register: (data) =>
    api("/auth/register", {
      method: "POST",
      body: JSON.stringify(data),
    }),
};

export const postsApi = {
  list: (params = {}) => {
    const q = new URLSearchParams(params).toString();
    return api(`/posts${q ? `?${q}` : ""}`);
  },
  get: (id) => api(`/posts/${id}`),
  create: (data) =>
    api("/posts", { method: "POST", body: JSON.stringify(data) }),
  update: (id, data) =>
    api(`/posts/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  delete: (id) => api(`/posts/${id}`, { method: "DELETE" }),
};

export const seriesApi = {
  list: () => api("/series"),
  create: (data) =>
    api("/series", { method: "POST", body: JSON.stringify(data) }),
  delete: (id) => api(`/series/${id}`, { method: "DELETE" }),
};
