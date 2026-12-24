const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

export type StaffUser = {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  is_staff: boolean;
  is_superuser: boolean;
  created_at: string;
  workspace: {
    id: string;
    name: string;
    role: string;
    plan: string;
  } | null;
};

export type PackageRow = {
  id: string;
  code: string;
  name: string;
  price_per_user_usd: number;
  max_devices: number;
  max_members: number;
  event_retention_days: number;
  trial_days: number;
  marketing_features: string[];
  is_active_listing: boolean;
};

export type FeatureRow = {
  id: string;
  code: string;
  name: string;
  description: string;
  price_per_user_usd: number;
  included_in_free: boolean;
  is_active_listing: boolean;
};

export type PendingPayment = {
  id: string;
  plan_code: string;
  monitored_seats: number;
  feature_codes: string[];
  amount_usd: number;
  status: string;
  created_at: string;
};

export type WorkspaceRow = {
  id: string;
  name: string;
  slug: string;
  plan: string;
  is_active: boolean;
  monitored_seats: number;
  selected_features: string[];
  trial_ends_at: string | null;
  paid_until: string | null;
  pending_payment: PendingPayment | null;
  device_count: number;
  member_count: number;
  members: { user_id: string; email: string; full_name: string; role: string }[];
  subscription: {
    plan_name: string;
    price_monthly_usd: number;
    trial_expired: boolean;
    payment_required?: boolean;
  };
  created_at: string;
};

export type Overview = {
  users: number;
  active_users: number;
  staff_users: number;
  workspaces: number;
  active_workspaces: number;
  devices: number;
  packages: number;
  features: number;
};

function authHeaders(): HeadersInit {
  const token = typeof window === "undefined" ? null : localStorage.getItem("spy_admin_access");
  return {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

async function parseError(response: Response): Promise<string> {
  try {
    const data = await response.json();
    return (
      data?.error?.message ||
      data?.detail ||
      data?.message ||
      `Request failed (${response.status})`
    );
  } catch {
    return `Request failed (${response.status})`;
  }
}

function clearSession() {
  localStorage.removeItem("spy_admin_access");
  localStorage.removeItem("spy_admin_refresh");
}

async function refreshAccessToken(): Promise<boolean> {
  const refresh = localStorage.getItem("spy_admin_refresh");
  if (!refresh) return false;
  const response = await fetch(`${API_BASE}/auth/token/refresh/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh }),
  });
  if (!response.ok) return false;
  const data = (await response.json()) as { access?: string; refresh?: string };
  if (!data.access) return false;
  localStorage.setItem("spy_admin_access", data.access);
  if (data.refresh) localStorage.setItem("spy_admin_refresh", data.refresh);
  return true;
}

export async function api<T>(path: string, init?: RequestInit, retried = false): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...authHeaders(),
      ...(init?.headers ?? {}),
    },
  });
  if (response.status === 401 && !retried) {
    const refreshed = await refreshAccessToken();
    if (refreshed) return api<T>(path, init, true);
    clearSession();
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
      window.location.href = "/login";
    }
  }
  if (response.status === 403) {
    clearSession();
  }
  if (!response.ok) {
    throw new Error(await parseError(response));
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export async function login(email: string, password: string) {
  const data = await api<{ access: string; refresh: string }>("/auth/login/", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  localStorage.setItem("spy_admin_access", data.access);
  localStorage.setItem("spy_admin_refresh", data.refresh);
  try {
    const session = await api<{ user: StaffUser }>("/admin/session/");
    return session.user;
  } catch (error) {
    clearSession();
    throw error;
  }
}

export async function logout() {
  const refresh = localStorage.getItem("spy_admin_refresh");
  try {
    if (refresh) {
      await api("/auth/logout/", {
        method: "POST",
        body: JSON.stringify({ refresh }),
      });
    }
  } catch {
    // Local session is cleared even if revoke fails.
  }
  clearSession();
}
