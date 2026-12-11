import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { useSessionFavicon } from "./useSessionFavicon";
import { BEE_FAVICON_PNG_DATA_URI } from "./beeFaviconData";

describe("useSessionFavicon", () => {
  let icon: HTMLLinkElement;

  beforeEach(() => {
    icon = document.createElement("link");
    icon.rel = "icon";
    icon.href = "/favicon.ico";
    icon.type = "image/x-icon";
    document.head.appendChild(icon);
  });

  afterEach(() => icon.remove());

  function href() {
    return icon.getAttribute("href")!;
  }

  it("shows brand favicon plus a green dot for unread, then restores", () => {
    const { rerender } = renderHook(useSessionFavicon, { initialProps: true });
    const unreadHref = href();
    expect(unreadHref.startsWith("data:image/svg+xml,")).toBe(true);
    const svg = decodeURIComponent(unreadHref.split(",")[1]);
    expect(svg).toContain(BEE_FAVICON_PNG_DATA_URI);
    expect(svg).toContain('fill="#52c41a"');
    expect(svg).not.toContain("online.svg");
    rerender(false);
    expect(href()).toBe("/favicon.ico");
  });

  it("restores the original favicon and type on unmount", () => {
    icon.type = "image/png";
    const { unmount } = renderHook(() => useSessionFavicon(true));
    unmount();
    expect(href()).toBe("/favicon.ico");
    expect(icon.type).toBe("image/png");
  });

  it("creates and removes a temporary favicon when none exists", () => {
    icon.remove();
    const { unmount } = renderHook(() => useSessionFavicon(true));
    expect(document.querySelector('link[rel="icon"]')).not.toBeNull();
    unmount();
    expect(document.querySelector('link[rel="icon"]')).toBeNull();
  });

  it("keeps idle and read sessions on the original icon", () => {
    renderHook(() => useSessionFavicon(false));
    expect(href()).toBe("/favicon.ico");
  });
});
