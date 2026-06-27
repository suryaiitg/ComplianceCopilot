import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { DocumentDto } from "../types";
import { StatusBadge } from "./StatusBadge";
import { ChatPanel } from "./ChatPanel";
import { SummaryPanel } from "./SummaryPanel";

interface Props {
  document: DocumentDto;
  onStatusChange: () => void;
}

export function DocumentView({ document, onStatusChange }: Props) {
  const [doc, setDoc] = useState<DocumentDto>(document);
  const [tab, setTab] = useState<"chat" | "summary">("chat");
  const timer = useRef<number | null>(null);

  useEffect(() => setDoc(document), [document]);

  // Poll while the document is still processing.
  useEffect(() => {
    const polling = doc.status === "uploaded" || doc.status === "processing";
    if (!polling) return;
    timer.current = window.setInterval(async () => {
      const fresh = await api.getDocument(doc.id);
      setDoc(fresh);
      if (fresh.status === "ready" || fresh.status === "failed") {
        onStatusChange();
        if (timer.current) window.clearInterval(timer.current);
      }
    }, 2000);
    return () => {
      if (timer.current) window.clearInterval(timer.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [doc.id, doc.status]);

  return (
    <div className="docview">
      <div className="docview-header">
        <div>
          <h2 title={doc.filename}>{doc.filename}</h2>
          <div className="doc-meta">
            <StatusBadge status={doc.status} />
            {doc.status === "ready" && (
              <span className="muted small">
                {doc.page_count} pages · {doc.chunk_count} chunks
              </span>
            )}
          </div>
        </div>
      </div>

      {doc.status === "processing" || doc.status === "uploaded" ? (
        <div className="processing">
          <div className="spinner" />
          <p>Processing document — extracting text, chunking, and embedding…</p>
        </div>
      ) : doc.status === "failed" ? (
        <div className="error block">
          <strong>Processing failed.</strong>
          <p>{doc.error ?? "Unknown error."}</p>
        </div>
      ) : (
        <>
          <div className="tabs">
            <button
              className={`tab ${tab === "chat" ? "active" : ""}`}
              onClick={() => setTab("chat")}
            >
              Chat
            </button>
            <button
              className={`tab ${tab === "summary" ? "active" : ""}`}
              onClick={() => setTab("summary")}
            >
              Compliance Summary
            </button>
          </div>
          {tab === "chat" ? (
            <ChatPanel documentId={doc.id} />
          ) : (
            <SummaryPanel documentId={doc.id} />
          )}
        </>
      )}
    </div>
  );
}
