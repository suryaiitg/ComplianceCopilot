/**
 * Cognito Hosted UI login via Authorization Code + PKCE (public SPA client).
 * The backend expects the **ID token** in the Authorization header.
 */
import type { AuthSession } from "../types";
import { clearSession } from "../api/client";

export const authMode = (import.meta.env.VITE_AUTH_MODE ?? "dev") as "dev" | "cognito";

const REGION = import.meta.env.VITE_COGNITO_REGION ?? "ap-south-1";
const CLIENT_ID = import.meta.env.VITE_COGNITO_CLIENT_ID ?? "";
const DOMAIN = import.meta.env.VITE_COGNITO_DOMAIN ?? "";
const REDIRECT_URI =
  import.meta.env.VITE_COGNITO_REDIRECT_URI ?? `${window.location.origin}/`;

const PKCE_KEY = "cc_pkce_verifier";

function hostedBase(): string {
  if (!DOMAIN) throw new Error("VITE_COGNITO_DOMAIN is not configured.");
  return `https://${DOMAIN}.auth.${REGION}.amazoncognito.com`;
}

function base64UrlEncode(bytes: ArrayBuffer | Uint8Array): string {
  const arr = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  let binary = "";
  for (const b of arr) binary += String.fromCharCode(b);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function randomVerifier(): string {
  const bytes = new Uint8Array(32);
  crypto.getRandomValues(bytes);
  return base64UrlEncode(bytes);
}

async function sha256(plain: string): Promise<ArrayBuffer> {
  return crypto.subtle.digest("SHA-256", new TextEncoder().encode(plain));
}

function decodeJwtPayload(token: string): Record<string, string> {
  const part = token.split(".")[1];
  const json = atob(part.replace(/-/g, "+").replace(/_/g, "/"));
  return JSON.parse(json) as Record<string, string>;
}

export function isCognitoConfigured(): boolean {
  return authMode === "cognito" && Boolean(CLIENT_ID && DOMAIN);
}

/** Redirect the browser to Cognito Hosted UI sign-in. */
export async function startCognitoLogin(): Promise<void> {
  if (!CLIENT_ID) throw new Error("VITE_COGNITO_CLIENT_ID is not configured.");

  const verifier = randomVerifier();
  sessionStorage.setItem(PKCE_KEY, verifier);
  const challenge = base64UrlEncode(await sha256(verifier));

  const params = new URLSearchParams({
    client_id: CLIENT_ID,
    response_type: "code",
    scope: "openid email",
    redirect_uri: REDIRECT_URI,
    code_challenge_method: "S256",
    code_challenge: challenge,
  });

  window.location.assign(`${hostedBase()}/oauth2/authorize?${params}`);
}

/**
 * If the URL contains `?code=...` from Cognito, exchange it for tokens.
 * Returns a session or null when this is not a callback.
 */
export async function handleCognitoCallback(): Promise<AuthSession | null> {
  const params = new URLSearchParams(window.location.search);
  const code = params.get("code");
  const error = params.get("error");
  if (error) throw new Error(params.get("error_description") ?? error);
  if (!code) return null;

  const verifier = sessionStorage.getItem(PKCE_KEY);
  if (!verifier) throw new Error("PKCE verifier missing — try signing in again.");

  const body = new URLSearchParams({
    grant_type: "authorization_code",
    client_id: CLIENT_ID,
    code,
    redirect_uri: REDIRECT_URI,
    code_verifier: verifier,
  });

  const resp = await fetch(`${hostedBase()}/oauth2/token`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body,
  });

  const data = await resp.json();
  if (!resp.ok) {
    throw new Error(data.error_description ?? data.error ?? "Token exchange failed");
  }

  sessionStorage.removeItem(PKCE_KEY);
  // Clean ?code= from the address bar.
  window.history.replaceState({}, "", REDIRECT_URI);

  const idToken = data.id_token as string;
  const claims = decodeJwtPayload(idToken);
  if (claims.token_use && claims.token_use !== "id") {
    throw new Error("Cognito returned an access token; expected an ID token.");
  }
  return {
    token: idToken,
    userId: claims.sub,
    email: claims.email ?? claims["cognito:username"] ?? null,
  };
}

/** Cognito global sign-out (clears Hosted UI session cookie). */
export function cognitoLogout(): void {
  clearSession();
  const params = new URLSearchParams({
    client_id: CLIENT_ID,
    logout_uri: REDIRECT_URI,
  });
  window.location.assign(`${hostedBase()}/logout?${params}`);
}
