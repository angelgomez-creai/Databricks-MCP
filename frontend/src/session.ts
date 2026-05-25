function createSessionId(): number {
  return Math.floor(Math.random() * 1_000_000_000_000);
}

let sessionId = createSessionId();

export function getSessionId(): number {
  return sessionId;
}

export function resetSessionId(): void {
  sessionId = createSessionId();
}
