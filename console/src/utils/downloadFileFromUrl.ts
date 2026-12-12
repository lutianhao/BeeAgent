/**
 * Cross-runtime file download helper for browser, legacy pywebview, and Tauri.
 * Tauri streams local backend downloads in Rust to avoid proxying localhost.
 */
import { invoke } from "@tauri-apps/api/core";
import { save } from "@tauri-apps/plugin-dialog";
import {
  isDesktopTauriRuntime,
  isHttpExternalUrl,
  resolveExternalUrl,
} from "./openExternalLink";
import { getPyWebViewApi, type PyWebViewSaveFile } from "./pywebview";

export interface DownloadFileOptions {
  headers?: Record<string, string>;
  errorMessage?: string;
  /**
   * Prefer Content-Disposition filenames when the browser path fetches the file.
   * Native desktop paths use the fallback filename shown in the save dialog.
   */
  preferResponseFilename?: boolean;
}

interface DownloadBackendFileRequest {
  url: string;
  filePath: string;
  headers?: Record<string, string>;
}

export class DownloadCancelledError extends Error {
  constructor() {
    super("Download cancelled");
    this.name = "DownloadCancelledError";
  }
}

/** Extract a suggested filename from the server's Content-Disposition header. */
function filenameFromContentDisposition(value: string | null): string {
  if (!value) return "";

  const utf8Match = value.match(/filename\*=UTF-8''([^;]+)/i);
  if (utf8Match?.[1]) {
    try {
      return decodeURIComponent(utf8Match[1]);
    } catch {
      return utf8Match[1];
    }
  }

  const quotedMatch = value.match(/filename="([^"]+)"/i);
  if (quotedMatch?.[1]) {
    return quotedMatch[1];
  }

  const bareMatch = value.match(/filename=([^;]+)/i);
  return bareMatch?.[1]?.trim() ?? "";
}

/** Trigger a normal browser download by clicking a temporary blob-backed link. */
function triggerBrowserDownload(blob: Blob, filename: string): void {
  const a = document.createElement("a");
  const objectUrl = URL.createObjectURL(blob);
  a.href = objectUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => {
    URL.revokeObjectURL(objectUrl);
    a.remove();
  }, 0);
}

/**
 * Start a same-origin download via a real navigation URL.
 * The browser streams to disk immediately (no full-body JS buffer).
 */
