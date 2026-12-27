import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { useLocation } from "react-router-dom";
import { useI18n } from "../i18n";
import {
  ChatApiError,
  clearCachedChat,
  emptyCachedChat,
  fetchChatSession,
  fetchChatStatus,
  loadCachedChat,
  mergeChatMessages,
  saveCachedChat,
  sendChatMessage,
  updateChatEmail,
  type CachedChatState,
  type ChatMessage,
  type ChatStatus,
} from "../api/chat";
import "./CreatorCorner.css";

/** Window event with which other pages (legal notice) open the chat. */
export const CHAT_OPEN_EVENT = "ra-chat-open";

const DEFAULT_GITHUB_URL = "https://github.com/johannesduman";
const OPEN_POLL_INTERVAL_MS = 4000;
const CLOSED_POLL_INTERVAL_MS = 30000;
const MAX_MESSAGE_LENGTH = 2000;

function resolveGithubUrl(): string {
  const configured = import.meta.env.VITE_GITHUB_URL?.trim();
  return configured || DEFAULT_GITHUB_URL;
}

function formatHour(hour: number): string {
  return `${String(hour).padStart(2, "0")}:00`;
}

function formatMessageTime(iso: string, locale: "de" | "en"): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  try {
    return new Intl.DateTimeFormat(locale === "de" ? "de-DE" : "en-US", {
      hour: "2-digit",
      minute: "2-digit",
    }).format(date);
  } catch {
    return "";
  }
}

interface CreatorCornerProps {
  /** Adjusts vertical offset so map controls and attribution remain uncovered. */
  isMapPage?: boolean;
}

/**
 * Floating bottom-right action dock with two controls:
 * 1. Direct link to the creator's GitHub account.
 * 2. Floating "Chat with the Creator" window backed by localStorage cache,
 *    live Telegram sync, and automated email fallback during quiet hours/away/timeout.
 */
