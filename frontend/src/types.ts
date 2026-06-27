export type DocStatus = "uploaded" | "processing" | "ready" | "failed";

export interface DocumentDto {
  id: string;
  filename: string;
  status: DocStatus;
  page_count: number;
  chunk_count: number;
  error: string | null;
  created_at: string;
  updated_at: string;
}

export interface Citation {
  chunk_id: string;
  page_number: number;
  snippet: string;
  score: number;
}

export interface ChatResponse {
  answer: string;
  citations: Citation[];
}

export interface ChatTurn {
  role: "user" | "assistant";
  content: string;
  citations?: Citation[];
}

export interface SummaryDto {
  document_id: string;
  key_obligations: string[];
  potential_risks: string[];
  missing_information: string[];
  recommended_actions: string[];
  model?: string | null;
  generated_at?: string | null;
}

export interface AuthSession {
  token: string;
  userId: string;
  email: string | null;
}
