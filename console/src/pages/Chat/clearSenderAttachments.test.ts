// @vitest-environment jsdom
/**
 * Regression: dismissing the SDK Sender's attachment previews after the host
 * queues a message must remove EVERY card, not just the first one.
 *
 * The Sender's remove buttons all close over the file list of the render that
 * produced them. Clicking every button in the same tick therefore applies
 * only one removal and leaves the other previews stuck in the composer, where
 * they keep resizing the layout and ride along with the next message.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  clearSenderAttachments,
  MAX_ATTACHMENT_CLEAR_STEPS,
} from "./index";

/**
 * Model the Sender's attachment preview list: each remove button captures the
 * file list from the render that created it, the removed card animates out
 * before unmounting, and the re-render commits on the next task.
 */
function mountSenderWithCount(count: number): { remaining: () => number } {
  let fileIds = Array.from({ length: count }, (_, index) => `file-${index}`);

  const render = () => {
    const list = document.querySelector(".qwenpaw-attachment-list");
    if (!list) return;
    list.innerHTML = "";
    for (const id of fileIds) {
      const card = document.createElement("div");
      card.className = "qwenpaw-attachment-list-card";
      // Inner nodes also carry a class matching the selector; only the card
      // owns the remove button.
      const mask = document.createElement("div");
      mask.className = "qwenpaw-attachment-list-card-img-hover-mask";
      card.appendChild(mask);
      const button = document.createElement("button");
      button.className = "qwenpaw-attachment-list-card-remove";
      const renderedIds = [...fileIds];
      button.addEventListener("click", () => {
        if (card.className.includes("-motion-leave")) return;
        // React commits the removal on the next task; until then the card
        // stays mounted with its leave animation class.
        card.className += " qwenpaw-attachment-list-card-motion-leave";
        setTimeout(() => {
          fileIds = renderedIds.filter((entry) => entry !== id);
          render();
        }, 0);
      });
      card.appendChild(button);
      list.appendChild(card);
    }
  };

  document.body.innerHTML = `
    <div class="qwenpaw-sender">
      <div class="qwenpaw-sender-header">
        <div class="qwenpaw-attachment-list"></div>
      </div>
    </div>`;
  render();
  return { remaining: () => fileIds.length };
}

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
  document.body.innerHTML = "";
});

describe("clearSenderAttachments", () => {
  it("dismisses every attachment preview one commit at a time", () => {
    const sender = mountSenderWithCount(3);

    clearSenderAttachments();
    vi.runAllTimers();

    expect(sender.remaining()).toBe(0);
    expect(
      document.querySelectorAll('[class*="attachment-list-card"]').length,
    ).toBe(0);
  });

  it("does nothing when the composer has no attachments", () => {
    document.body.innerHTML =
      '<div class="qwenpaw-sender"><div class="qwenpaw-sender-header"></div></div>';
    const schedule = vi.fn();

    clearSenderAttachments(document, schedule);

    expect(schedule).toHaveBeenCalledTimes(1);
    schedule.mock.calls[0][0]();
    expect(schedule).toHaveBeenCalledTimes(1);
  });

  it("stops after the bounded number of steps if cards never leave the DOM", () => {
    document.body.innerHTML = `
      <div class="qwenpaw-sender">
        <div class="qwenpaw-sender-header">
          <div class="qwenpaw-attachment-list-card">
            <button class="qwenpaw-attachment-list-card-remove"></button>
          </div>
        </div>
      </div>`;
    const schedule = vi.fn();

    clearSenderAttachments(document, schedule);
    for (let step = 0; step < MAX_ATTACHMENT_CLEAR_STEPS + 5; step += 1) {
      const next = schedule.mock.calls[schedule.mock.calls.length - 1]?.[0];
      if (typeof next === "function") next();
    }

    expect(schedule.mock.calls.length).toBeLessThanOrEqual(
      MAX_ATTACHMENT_CLEAR_STEPS + 1,
    );
  });
});
