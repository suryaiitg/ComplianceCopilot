import { useRef, useState } from "react";
import { api } from "../api/client";
import type { DocumentDto } from "../types";
import { StatusBadge } from "./StatusBadge";

interface Props {
  documents: DocumentDto[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  onChanged: () => void;
}

export function Sidebar({ documents, selectedId, onSelect, onChanged }: Props) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    setUploading(true);
    try {
      const doc = await api.uploadDocument(file);
      onChanged();
      onSelect(doc.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function remove(id: string, e: React.MouseEvent) {
    e.stopPropagation();
    if (!confirm("Delete this document?")) return;
    await api.deleteDocument(id);
    onChanged();
  }

  return (
    <aside className="sidebar">
      <button
        className="btn primary block"
        onClick={() => fileRef.current?.click()}
        disabled={uploading}
      >
        {uploading ? "Uploading…" : "+ Upload PDF"}
      </button>
      <input
        ref={fileRef}
        type="file"
        accept="application/pdf"
        hidden
        onChange={onFile}
      />
      {error && <div className="error small">{error}</div>}

      <div className="doc-list">
        {documents.length === 0 && (
          <p className="muted small">No documents yet.</p>
        )}
        {documents.map((doc) => (
          <div
            key={doc.id}
            className={`doc-item ${doc.id === selectedId ? "active" : ""}`}
            onClick={() => onSelect(doc.id)}
          >
            <div className="doc-item-main">
              <div className="doc-name" title={doc.filename}>
                {doc.filename}
              </div>
              <StatusBadge status={doc.status} />
            </div>
            <button
              className="icon-btn"
              title="Delete"
              onClick={(e) => remove(doc.id, e)}
            >
              ×
            </button>
          </div>
        ))}
      </div>
    </aside>
  );
}
