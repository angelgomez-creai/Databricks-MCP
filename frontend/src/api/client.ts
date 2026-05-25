import { getSessionId } from "../session";

const API_URL = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000";

export async function postAsk(query: string): Promise<string> {
  const res = await fetch(`${API_URL}/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, session_id: getSessionId() }),
  });

  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      detail = data.detail ?? (typeof data === "string" ? data : JSON.stringify(data));
    } catch {
      detail = (await res.text()) || detail;
    }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }

  const data: { answer: string } = await res.json();
  return data.answer;
}
