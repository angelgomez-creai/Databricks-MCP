import type { Message } from "../types/chat";
import { MarkdownContent } from "./MarkdownContent";

type Props = {
  message: Message;
};

export function MessageBubble({ message }: Props) {
  const roleClass =
    message.role === "user" ? "bubble bubble--user" : "bubble bubble--assistant";
  const errorClass = message.isError ? " bubble--error" : "";
  const showThinking =
    message.role === "assistant" && message.thinking && !message.isError;

  return (
    <div className={`${roleClass}${errorClass}`}>
      {showThinking && (
        <details className="thinking-box">
          <summary className="thinking-box__summary">Thinking</summary>
          <div className="thinking-box__content">
            <MarkdownContent content={message.thinking} className="markdown--thinking" />
          </div>
        </details>
      )}
      <div className="bubble__content">
        <MarkdownContent content={message.content} />
      </div>
    </div>
  );
}
