import type { Message } from "../types/chat";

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
          <div className="thinking-box__content">{message.thinking}</div>
        </details>
      )}
      <div className="bubble__content">{message.content}</div>
    </div>
  );
}
