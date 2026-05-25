export type MessageRole = "user" | "assistant";

export type Message = {
  id: string;
  role: MessageRole;
  content: string;
  /** Collapsible agent reasoning / tool trace (assistant only). */
  thinking?: string;
  isError?: boolean;
};