export function CreatorCorner({ isMapPage = false }: CreatorCornerProps) {
  const { t, locale } = useI18n();
  const { pathname } = useLocation();
  const githubUrl = resolveGithubUrl();

  const [open, setOpen] = useState(false);
  const [hydrated, setHydrated] = useState(false);
  const [chat, setChat] = useState<CachedChatState>(emptyCachedChat);
  const [status, setStatus] = useState<ChatStatus | null>(null);
  const [draft, setDraft] = useState("");
  const [emailInput, setEmailInput] = useState("");
  const [emailSavedNotice, setEmailSavedNotice] = useState(false);
  const [sending, setSending] = useState(false);
  const [errorText, setErrorText] = useState<string | null>(null);

  const toggleButtonRef = useRef<HTMLButtonElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const chatRef = useRef(chat);
  chatRef.current = chat;

  // Hydrate conversation from browser cache once on the client (SSR-safe).
  useEffect(() => {
    const cached = loadCachedChat();
    setChat(cached);
    setEmailInput(cached.visitorEmail);
    setHydrated(true);
  }, []);

  useEffect(() => {
    const openChat = () => setOpen(true);
    window.addEventListener(CHAT_OPEN_EVENT, openChat);
    return () => window.removeEventListener(CHAT_OPEN_EVENT, openChat);
  }, []);

  // Persist to localStorage only once the visitor actively uses the chat;
  // remove the key cleanly when empty so passive visitors leave no storage entry.
  useEffect(() => {
    if (!hydrated) return;
    if (chat.sessionId || chat.messages.length > 0 || chat.visitorEmail.trim().length > 0) {
      saveCachedChat(chat);
    } else {
      clearCachedChat();
    }
  }, [chat, hydrated]);

  // Mark messages as seen whenever the chat drawer is open.
  useEffect(() => {
    if (!open || chat.messages.length === 0) return;
    const latestId = chat.messages[chat.messages.length - 1].id;
    if (latestId > chat.lastSeenId) {
      setChat((prev) => ({ ...prev, lastSeenId: latestId }));
    }
  }, [open, chat.messages, chat.lastSeenId]);

  // Scroll smoothly to the newest message when the list updates while open.
  useEffect(() => {
    if (!open) return;
    messagesEndRef.current?.scrollIntoView?.({ block: "end" });
  }, [open, chat.messages.length]);

  // Focus the message box on open and close on Escape.
  useEffect(() => {
    if (!open) return;
    inputRef.current?.focus();
    const onKeyDown = (e: globalThis.KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setOpen(false);
      toggleButtonRef.current?.focus();
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open]);

  const syncWithServer = useCallback(async () => {
    const current = chatRef.current;
    try {
      if (current.sessionId) {
        const lastId =
          current.messages.length > 0
            ? current.messages[current.messages.length - 1].id
            : undefined;
        const session = await fetchChatSession(current.sessionId, lastId);
        if (session) {
          setStatus(session.status);
          if (session.messages.length > 0) {
            setChat((prev) => {
              const merged = mergeChatMessages(prev.messages, session.messages);
              return {
                ...prev,
                shortCode: session.short_code,
                messages: merged,
              };
            });
          }
          return;
        }
      }
      const nextStatus = await fetchChatStatus();
      setStatus(nextStatus);
    } catch {
      // Keep cached messages visible silently when offline or backend is unavailable.
    }
  }, []);

  // Initial sync after hydration and periodic polling for Telegram replies / timeout notices.
  useEffect(() => {
    if (!hydrated) return;
    void syncWithServer();

    const shouldPoll = open || Boolean(chat.sessionId);
    if (!shouldPoll) return;

    const intervalMs = open ? OPEN_POLL_INTERVAL_MS : CLOSED_POLL_INTERVAL_MS;
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") {
        void syncWithServer();
      }
    }, intervalMs);

    return () => window.clearInterval(timer);
  }, [hydrated, open, chat.sessionId, syncWithServer]);

  const unreadCount = open
    ? 0
    : chat.messages.filter((m) => m.sender !== "visitor" && m.id > chat.lastSeenId).length;

  const statusText = (() => {
    if (!status) return t("chat.status.connecting");
    if (status.mode === "online") {
      return t("chat.status.online", { min: status.reply_timeout_minutes });
    }
    if (status.mode === "quiet_hours") {
      return t("chat.status.quiet", {
        start: formatHour(status.quiet_start_hour),
        end: formatHour(status.quiet_end_hour),
      });
    }
    if (status.mode === "away") {
      return status.away_reason
        ? t("chat.status.awayReason", { reason: status.away_reason })
        : t("chat.status.away");
    }
    return t("chat.status.emailOnly");
  })();

  const handleSaveEmail = async () => {
    const trimmed = emailInput.trim();
    setChat((prev) => ({ ...prev, visitorEmail: trimmed }));
    if (chat.sessionId) {
      try {
        const updated = await updateChatEmail(chat.sessionId, trimmed || null);
        if (updated) {
          setStatus(updated.status);
          setChat((prev) => {
            const merged = mergeChatMessages(prev.messages, updated.messages);
            const latestId = merged.length > 0 ? merged[merged.length - 1].id : prev.lastSeenId;
            return {
              ...prev,
              visitorEmail: updated.visitor_email ?? trimmed,
              messages: merged,
              lastSeenId: latestId,
            };
          });
        }
      } catch {
        // Email stays stored locally and will be sent with the next message.
      }
    }
    setEmailSavedNotice(true);
    window.setTimeout(() => setEmailSavedNotice(false), 2500);
  };

  const handleClearHistory = () => {
    clearCachedChat();
    setChat(emptyCachedChat());
    setEmailInput("");
    setErrorText(null);
  };

  const submitMessage = async () => {
    const text = draft.trim();
    if (!text || sending) return;

    setSending(true);
    setErrorText(null);
    try {
      const res = await sendChatMessage({
        session_id: chat.sessionId,
        body: text,
        locale,
        page_path: pathname,
        visitor_email: emailInput.trim() || null,
      });
      const incoming: ChatMessage[] = [res.message];
      if (res.system_notice) incoming.push(res.system_notice);

      setStatus(res.status);
      setChat((prev) => {
        const merged = mergeChatMessages(prev.messages, incoming);
        const latestId = merged.length > 0 ? merged[merged.length - 1].id : prev.lastSeenId;
        return {
          sessionId: res.session_id,
          shortCode: res.short_code,
          visitorEmail: res.visitor_email ?? emailInput.trim(),
          messages: merged,
          lastSeenId: latestId,
        };
      });
      setDraft("");
    } catch (err) {
      if (err instanceof ChatApiError && err.status === 429) {
        setErrorText(t("chat.error.rateLimit"));
      } else {
        setErrorText(t("chat.error.send"));
      }
    } finally {
      setSending(false);
    }
  };

  const handleFormSubmit = (e: FormEvent) => {
    e.preventDefault();
    void submitMessage();
  };

  const handleTextareaKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void submitMessage();
    }
  };

  const dotVariant =
    status?.available_live === true
      ? "online"
      : status
        ? "away"
        : "unknown";

  return (
    <div className={isMapPage ? "creator-corner creator-corner--map" : "creator-corner"}>
      {open && (
        <section
          id="creator-chat-dialog"
          className="creator-chat-window"
          role="dialog"
          aria-modal="false"
          aria-labelledby="creator-chat-title"
        >
          <header className="creator-chat-header">
            <div className="creator-chat-heading">
              <h2 id="creator-chat-title">{t("chat.title")}</h2>
              <p className="creator-chat-status">
                <span
                  className={`creator-status-dot creator-status-dot--${dotVariant}`}
                  aria-hidden="true"
                />
                <span>{statusText}</span>
              </p>
            </div>
            <div className="creator-chat-actions">
              {chat.messages.length > 0 && (
                <button
                  type="button"
                  className="creator-icon-btn"
                  onClick={handleClearHistory}
                  aria-label={t("chat.clear.aria")}
                  title={t("chat.clear.aria")}
                >
                  <svg
                    viewBox="0 0 20 20"
                    width="16"
                    height="16"
                    aria-hidden="true"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.6"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    <path d="M4 6h12M8 6V4h4v2M6 6l.8 10h6.4L14 6" />
                  </svg>
                </button>
              )}
              <button
                type="button"
                className="creator-icon-btn"
                onClick={() => {
                  setOpen(false);
                  toggleButtonRef.current?.focus();
                }}
                aria-label={t("chat.close")}
                title={t("chat.close")}
              >
                <svg
                  viewBox="0 0 20 20"
                  width="16"
                  height="16"
                  aria-hidden="true"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                >
                  <path d="M5 5l10 10M15 5L5 15" />
                </svg>
              </button>
            </div>
          </header>

          <div className="creator-chat-email-bar">
            <label htmlFor="creator-chat-email" className="creator-chat-email-label">
              {t("chat.email.label")}
            </label>
            <div className="creator-chat-email-row">
              <input
                id="creator-chat-email"
                type="email"
                value={emailInput}
                onChange={(e) => setEmailInput(e.target.value)}
                onBlur={() => {
                  if (emailInput.trim() !== chat.visitorEmail) {
                    void handleSaveEmail();
                  }
                }}
                placeholder={t("chat.email.placeholder")}
                autoComplete="email"
              />
              <button
                type="button"
                className="creator-chat-email-save"
                onClick={() => void handleSaveEmail()}
              >
                {emailSavedNotice ? t("chat.email.saved") : t("chat.email.save")}
              </button>
            </div>
          </div>

          <div
            className="creator-chat-messages"
            role="log"
            aria-live="polite"
            aria-label={t("chat.messages.aria")}
          >
            {chat.messages.length === 0 ? (
              <div className="creator-chat-empty">
                <p>{t("chat.welcome")}</p>
                <p className="creator-chat-cache-note">{t("chat.cacheNote")}</p>
              </div>
            ) : (
              chat.messages.map((msg) => (
                <div
                  key={msg.id}
                  className={`creator-msg creator-msg--${msg.sender}`}
                >
                  {msg.sender === "owner" && (
                    <span className="creator-msg-author">{t("chat.sender.owner")}</span>
                  )}
                  <p className="creator-msg-body">{msg.body}</p>
                  {msg.sender !== "system" && (
                    <time className="creator-msg-time" dateTime={msg.created_at}>
                      {formatMessageTime(msg.created_at, locale)}
                    </time>
                  )}
                </div>
              ))
            )}
            <div ref={messagesEndRef} />
          </div>

          {errorText && (
            <p className="creator-chat-error" role="alert">
              {errorText}
            </p>
          )}

          <form className="creator-chat-composer" onSubmit={handleFormSubmit}>
            <label htmlFor="creator-chat-input" className="sr-only">
              {t("chat.input.label")}
            </label>
            <textarea
              ref={inputRef}
              id="creator-chat-input"
              rows={2}
              maxLength={MAX_MESSAGE_LENGTH}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={handleTextareaKeyDown}
              placeholder={t("chat.placeholder")}
              disabled={sending}
            />
            <button
              type="submit"
              className="creator-chat-send"
              disabled={sending || !draft.trim()}
            >
              {sending ? t("chat.sending") : t("chat.send")}
            </button>
          </form>
        </section>
      )}

      <div className="creator-fab-row" role="group" aria-label={t("corner.group.aria")}>
        <a
          className="creator-fab creator-fab--github"
          href={githubUrl}
          target="_blank"
          rel="noopener noreferrer"
          aria-label={t("corner.github.aria")}
          title={t("corner.github.aria")}
        >
          <svg
            viewBox="0 0 24 24"
            width="18"
            height="18"
            aria-hidden="true"
            fill="currentColor"
          >
            <path d="M12 2C6.48 2 2 6.58 2 12.23c0 4.52 2.87 8.35 6.84 9.7.5.1.68-.22.68-.49 0-.24-.01-.88-.01-1.72-2.78.62-3.37-1.37-3.37-1.37-.45-1.18-1.11-1.49-1.11-1.49-.91-.64.07-.63.07-.63 1 .07 1.53 1.05 1.53 1.05.9 1.57 2.35 1.12 2.92.86.09-.66.35-1.12.63-1.38-2.22-.26-4.56-1.14-4.56-5.07 0-1.12.39-2.03 1.03-2.75-.1-.26-.45-1.3.1-2.71 0 0 .84-.27 2.75 1.05a9.35 9.35 0 015 0c1.91-1.32 2.75-1.05 2.75-1.05.55 1.41.2 2.45.1 2.71.64.72 1.03 1.63 1.03 2.75 0 3.94-2.34 4.81-4.57 5.06.36.32.68.94.68 1.9 0 1.37-.01 2.48-.01 2.82 0 .27.18.6.69.49A10.22 10.22 0 0022 12.23C22 6.58 17.52 2 12 2z" />
          </svg>
          <span className="creator-fab-label">{t("corner.github.label")}</span>
        </a>

        <button
          ref={toggleButtonRef}
          type="button"
          className="creator-fab creator-fab--chat"
          onClick={() => setOpen((prev) => !prev)}
          aria-expanded={open}
          aria-controls="creator-chat-dialog"
          aria-label={
            unreadCount > 0
              ? `${t("corner.chat.label")} (${unreadCount})`
              : t("corner.chat.label")
          }
        >
          <span className="creator-fab-icon-wrap" aria-hidden="true">
            <svg
              viewBox="0 0 24 24"
              width="18"
              height="18"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.9"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M21 11.5a8.38 8.38 0 01-.9 3.8 8.5 8.5 0 01-7.6 4.7 8.38 8.38 0 01-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 01-.9-3.8 8.5 8.5 0 014.7-7.6 8.38 8.38 0 013.8-.9h.5a8.48 8.48 0 018 8v.5z" />
            </svg>
            <span className={`creator-fab-dot creator-status-dot--${dotVariant}`} />
          </span>
          <span className="creator-fab-label">{t("corner.chat.label")}</span>
          {unreadCount > 0 && (
            <span className="creator-unread-badge" aria-hidden="true">
              {unreadCount > 9 ? "9+" : unreadCount}
            </span>
          )}
        </button>
      </div>
    </div>
  );
}
