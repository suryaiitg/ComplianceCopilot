import type {
  AuthSession,
  ChatResponse,
  DocumentDto,
  SummaryDto,
} from "../types";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api";

const TOKEN_KEY = "cc_session";

export function loadSession(): AuthSession | null {
  const raw = localStorage.getItem(TOKEN_KEY);
  return raw ? (JSON.parse(raw) as AuthSession) : null;
}

/** Ignore stale dev-mode tokens when the app runs in Cognito mode. */
export function loadSessionForAuthMode(cognito: boolean): AuthSession | null {
  const session = loadSession();
  if (!session || !cognito) return session;

  try {
    const part = session.token.split(".")[1];
    if (!part) throw new Error("invalid token");
    const payload = JSON.parse(
      atob(part.replace(/-/g, "+").replace(/_/g, "/")),
    ) as { token_use?: string };
    // Cognito mode expects an ID token from the Hosted UI callback.
    if (payload.token_use !== "id") {
      clearSession();
      return null;
    }
  } catch {
    clearSession();
    return null;
  }
  return session;
}

export function saveSession(session: AuthSession): void {
  localStorage.setItem(TOKEN_KEY, JSON.stringify(session));
}

export function clearSession(): void {
  localStorage.removeItem(TOKEN_KEY);
}

class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const session = loadSession();
  const headers = new Headers(init.headers);
  if (session) headers.set("Authorization", `Bearer ${session.token}`);

  const resp = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (resp.status === 204) return undefined as T;

  const text = await resp.text();
  const data = text ? JSON.parse(text) : null;
  if (!resp.ok) {
    const message = data?.error?.message ?? data?.detail ?? resp.statusText;
    throw new ApiError(resp.status, message);
  }
  return data as T;
}

export const api = {
  devLogin: (email: string) =>
    request<{ access_token: string; user_id: string; email: string }>(
      "/auth/dev-login",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      },
    ),

  listDocuments: () => request<DocumentDto[]>("/documents"),

  getDocument: (id: string) => request<DocumentDto>(`/documents/${id}`),

  uploadDocument: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<DocumentDto>("/documents", { method: "POST", body: form });
  },

  deleteDocument: (id: string) =>
    request<void>(`/documents/${id}`, { method: "DELETE" }),

  chat: (id: string, question: string) =>
    request<ChatResponse>(`/documents/${id}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    }),

  createSummary: (id: string) =>
    request<SummaryDto>(`/documents/${id}/summary`, { method: "POST" }),

  getSummary: (id: string) => request<SummaryDto>(`/documents/${id}/summary`),
};

export { ApiError };
