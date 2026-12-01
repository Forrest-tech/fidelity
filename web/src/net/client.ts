/** Thin fetch wrapper for /api/v1: cookie session, typed errors. */
export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

const BASE = "/api/v1";

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(BASE + path, { credentials: "same-origin", ...init });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      detail = typeof j.detail === "string" ? j.detail : detail;
    } catch {
      /* non-JSON error body: keep statusText */
    }
    // a session that ran out while a page was open: say so once, so the app goes back to sign-in (and then to this
    // page) instead of showing "Unauthorized" in every panel (owner, 2026-11-30)
    if (res.status === 401 && !path.startsWith("/auth/") && path !== "/me") window.dispatchEvent(new Event("fidelity:signed-out"));
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

export const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});
