import { useEffect, useState } from "react";
import { api, ApiError } from "../api/client";
import type { SummaryDto } from "../types";

const SECTIONS: { key: keyof SummaryDto; title: string }[] = [
  { key: "key_obligations", title: "Key Obligations" },
  { key: "potential_risks", title: "Potential Risks" },
  { key: "missing_information", title: "Missing Information / Gaps" },
  { key: "recommended_actions", title: "Recommended Actions" },
];

export function SummaryPanel({ documentId }: { documentId: string }) {
  const [summary, setSummary] = useState<SummaryDto | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const s = await api.getSummary(documentId);
        if (active) setSummary(s);
      } catch (err) {
        if (!(err instanceof ApiError && err.status === 404)) {
          if (active) setError(err instanceof Error ? err.message : "Failed");
        }
      }
    })();
    return () => {
      active = false;
    };
  }, [documentId]);

  async function generate() {
    setBusy(true);
    setError(null);
    try {
      setSummary(await api.createSummary(documentId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate summary");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="summary">
      <div className="summary-actions">
        <button className="btn primary" onClick={generate} disabled={busy}>
          {busy ? "Generating…" : summary ? "Regenerate" : "Generate Summary"}
        </button>
        {summary?.generated_at && (
          <span className="muted small">
            Generated {new Date(summary.generated_at).toLocaleString()}
          </span>
        )}
      </div>
      {error && <div className="error">{error}</div>}
      {!summary && !busy && (
        <p className="muted">
          Generate a structured compliance risk summary from this document.
        </p>
      )}
      {summary && (
        <div className="summary-grid">
          {SECTIONS.map(({ key, title }) => {
            const items = (summary[key] as string[]) ?? [];
            return (
              <section className="card summary-card" key={key}>
                <h3>{title}</h3>
                {items.length === 0 ? (
                  <p className="muted small">None identified.</p>
                ) : (
                  <ul>
                    {items.map((item, i) => (
                      <li key={i}>{item}</li>
                    ))}
                  </ul>
                )}
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}
