import { useCallback, useState } from "react";
import { postAsk } from "../api/client";
import { resetSessionId } from "../session";
import type { Message } from "../types/chat";
import { ChatInput } from "./ChatInput";
import { MessageList } from "./MessageList";

function newId(): string {
  return crypto.randomUUID();
}

export function Chat() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [isLoading, setIsLoading] = useState(false);

  const handleSend = useCallback(async (text: string) => {
    const userMessage: Message = {
      id: newId(),
      role: "user",
      content: text,
    };
    setMessages((prev) => [...prev, userMessage]);
    setIsLoading(true);

    try {
      const { answer, thinking } = await postAsk(text);
      setMessages((prev) => [
        ...prev,
        {
          id: newId(),
          role: "assistant",
          content: answer,
          ...(thinking ? { thinking } : {}),
        },
      ]);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Request failed";
      setMessages((prev) => [
        ...prev,
        { id: newId(), role: "assistant", content: msg, isError: true },
      ]);
    } finally {
      setIsLoading(false);
    }
  }, []);

  const handleClear = () => {
    if (!isLoading) {
      setMessages([]);
      resetSessionId();
    }
  };

  return (
    <div className="chat">
      {messages.length > 0 && (
        <button
          type="button"
          className="chat__clear"
          onClick={handleClear}
          disabled={isLoading}
        >
          Clear
        </button>
      )}
      <MessageList messages={messages} isLoading={isLoading} />
      <ChatInput onSend={handleSend} disabled={isLoading} />
    </div>
  );
}
