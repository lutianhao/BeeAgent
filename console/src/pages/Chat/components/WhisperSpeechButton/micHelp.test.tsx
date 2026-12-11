// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  classifyMicrophoneError,
  showMicrophoneHelpModal,
} from "./micHelp";

const warning = vi.hoisted(() => vi.fn());

vi.mock("antd", () => ({
  Modal: { warning },
}));

describe("classifyMicrophoneError", () => {
  it("maps permission / device / busy DOMException names", () => {
    expect(classifyMicrophoneError({ name: "NotAllowedError" })).toBe(
      "permission",
    );
    expect(classifyMicrophoneError({ name: "NotFoundError" })).toBe("device");
    expect(classifyMicrophoneError({ name: "NotReadableError" })).toBe("busy");
    expect(classifyMicrophoneError({ name: "UnknownError" })).toBe("generic");
  });
});

describe("showMicrophoneHelpModal", () => {
  beforeEach(() => warning.mockReset());

  it("opens a warning dialog with localized troubleshooting steps", () => {
    const t = (key: string) => key;
    showMicrophoneHelpModal(t as never, "permission");

    expect(warning).toHaveBeenCalledTimes(1);
    const opts = warning.mock.calls[0][0];
    expect(opts.title).toBe("chat.speech.micHelpPermissionTitle");
    expect(opts.okText).toBe("chat.speech.micHelpOk");
    expect(opts.width).toBe(520);
  });

  it("uses the empty-result hint when reason is empty", () => {
    const t = (key: string) => key;
    showMicrophoneHelpModal(t as never, "empty");
    expect(warning.mock.calls[0][0].title).toBe(
      "chat.speech.micHelpEmptyTitle",
    );
  });
});
