import type { Message } from "../types/chat";

type Props = {
  message: Message;
};

export function MessageBubble({ message }: Props) {
  const roleClass =
    message.role === "user" ? "bubble bubble--user" : "bubble bubble--assistant";
  const errorClass = message.isError ? " bubble--error" : "";

  return (
    <div className={`${roleClass}${errorClass}`}>
      <div className="bubble__content">{message.content}</div>
    </div>
  );
}
