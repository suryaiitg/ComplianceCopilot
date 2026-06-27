import { useState } from "react";
import { isCognitoConfigured, startCognitoLogin } from "../auth/cognito";

interface Props {
  onDevLogin: (email: string) => Promise<void>;
}

export function Login({ onDevLogin }: Props) {
  const cognito = isCognitoConfigured();

  return (
    <div className="login">
      <div className="card login-card">
        <h1>Compliance Copilot</h1>
        <p className="muted">Sign in to upload documents and chat with them.</p>

        {cognito ? (
          <CognitoLogin />
        ) : (
          <DevLoginForm onDevLogin={onDevLogin} />
        )}
      </div>
    </div>
  );
}

function CognitoLogin() {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function signIn() {
    setError(null);
    setBusy(true);
    try {
      await startCognitoLogin();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start sign-in");
      setBusy(false);
    }
  }

  return (
    <>
      <button className="btn primary block" onClick={signIn} disabled={busy}>
        {busy ? "Redirecting…" : "Sign in with Cognito"}
      </button>
      {error && <div className="error">{error}</div>}
      <p className="hint">
        You will be redirected to the Cognito Hosted UI to sign in or register.
      </p>
    </>
  );
}

function DevLoginForm({ onDevLogin }: { onDevLogin: (email: string) => Promise<void> }) {
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await onDevLogin(email.trim());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit}>
      <label htmlFor="email">Email</label>
      <input
        id="email"
        type="email"
        required
        placeholder="you@company.com"
        value={email}
        onChange={(e) => setEmail(e.target.value)}
      />
      {error && <div className="error">{error}</div>}
      <button className="btn primary block" type="submit" disabled={busy || !email}>
        {busy ? "Signing in…" : "Continue"}
      </button>
      <p className="hint">Dev sign-in (no password). Documents are scoped to your email.</p>
    </form>
  );
}
