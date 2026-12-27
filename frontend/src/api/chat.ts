/**
 * API client and browser-cache persistence for the floating creator chat widget.
 *
 * Messages and session metadata are stored in localStorage ("ra-chat-v1") so
 * returning visitors immediately see their prior conversation, while incremental
 * polling synchronizes replies from Telegram and automated email-fallback notices.
 */

export type ChatSender = "visitor" | "owner" | "system";
export type AvailabilityMode = "online" | "quiet_hours" | "away" | "email_only";

export interface ChatStatus {
  mode: AvailabilityMode;
  available_live: boolean;
  email_fallback_configured: boolean;
  quiet_start_hour: number;
  quiet_end_hour: number;
  timezone: string;
  reply_timeout_minutes: number;
  away_reason: string | null;
}

export interface ChatMessage {
  id: number;
  sender: ChatSender;
  body: string;
  created_at: string;
}

export interface ChatSession {
  session_id: string;
  short_code: string;
  visitor_email: string | null;
  status: ChatStatus;
  messages: ChatMessage[];
}

export interface ChatSendResponse {
  session_id: string;
  short_code: string;
  visitor_email: string | null;
  status: ChatStatus;
  message: ChatMessage;
  system_notice: ChatMessage | null;
  emailed_immediately: boolean;
}

export interface CachedChatState {
  sessionId: string | null;
  shortCode: string | null;
  visitorEmail: string;
  messages: ChatMessage[];
  lastSeenId: number;
}

export class ChatApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ChatApiError";
  }
}

const CHAT_API_BASE = "/api/v1/chat";
export const CHAT_STORAGE_KEY = "ra-chat-v1";

export function emptyCachedChat(): CachedChatState {
  return {
    sessionId: null,
    shortCode: null,
    visitorEmail: "",
    messages: [],
    lastSeenId: 0,
  };
}

/** SSR-safe read of the cached visitor conversation from localStorage. */
export function loadCachedChat(): CachedChatState {
  if (typeof window === "undefined") return emptyCachedChat();
  try {
    const raw = window.localStorage.getItem(CHAT_STORAGE_KEY);
    if (!raw) return emptyCachedChat();
    const parsed = JSON.parse(raw) as Partial<CachedChatState>;
    const messages = Array.isArray(parsed.messages)
      ? parsed.messages.filter(
          (m): m is ChatMessage =>
            typeof m?.id === "number" &&
            typeof m?.body === "string" &&
            typeof m?.created_at === "string" &&
            (m.sender === "visitor" || m.sender === "owner" || m.sender === "system"),
        )
      : [];
    return {
      sessionId: typeof parsed.sessionId === "string" ? parsed.sessionId : null,
      shortCode: typeof parsed.shortCode === "string" ? parsed.shortCode : null,
      visitorEmail: typeof parsed.visitorEmail === "string" ? parsed.visitorEmail : "",
      messages,
      lastSeenId: typeof parsed.lastSeenId === "number" ? parsed.lastSeenId : 0,
    };
  } catch {
    return emptyCachedChat();
  }
}

/** SSR-safe write of the visitor conversation to localStorage. */
export function saveCachedChat(state: CachedChatState): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(CHAT_STORAGE_KEY, JSON.stringify(state));
  } catch {
    // Ignore storage quota or private-mode restrictions.
  }
}

/** Clear the cached conversation from localStorage. */
export function clearCachedChat(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(CHAT_STORAGE_KEY);
  } catch {
    // Ignore storage access errors.
  }
}

/** Deduplicate and chronologically sort chat messages by server ID. */
export function mergeChatMessages(
  existing: ChatMessage[],
  incoming: ChatMessage[],
): ChatMessage[] {
  if (incoming.length === 0) return existing;
  const byId = new Map<number, ChatMessage>();
  for (const msg of existing) byId.set(msg.id, msg);
  for (const msg of incoming) byId.set(msg.id, msg);
  return [...byId.values()].sort((a, b) => a.id - b.id);
}

export async function fetchChatStatus(): Promise<ChatStatus> {
  const res = await fetch(`${CHAT_API_BASE}/status`, {
    headers: { Accept: "application/json" },
  });
  if (!res.ok) {
    throw new ChatApiError(res.status, `Chat status HTTP ${res.status}`);
  }
  return (await res.json()) as ChatStatus;
}

export async function fetchChatSession(
  sessionId: string,
  afterId?: number,
): Promise<ChatSession | null> {
  const query = afterId && afterId > 0 ? `?after_id=${afterId}` : "";
  const res = await fetch(
    `${CHAT_API_BASE}/sessions/${encodeURIComponent(sessionId)}${query}`,
    { headers: { Accept: "application/json" } },
  );
  if (res.status === 404) return null;
  if (!res.ok) {
    throw new ChatApiError(res.status, `Chat session HTTP ${res.status}`);
  }
  return (await res.json()) as ChatSession;
}

export async function sendChatMessage(payload: {
  session_id?: string | null;
  body: string;
  locale: "de" | "en";
  page_path?: string;
  visitor_email?: string | null;
}): Promise<ChatSendResponse> {
  const body: Record<string, unknown> = {
    body: payload.body,
    locale: payload.locale,
  };
  if (payload.session_id) body.session_id = payload.session_id;
  if (payload.page_path) body.page_path = payload.page_path;
  if (payload.visitor_email?.trim()) body.visitor_email = payload.visitor_email.trim();

  const res = await fetch(`${CHAT_API_BASE}/messages`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw new ChatApiError(res.status, `Chat send HTTP ${res.status}`);
  }
  return (await res.json()) as ChatSendResponse;
}

export async function updateChatEmail(
  sessionId: string,
  visitorEmail: string | null,
): Promise<ChatSession | null> {
  const res = await fetch(
    `${CHAT_API_BASE}/sessions/${encodeURIComponent(sessionId)}/email`,
    {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({ visitor_email: visitorEmail?.trim() || null }),
    },
  );
  if (res.status === 404) return null;
  if (!res.ok) {
    throw new ChatApiError(res.status, `Chat email update HTTP ${res.status}`);
  }
  return (await res.json()) as ChatSession;
}
