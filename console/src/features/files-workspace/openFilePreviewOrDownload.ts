import { chatApi } from "../../api/modules/chat";
import { workspaceApi } from "../../api/modules/workspace";
import { buildAuthHeaders } from "../../api/authHeaders";
import { isPreviewable } from "../../pages/Coding/FilePreview";
import { downloadFileFromUrl } from "../../utils/downloadFileFromUrl";
import type { FileTarget } from "./types";

/** Resolve a fetchable download URL for a file target. */
export function resolveFileTargetDownloadUrl(
  target: FileTarget,
): string | null {
  if (target.artifactUrl) return target.artifactUrl;
  if (target.source === "workspace") {
    return workspaceApi.getFileDownloadUrl(
      target.path,
      target.root ?? "project",
    );
  }
  if (
    target.path.startsWith("http://") ||
    target.path.startsWith("https://")
  ) {
    return target.path;
  }
  if (target.source === "attachment" && target.path) {
    return chatApi.filePreviewUrl(target.path);
  }
  return null;
}

export function fileTargetBasename(target: FileTarget): string {
  const raw =
    target.path.split(/[/\\]/).filter(Boolean).pop() || "download";
  try {
    return decodeURIComponent(raw);
  } catch {
    return raw;
  }
}

export interface OpenFilePreviewContext {
  chatId?: string;
  projectDirOverride?: string;
  openPreview: (target: FileTarget, trigger: HTMLElement | null) => void;
  /** Fired as soon as a non-previewable download is kicked off. */
  onDownloadStart?: () => void;
  /** Called when a non-previewable file cannot be downloaded. */
  onDownloadError?: (error: unknown) => void;
}

/**
 * Open the side preview for inline-previewable types; otherwise download
 * immediately without opening the drawer.
 */
export function openFilePreviewOrDownload(
  target: FileTarget,
  trigger: HTMLElement | null,
  ctx: OpenFilePreviewContext,
): void {
  if (isPreviewable(target.path)) {
    ctx.openPreview(target, trigger);
    return;
  }
  const url = resolveFileTargetDownloadUrl(target);
  if (!url) {
    ctx.onDownloadError?.(new Error("Download URL is empty"));
    return;
  }
  ctx.onDownloadStart?.();
  void downloadFileFromUrl(url, fileTargetBasename(target), {
    headers: {
      ...buildAuthHeaders(),
      ...(ctx.chatId ? { "X-Chat-Id": ctx.chatId } : {}),
      ...(!ctx.chatId && ctx.projectDirOverride
        ? { "X-Session-Project-Dir": ctx.projectDirOverride }
        : {}),
    },
    preferResponseFilename: true,
  }).catch((error) => {
    ctx.onDownloadError?.(error);
  });
}
