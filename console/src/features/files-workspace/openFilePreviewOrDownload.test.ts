import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../../api/modules/chat", () => ({
  chatApi: {
    filePreviewUrl: (path: string) => `/api/files/preview/${path}`,
  },
}));

vi.mock("../../api/modules/workspace", () => ({
  workspaceApi: {
    getFileDownloadUrl: (path: string, root = "project") =>
      `/api/workspace/file-download?path=${encodeURIComponent(path)}&root=${root}`,
  },
}));

vi.mock("../../api/authHeaders", () => ({
  buildAuthHeaders: () => ({ Authorization: "Bearer t" }),
}));

vi.mock("../../utils/downloadFileFromUrl", () => ({
  downloadFileFromUrl: vi.fn(),
}));

vi.mock("../../pages/Coding/FilePreview", () => ({
  isPreviewable: (path: string) => /\.(png|pdf|md|html|csv)$/i.test(path),
}));

import { downloadFileFromUrl } from "../../utils/downloadFileFromUrl";
import {
  fileTargetBasename,
  openFilePreviewOrDownload,
  resolveFileTargetDownloadUrl,
} from "./openFilePreviewOrDownload";
import type { FileTarget } from "./types";

describe("openFilePreviewOrDownload", () => {
  beforeEach(() => {
    vi.mocked(downloadFileFromUrl).mockClear();
  });

  it("opens preview for previewable types", () => {
    const openPreview = vi.fn();
    const target: FileTarget = {
      source: "workspace",
      path: "notes.md",
      root: "project",
    };
    openFilePreviewOrDownload(target, null, { openPreview });
    expect(openPreview).toHaveBeenCalledWith(target, null);
    expect(downloadFileFromUrl).not.toHaveBeenCalled();
  });

  it("downloads non-previewable types without opening preview", () => {
    const openPreview = vi.fn();
    const target: FileTarget = {
      source: "attachment",
      path: "报告.docx",
      artifactUrl: "/api/files/preview/%E6%8A%A5%E5%91%8A.docx",
    };
    openFilePreviewOrDownload(target, null, {
      chatId: "c1",
      openPreview,
    });
    expect(openPreview).not.toHaveBeenCalled();
    expect(downloadFileFromUrl).toHaveBeenCalledWith(
      target.artifactUrl,
      "报告.docx",
      expect.objectContaining({
        headers: expect.objectContaining({
          Authorization: "Bearer t",
          "X-Chat-Id": "c1",
        }),
      }),
    );
  });

  it("resolves workspace download urls", () => {
    expect(
      resolveFileTargetDownloadUrl({
        source: "workspace",
        path: "out/a.zip",
        root: "project",
      }),
    ).toContain("/api/workspace/file-download");
  });

  it("extracts basename", () => {
    expect(fileTargetBasename({ source: "workspace", path: "a/b/c.docx" })).toBe(
      "c.docx",
    );
  });
});
