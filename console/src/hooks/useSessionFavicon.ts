import { useLayoutEffect } from "react";
import { BEE_FAVICON_PNG_DATA_URI } from "./beeFaviconData";

/** Unread badge: brand favicon + green dot (never the legacy online.svg claw). */
function buildUnreadFaviconHref(): string {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><image href="${BEE_FAVICON_PNG_DATA_URI}" width="32" height="32" preserveAspectRatio="xMidYMid meet"/><circle cx="26" cy="6" r="5" fill="#52c41a" stroke="white" stroke-width="1.5"/></svg>`;
  return `data:image/svg+xml,${encodeURIComponent(svg)}`;
}

export function useSessionFavicon(unread: boolean) {
  useLayoutEffect(() => {
    if (!unread) return;

    const existing =
      document.querySelector<HTMLLinkElement>('link[rel="icon"]');
    const icon = existing ?? document.createElement("link");
    const originalHref = icon.getAttribute("href");
    const originalType = icon.getAttribute("type");
    icon.rel = "icon";
    icon.type = "image/svg+xml";
    icon.href = buildUnreadFaviconHref();
    if (!existing) document.head.appendChild(icon);

    return () => {
      if (!existing) {
        icon.remove();
        return;
      }
      if (originalHref === null) icon.removeAttribute("href");
      else icon.setAttribute("href", originalHref);
      if (originalType === null) icon.removeAttribute("type");
      else icon.setAttribute("type", originalType);
    };
  }, [unread]);
}
