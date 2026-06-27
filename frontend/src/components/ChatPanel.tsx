import { useRef, useState } from "react";
import { api } from "../api/client";
import type { ChatTurn } from "../types";

export function ChatPanel({ documentId }: { documentId: string }) {
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  function scrollDown() {
    requestAnimationFrame(() => {
      scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight });
    });
  }

  async function ask(e: React.FormEvent) {
    e.preventDefault();
    const q = question.trim();
    if (!q || busy) return;
    setQuestion("");
    setTurns((t) => [...t, { role: "user", content: q }]);
    setBusy(true);
    scrollDown();
    try {
      const res = await api.chat(documentId, q);
      setTurns((t) => [
        ...t,
        { role: "assistant", content: res.answer, citations: res.citations },
      ]);
    } catch (err) {
      setTurns((t) => [
        ...t,
        {
          role: "assistant",
          content:
            err instanceof Error ? `Error: ${err.message}` : "Something went wrong.",
        },
      ]);
    } finally {
      setBusy(false);
      scrollDown();
    }
  }

  return (
    <div className="chat">
      <div className="chat-log" ref={scrollRef}>
        {turns.length === 0 && (
          <p className="muted">
            Ask a question about this document. Answers are grounded in the
            document text and include page citations.
          </p>
        )}
        {turns.map((turn, i) => (
          <div key={i} className={`bubble ${turn.role}`}>
            <div className="bubble-text">{turn.content}</div>
            {turn.citations && turn.citations.length > 0 && (
              <div className="citations">
                {turn.citations.map((c) => (
                  <details key={c.chunk_id} className="citation">
                    <summary>
                      p.{c.page_number} · {(c.score * 100).toFixed(0)}% match
                    </summary>
                    <p>{c.snippet}</p>
                  </details>
                ))}
              </div>
            )}
          </div>
        ))}
        {busy && <div className="bubble assistant typing">Thinking…</div>}
      </div>
      <form className="chat-input" onSubmit={ask}>
        <input
          type="text"
          placeholder="Ask about obligations, deadlines, penalties…"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          disabled={busy}
        />
        <button className="btn primary" type="submit" disabled={busy || !question.trim()}>
          Send
        </button>
      </form>
    </div>
  );
}
