import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const stylesSource = readFileSync(
  join(process.cwd(), "src/pages/Chat/index.module.less"),
  "utf8",
);
const chatSource = readFileSync(
  join(process.cwd(), "src/pages/Chat/index.tsx"),
  "utf8",
);

describe("Chat message markdown layout styles", () => {
  it("wraps long lines for assistant markdown fallback content", () => {
    const marker = "Fix #5480";
    const markerIndex = stylesSource.indexOf(marker);
    const rule = stylesSource.slice(
      markerIndex,
      stylesSource.indexOf("Fix #6852", markerIndex),
    );

    expect(markerIndex).toBeGreaterThanOrEqual(0);
    expect(rule).toContain('[class*="bubble-start"] [class*="markdown"]');
    expect(rule).not.toMatch(/white-space:\s*pre-wrap/);
    expect(rule).toMatch(/overflow-wrap:\s*anywhere/);
    expect(rule).toMatch(/word-break:\s*break-word/);
    expect(rule).toMatch(/min-width:\s*0/);
    expect(rule).toMatch(/max-width:\s*100%/);
  });

  it("preserves multiline output without spacing normal markdown blocks", () => {
    const marker = "Fix #6852";
    const markerIndex = stylesSource.indexOf(marker);
    const rule = stylesSource.slice(
      markerIndex,
      stylesSource.indexOf("/* End #6852 */", markerIndex),
    );

    expect(markerIndex).toBeGreaterThanOrEqual(0);
    expect(rule).toContain('[class*="markdown"]:not(.x-markdown)');
    expect(rule).toContain(".x-markdown p");
    expect(rule).toContain(".x-markdown li");
    expect(rule).toMatch(/white-space:\s*pre-wrap/);
    expect(rule).toMatch(/\.x-markdown li[\s\S]*white-space:\s*normal/);
    expect(rule).toMatch(/overflow-wrap:\s*anywhere/);
    expect(rule).toMatch(/overflow-x:\s*hidden/);
    expect(rule).toMatch(/max-width:\s*100%/);
    expect(rule).toMatch(/\.x-markdown[\s\S]*overflow-x:\s*hidden/);
    // Must beat vendor `.x-markdown:not(...):not(...) table:not(pre)`.
    expect(rule).toContain("x-md-disable-table");
    expect(rule).toMatch(/table:not\(pre\)/);
    expect(rule).toMatch(
      /table:not\(pre\)[\s\S]*display:\s*table\s*!important[\s\S]*width:\s*100%\s*!important[\s\S]*table-layout:\s*fixed\s*!important/,
    );
    expect(rule).toMatch(/overflow:\s*visible\s*!important/);
    expect(rule).not.toMatch(/table[^{]*\{[^}]*width:\s*max-content/);
  });

  it("disables content-visibility placeholders that blur long chats", () => {
    expect(stylesSource).toMatch(
      /\.chatMessagesArea[\s\S]*content-visibility:\s*visible\s*!important/,
    );
    expect(stylesSource).toMatch(
      /chat-anywhere-message-list-bubble-scroll[\s\S]*overflow-anchor:\s*none/,
    );
  });

  it("does not preserve structural whitespace between nested list items", () => {
    const marker = '[class*="bubble-start"] .x-markdown li';
    const markerIndex = stylesSource.indexOf(marker);
    const rule = stylesSource.slice(
      markerIndex,
      stylesSource.indexOf("}", markerIndex) + 1,
    );

    expect(markerIndex).toBeGreaterThanOrEqual(0);
    expect(rule).toContain(".x-markdown li");
    expect(rule).toMatch(/white-space:\s*normal/);
    expect(rule).not.toMatch(/white-space:\s*pre-wrap/);
  });
});

describe("Chat attachment preview styles", () => {
  it("wraps attachment cards within a bounded scrollable preview", () => {
    const marker = "Fix #6583";
    const markerIndex = stylesSource.indexOf(marker);
    const rule = stylesSource.slice(
      markerIndex,
      stylesSource.indexOf("/* End #6583 */", markerIndex),
    );

    expect(markerIndex).toBeGreaterThanOrEqual(0);
    expect(rule).toContain(".qwenpaw-sender-header");
    expect(rule).toContain(".qwenpaw-attachment-list");
    expect(rule).toMatch(/flex-wrap:\s*wrap/);
    expect(rule).toMatch(/max-height:\s*\d+px/);
    expect(rule).toMatch(/overflow-y:\s*auto/);
    expect(rule).toMatch(/overflow-x:\s*hidden/);
    expect(rule).not.toContain(".qwenpaw-attachment-list-card-type-overview");
    expect(rule).toMatch(/@media\s*\(max-width:\s*600px\)/);
    expect(rule).toMatch(/column-gap:\s*8px/);
    expect(rule).toMatch(/padding-inline:\s*6px/);
  });

  it("widens overview cards so attachment filenames show without hover", () => {
    const marker = "Composer attachment cards default to 140px";
    const markerIndex = stylesSource.indexOf(marker);
    const rule = stylesSource.slice(
      markerIndex,
      stylesSource.indexOf("/* End attachment filename display */", markerIndex),
    );

    expect(markerIndex).toBeGreaterThanOrEqual(0);
    expect(rule).toContain(".qwenpaw-attachment-list-card-type-overview");
    expect(rule).toMatch(/width:\s*auto/);
    expect(rule).toMatch(/min-width:\s*140px/);
    expect(rule).toMatch(/max-width:\s*min\(360px,\s*100%\)/);
    expect(rule).toContain(".qwenpaw-attachment-list-card-name");
    expect(rule).toMatch(/max-width:\s*none/);
  });
});

describe("Chat composer responsive layout styles", () => {
  it("lets the actions row wrap and collapses labels before mid-ellipsis", () => {
    const rootStart = stylesSource.indexOf(".chatPageRoot {");
    const rootRule = stylesSource.slice(
      rootStart,
      stylesSource.indexOf(".filesPreviewOpen,", rootStart),
    );
    const responsiveStart = stylesSource.indexOf(".composerResponsiveItem {");
    const responsiveRule = stylesSource.slice(
      responsiveStart,
      stylesSource.indexOf(".chatMessagesArea :global {", responsiveStart),
    );

    expect(rootStart).toBeGreaterThanOrEqual(0);
    // Plus-tray composer keeps the bottom toolbar on one row.
    expect(rootRule).toMatch(
      /\[class\$="-sender-content-bottom"\][\s\S]*?flex-wrap:\s*nowrap/,
    );
    expect(rootRule).toMatch(
      /\[class\$="-sender-actions-list"\][\s\S]*?flex:\s*0 0 auto/,
    );
    expect(rootRule).toContain("container-type: inline-size");
    expect(stylesSource).toContain(".composerResponsiveItem");
    expect(responsiveStart).toBeGreaterThanOrEqual(0);
    expect(responsiveRule).toMatch(
      /@container\s+composer-control\s*\(max-width:\s*108px\)/,
    );
    expect(responsiveRule).toContain("data-composer-collapse-keep");
    expect(responsiveRule).toMatch(
      /@container\s+composer-control\s*\(max-width:\s*40px\)/,
    );
  });
});

describe("Chat mobile layout styles", () => {
  it("reserves the navigator rail track on the right in wide mode", () => {
    const start = stylesSource.indexOf(
      "/* Wide mode fills the viewport, so the vendor user-message navigator rail",
    );
    expect(start).toBeGreaterThanOrEqual(0);
    const rule = stylesSource.slice(start, stylesSource.indexOf(".headerSpacer", start));

    expect(rule).toContain("@media (min-width: 641px)");
    expect(rule).toContain(".chatMessagesArea.wideMode :global");
    expect(rule).toContain(
      ".qwenpaw-chat-anywhere-message-list .qwenpaw-bubble-list",
    );
    expect(rule).toContain(
      "padding-right: calc(var(--chat-wide-gutter) + 56px) !important",
    );
  });

  it("keeps a fluid wide-mode gutter across desktop and mobile widths", () => {
    const wideModeStart = stylesSource.indexOf(
      "/* Wide mode follows the available chat width",
    );
    const wideModeRule = stylesSource.slice(
      wideModeStart,
      stylesSource.indexOf("/* Custom scrollbar */", wideModeStart),
    );

    expect(wideModeStart).toBeGreaterThanOrEqual(0);
    expect(wideModeRule).toContain("--chat-wide-gutter: clamp(8px, 1%, 16px)");
    expect(wideModeRule).toContain("padding-inline: var(--chat-wide-gutter)");
    expect(wideModeRule).toContain("max-width: none !important");

    const mobileStart = stylesSource.indexOf(
      "/* Preserve the wide-mode gutter through the mobile breakpoint",
    );
    const mobileRule = stylesSource.slice(
      mobileStart,
      stylesSource.indexOf("[class*=", mobileStart),
    );
    expect(mobileStart).toBeGreaterThanOrEqual(0);
    expect(mobileRule).toContain(".chatMessagesArea.wideMode :global");
    expect(mobileRule).toContain("padding-inline: var(--chat-wide-gutter)");
  });

  it("releases the vendor chat minimum width on narrow viewports", () => {
    const mobileStart = stylesSource.indexOf(
      "/* The vendor chat layout keeps a 300px minimum width",
    );
    const mobileRule = stylesSource.slice(mobileStart);

    expect(mobileStart).toBeGreaterThanOrEqual(0);
    expect(mobileRule).toContain("@media (max-width: 768px)");
    expect(mobileRule).toContain(".qwenpaw-chat-anywhere-layout");
    expect(mobileRule).toMatch(/min-width:\s*0\s*!important/);
    expect(mobileRule).toContain("safe-area-inset-bottom");
  });

  it("does not retain the legacy desktop history panel", () => {
    expect(stylesSource).not.toContain(".historyPanel {");
    expect(stylesSource).not.toContain(".historyPanelMask {");
  });

  it("does not retain the right-side history drawer", () => {
    expect(chatSource).not.toContain("ChatSessionDrawer");
    expect(chatSource).not.toContain("historyPanelOpen");
    expect(chatSource).not.toContain("OPEN_SESSION_HISTORY_DRAWER_EVENT");
    expect(chatSource).not.toContain("SESSION_HISTORY_DRAWER_STORAGE_KEY");
  });

  it("allows the mobile composer toolbar to fit in one row", () => {
    const composerStart = stylesSource.indexOf(
      "/* Mobile composer: keep the input row dominant",
    );
    const composerRule = stylesSource.slice(
      composerStart,
      stylesSource.indexOf("@media (max-width: 480px)", composerStart),
    );

    expect(composerStart).toBeGreaterThanOrEqual(0);
    expect(composerRule).not.toContain(
      "grid-template-columns: minmax(0, 1fr);",
    );
    expect(composerRule).toContain("min-height: 44px");
    expect(composerRule).toContain("overflow-x: auto");
    expect(composerRule).toContain("overflow: visible");
    // Actions may wrap on narrow phones; prefix stays a horizontal strip.
    expect(composerRule).toMatch(
      /\[class\$="-sender-prefix"\][\s\S]*?overflow-x:\s*auto/,
    );
  });

  it("keeps the submit action at its default size on mobile", () => {
    const composerStart = stylesSource.indexOf(
      "/* Mobile composer: keep the input row dominant",
    );
    const composerRule = stylesSource.slice(
      composerStart,
      stylesSource.indexOf("@media (max-width: 480px)", composerStart),
    );

    expect(composerRule).not.toContain('[data-qwenpaw-composer-submit="true"]');
    expect(composerRule).not.toContain('[class$="-sender-actions-btn"]');
  });

  it("keeps the context control visible on narrow phones", () => {
    const narrowStart = stylesSource.indexOf("@media (max-width: 480px)");
    const narrowRule = stylesSource.slice(
      narrowStart,
      stylesSource.indexOf(".suggestionLabel", narrowStart),
    );

    expect(narrowStart).toBeGreaterThanOrEqual(0);
    expect(narrowRule).not.toContain(".senderContextAffix");
  });
});