function triggerNativeBrowserDownload(url: string, filename: string): void {
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

/**
 * Move Bearer auth + chat/agent context into the query string so a native
 * <a download> can authenticate without custom headers (and without buffering
 * the whole response as a Blob first).
 */
function prepareBrowserDownloadRequest(
  url: string,
  headers: Record<string, string> | undefined,
): { url: string; headers: Record<string, string> } {
  const nextHeaders = { ...(headers ?? {}) };
  const auth = nextHeaders.Authorization;
  if (typeof auth !== "string" || !auth.startsWith("Bearer ")) {
    return { url, headers: nextHeaders };
  }

  const token = auth.slice("Bearer ".length);
  delete nextHeaders.Authorization;

  try {
    const parsed = new URL(
      url,
      typeof window !== "undefined" ? window.location.origin : "http://localhost",
    );
    if (token && !parsed.searchParams.has("token")) {
      parsed.searchParams.set("token", token);
    }
    const chatId = nextHeaders["X-Chat-Id"];
    if (chatId) {
      parsed.searchParams.set("chat_id", chatId);
      delete nextHeaders["X-Chat-Id"];
    }
    const agentId = nextHeaders["X-Agent-Id"];
    if (agentId) {
      parsed.searchParams.set("agent_id", agentId);
      delete nextHeaders["X-Agent-Id"];
    }
    const projectDir = nextHeaders["X-Session-Project-Dir"];
    if (projectDir) {
      parsed.searchParams.set("project_dir", projectDir);
      delete nextHeaders["X-Session-Project-Dir"];
    }
    return { url: parsed.toString(), headers: nextHeaders };
  } catch {
    return { url, headers: { ...(headers ?? {}) } };
  }
}

/** Normalize suggested filenames for native save dialogs across platforms. */
function sanitizeSaveFilename(filename: string): string {
  // Use Windows-safe names for native dialogs so suggested filenames work
  // across both packaged desktop shells and all supported OS file systems.
  const sanitized = filename
    .replace(/[<>:"/\\|?*]/g, "_")
    .trim()
    .replace(/[. ]+$/g, "");
  return sanitized || "download";
}

/** Save through the legacy pywebview bridge used by the old desktop package. */
async function downloadWithPyWebView(
  saveFile: PyWebViewSaveFile,
  url: string,
  filename: string,
  options: DownloadFileOptions,
): Promise<void> {
  const headers = options.headers ?? {};
  const saved =
    Object.keys(headers).length > 0
      ? await saveFile(url, filename, headers)
      : await saveFile(url, filename);
  if (!saved) {
    throw new DownloadCancelledError();
  }
}

/** Ask Tauri's native dialog plugin for the destination path. */
async function getTauriSavePath(filename: string): Promise<string> {
  const savePath = await save({
    defaultPath: filename,
  });
  // No path means the user cancelled the native save dialog; it is not an error.
  if (!savePath) {
    throw new DownloadCancelledError();
  }
  return savePath;
}

/** Save in Tauri by streaming the local backend response through Rust. */
async function downloadWithTauri(
  url: string,
  filename: string,
  options: DownloadFileOptions,
): Promise<void> {
  const savePath = await getTauriSavePath(filename);
  try {
    await invoke("download_backend_file", {
      request: {
        url,
        filePath: savePath,
        headers: options.headers,
      } satisfies DownloadBackendFileRequest,
    });
  } catch (error) {
    if (options.errorMessage) {
      const wrappedError = new Error(options.errorMessage) as Error & {
        cause?: unknown;
      };
      wrappedError.cause = error;
      throw wrappedError;
    }
    throw error;
  }
}

/** Save in a regular browser by fetching a blob and clicking a download link. */
async function downloadWithBrowser(
  url: string,
  filename: string,
  options: DownloadFileOptions,
): Promise<void> {
  const authHeader = options.headers?.Authorization;
  const hadAuthToken =
    (typeof authHeader === "string" && authHeader.startsWith("Bearer ")) ||
    /(?:\?|&)token=/.test(url);
  const prepared = prepareBrowserDownloadRequest(url, options.headers);
  // Prefer native streaming download when auth/context fit in the URL.
  // Waiting for fetch()+blob() on multi-MB xlsx feels like a hung click.
  // Unauthenticated / cross-tool callers keep the blob path so
  // Content-Disposition renaming and error handling stay identical.
  if (hadAuthToken && Object.keys(prepared.headers).length === 0) {
    triggerNativeBrowserDownload(prepared.url, filename);
    return;
  }

  const res = await fetch(prepared.url, { headers: prepared.headers });
  if (!res.ok) {
    const error = new Error(
      options.errorMessage || `Download failed: ${res.status}`,
    ) as Error & { status?: number };
    error.status = res.status;
    throw error;
  }

  const responseFilename = options.preferResponseFilename
    ? filenameFromContentDisposition(res.headers.get("Content-Disposition"))
    : "";
  triggerBrowserDownload(
    await res.blob(),
    responseFilename ? sanitizeSaveFilename(responseFilename) : filename,
  );
}

/** Download a URL using the best available runtime path: pywebview, Tauri, or browser. */
export async function downloadFileFromUrl(
  url: string,
  filename: string,
  options: DownloadFileOptions = {},
): Promise<void> {
  if (!url) {
    throw new Error(options.errorMessage || "Download URL is empty");
  }

  const requestUrl = resolveExternalUrl(url);
  if (!requestUrl || !isHttpExternalUrl(requestUrl)) {
    throw new Error(options.errorMessage || "Download URL is invalid");
  }

  const safeFilename = sanitizeSaveFilename(filename);
  const pywebviewSaveFile = getPyWebViewApi()?.save_file;
  if (pywebviewSaveFile) {
    await downloadWithPyWebView(
      pywebviewSaveFile,
      requestUrl,
      safeFilename,
      options,
    );
    return;
  }

  if (isDesktopTauriRuntime()) {
    await downloadWithTauri(requestUrl, safeFilename, options);
    return;
  }

  await downloadWithBrowser(requestUrl, safeFilename, options);
}
