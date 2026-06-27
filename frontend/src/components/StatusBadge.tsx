import type { DocStatus } from "../types";

const LABELS: Record<DocStatus, string> = {
  uploaded: "Queued",
  processing: "Processing",
  ready: "Ready",
  failed: "Failed",
};

export function StatusBadge({ status }: { status: DocStatus }) {
  return <span className={`badge ${status}`}>{LABELS[status] ?? status}</span>;
}
