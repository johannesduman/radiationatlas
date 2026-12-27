/**
 * Unit & accessibility tests for the floating GitHub button and Creator Chat widget.
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import axe from "axe-core";

import { I18nProvider } from "../i18n";
import { CHAT_STORAGE_KEY } from "../api/chat";
import { CreatorCorner } from "./CreatorCorner";

const ONLINE_STATUS = {
  mode: "online",
  available_live: true,
  email_fallback_configured: true,
  quiet_start_hour: 22,
  quiet_end_hour: 8,
  timezone: "Europe/Berlin",
  reply_timeout_minutes: 10,
  away_reason: null,
};

const QUIET_STATUS = {
  ...ONLINE_STATUS,
  mode: "quiet_hours",
  available_live: false,
};

function renderCorner(locale: "de" | "en" = "de", isMapPage = false) {
  return render(
    <I18nProvider locale={locale}>
      <MemoryRouter initialEntries={[locale === "de" ? "/de/" : "/"]}>
        <CreatorCorner isMapPage={isMapPage} />
      </MemoryRouter>
    </I18nProvider>,
  );
}

beforeEach(() => {
  localStorage.clear();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/chat/status")) {
        return new Response(JSON.stringify(ONLINE_STATUS), { status: 200 });
      }
      return new Response(JSON.stringify({ detail: "not found" }), { status: 404 });
    }),
  );
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("CreatorCorner", () => {
  it("renders floating GitHub link and Creator Chat button", async () => {
    renderCorner("de");

    const githubLink = screen.getByRole("link", { name: /github/i });
    expect(githubLink).toHaveAttribute("href", "https://github.com/johannesduman");
    expect(githubLink).toHaveAttribute("target", "_blank");
    expect(githubLink).toHaveAttribute("rel", "noopener noreferrer");

    const chatButton = screen.getByRole("button", { name: /chat mit dem creator/i });
    expect(chatButton).toHaveAttribute("aria-expanded", "false");
    await waitFor(() => {
      expect(globalThis.fetch).toHaveBeenCalled();
    });
    // Passive visitors who never use the chat must not get a localStorage entry.
    expect(localStorage.getItem(CHAT_STORAGE_KEY)).toBeNull();
  });

  it("opens floating chat window, sends a message, caches it, and closes on Escape", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith("/api/v1/chat/status")) {
          return new Response(JSON.stringify(QUIET_STATUS), { status: 200 });
        }
        if (url.endsWith("/api/v1/chat/messages") && init?.method === "POST") {
          return new Response(
            JSON.stringify({
              session_id: "0123456789abcdef0123456789abcdef",
              short_code: "012345",
              visitor_email: null,
              status: QUIET_STATUS,
              message: {
                id: 1,
                sender: "visitor",
                body: "Hallo aus dem Test!",
                created_at: "2026-12-27T22:30:00Z",
              },
              system_notice: {
                id: 2,
                sender: "system",
                body: "Gerade ist Nachtruhe (22:00–08:00 Uhr). Nachricht per E-Mail weitergeleitet.",
                created_at: "2026-12-27T22:30:00Z",
              },
              emailed_immediately: true,
            }),
            { status: 200 },
          );
        }
        return new Response(JSON.stringify({ detail: "not found" }), { status: 404 });
      }),
    );

    renderCorner("de");

    const toggle = screen.getByRole("button", { name: /chat mit dem creator/i });
    fireEvent.click(toggle);

    const dialog = screen.getByRole("dialog", { name: /chat mit dem creator/i });
    expect(dialog).toBeInTheDocument();

    const input = screen.getByLabelText(/nachricht an den creator/i);
    fireEvent.change(input, { target: { value: "Hallo aus dem Test!" } });
    fireEvent.click(screen.getByRole("button", { name: /^senden$/i }));

    await waitFor(() => {
      expect(screen.getByText("Hallo aus dem Test!")).toBeInTheDocument();
      expect(
        screen.getByText("Gerade ist Nachtruhe (22:00–08:00 Uhr). Nachricht per E-Mail weitergeleitet."),
      ).toBeInTheDocument();
    });

    // Verify messages were persisted into localStorage browser cache
    const cachedRaw = localStorage.getItem(CHAT_STORAGE_KEY);
    expect(cachedRaw).toBeTruthy();
    const cached = JSON.parse(cachedRaw!);
    expect(cached.sessionId).toBe("0123456789abcdef0123456789abcdef");
    expect(cached.messages).toHaveLength(2);

    // Escape closes the chat and restores focus to the toggle button
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(toggle).toHaveFocus();
  });

  it("restores cached messages on revisit and merges incoming Telegram owner replies", async () => {
    localStorage.setItem(
      CHAT_STORAGE_KEY,
      JSON.stringify({
        sessionId: "abcdef0123456789abcdef0123456789",
        shortCode: "abcdef",
        visitorEmail: "",
        lastSeenId: 1,
        messages: [
          {
            id: 1,
            sender: "visitor",
            body: "Earlier visitor question",
            created_at: "2026-12-27T11:00:00Z",
          },
        ],
      }),
    );

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/api/v1/chat/sessions/abcdef0123456789abcdef0123456789")) {
          return new Response(
            JSON.stringify({
              session_id: "abcdef0123456789abcdef0123456789",
              short_code: "abcdef",
              visitor_email: null,
              status: ONLINE_STATUS,
              messages: [
                {
                  id: 2,
                  sender: "owner",
                  body: "Reply straight from Telegram!",
                  created_at: "2026-12-27T11:05:00Z",
                },
              ],
            }),
            { status: 200 },
          );
        }
        return new Response(JSON.stringify(ONLINE_STATUS), { status: 200 });
      }),
    );

    renderCorner("en");

    // Unread indicator appears on the toggle button before opening
    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: /chat with the creator \(1\)/i }),
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /chat with the creator/i }));

    expect(screen.getByText("Earlier visitor question")).toBeInTheDocument();
    expect(screen.getByText("Reply straight from Telegram!")).toBeInTheDocument();

    // Clear history removes localStorage entry completely and resets messages
    fireEvent.click(screen.getByRole("button", { name: /clear saved chat history/i }));
    expect(screen.queryByText("Earlier visitor question")).not.toBeInTheDocument();
    expect(localStorage.getItem(CHAT_STORAGE_KEY)).toBeNull();
  });

  it("has no structural WCAG 2.1 AA accessibility violations when open", async () => {
    const { container } = renderCorner("en", true);
    fireEvent.click(screen.getByRole("button", { name: /chat with the creator/i }));

    const result = await axe.run(container, {
      rules: {
        "color-contrast": { enabled: false },
        region: { enabled: false },
      },
      runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "best-practice"] },
    });
    expect(result.violations).toHaveLength(0);
  });
});
