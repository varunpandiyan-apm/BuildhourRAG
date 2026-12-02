export type Role = "user" | "assistant";

export interface ChatMessage {
  role: Role;
  content: string;
}

export interface Citation {
  url: string;
  label: string;
}

export interface ChatResponse {
  intent: string;
  answer: string;
  citation: Citation | null;
  last_updated: string;
  answered_from_sources: boolean;
  request_id: string;
}

/** UI-side message: adds identity, the citation card and error/retry state. */
export interface Message extends ChatMessage {
  id: string;
  citation?: Citation | null;
  intent?: string;
  error?: boolean;
  errorMessage?: string;
  retryPrompt?: string;
}
