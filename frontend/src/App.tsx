import { useEffect, useState } from "react";
import {
  ApiError,
  api,
  clearSession,
  loadSessionForAuthMode,
  saveSession,
} from "./api/client";
import {
  cognitoLogout,
  handleCognitoCallback,
  isCognitoConfigured,
} from "./auth/cognito";
import { Login } from "./components/Login";
import { Sidebar } from "./components/Sidebar";
import { DocumentView } from "./components/DocumentView";
import type { AuthSession, DocumentDto } from "./types";

const cognitoAuth = isCognitoConfigured();

function isOAuthCallback(): boolean {
  const params = new URLSearchParams(window.location.search);
  return params.has("code") || params.has("error");
}

export default function App() {
  const oauthCallback = cognitoAuth && isOAuthCallback();
  const [session, setSession] = useState<AuthSession | null>(() =>
    oauthCallback ? null : loadSessionForAuthMode(cognitoAuth),
  );
  const [documents, setDocuments] = useState<DocumentDto[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [booting, setBooting] = useState(oauthCallback);

  useEffect(() => {
    if (!oauthCallback) return;
    (async () => {
      try {
        const fromCallback = await handleCognitoCallback();
        if (fromCallback) {
          saveSession(fromCallback);
          setSession(fromCallback);
        }
      } catch (err) {
        console.error("Cognito callback failed", err);
        clearSession();
      } finally {
        setBooting(false);
      }
    })();
  }, [oauthCallback]);

  async function refreshDocuments() {
    try {
      const docs = await api.listDocuments();
      setDocuments(docs);
    } catch (err) {
      // Only clear local session on auth failure — never auto-redirect to Cognito logout.
      if (err instanceof ApiError && err.status === 401) {
        clearSession();
        setSession(null);
      }
    }
  }

  useEffect(() => {
    if (!session || booting) return;
    refreshDocuments();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [session, booting]);

  async function handleDevLogin(email: string) {
    const res = await api.devLogin(email);
    const next: AuthSession = {
      token: res.access_token,
      userId: res.user_id,
      email: res.email,
    };
    saveSession(next);
    setSession(next);
  }

  function handleLogout() {
    if (cognitoAuth) {
      cognitoLogout();
      return;
    }
    clearSession();
    setSession(null);
    setDocuments([]);
    setSelectedId(null);
  }

  if (booting) {
    return (
      <div className="login">
        <p className="muted">Completing sign-in…</p>
      </div>
    );
  }

  if (!session) return <Login onDevLogin={handleDevLogin} />;

  const selected = documents.find((d) => d.id === selectedId) ?? null;

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">Compliance Copilot</div>
        <div className="user">
          <span>{session.email}</span>
          <button className="btn ghost" onClick={handleLogout}>
            Sign out
          </button>
        </div>
      </header>
      <div className="layout">
        <Sidebar
          documents={documents}
          selectedId={selectedId}
          onSelect={setSelectedId}
          onChanged={refreshDocuments}
        />
        <main className="content">
          {selected ? (
            <DocumentView
              key={selected.id}
              document={selected}
              onStatusChange={refreshDocuments}
            />
          ) : (
            <div className="empty">
              <h2>Upload a compliance PDF to begin</h2>
              <p>
                Process the document, then ask grounded questions or generate a
                compliance risk summary.
              </p>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
