/**
 * Lightweight .docx → plain text extractor (no mammoth/jszip dependency).
 * Reads `word/document.xml` from the OOXML zip and joins paragraph text.
 * Good enough for in-app preview; not a full layout renderer.
 */

const ZIP_LOCAL_FILE_HEADER = 0x04034b50;
const ZIP_CENTRAL_DIRECTORY = 0x02014b50;
const ZIP_END_OF_CENTRAL_DIR = 0x06054b50;
const DOC_ENTRY = "word/document.xml";

async function inflate(data: Uint8Array, method: number): Promise<Uint8Array> {
  if (method === 0) return data;
  if (method !== 8) {
    throw new Error(`Unsupported ZIP compression method: ${method}`);
  }
  if (typeof DecompressionStream === "undefined") {
    throw new Error("Deflate is not available in this browser");
  }
  // Prefer ReadableStream over Blob#stream — jsdom/test envs often lack the latter.
  const input = new ReadableStream<Uint8Array>({
    start(controller) {
      controller.enqueue(data);
      controller.close();
    },
  });
  const stream = input.pipeThrough(new DecompressionStream("deflate-raw"));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

function readAscii(bytes: Uint8Array, offset: number, length: number): string {
  let out = "";
  for (let i = 0; i < length; i++) {
    out += String.fromCharCode(bytes[offset + i]!);
  }
  return out;
}

function decodeXmlEntities(value: string): string {
  return value
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&amp;/g, "&")
    .replace(/&quot;/g, '"')
    .replace(/&apos;/g, "'");
}

function findEndOfCentralDirectory(view: DataView): number {
  // EOCD is at the end; comment can be up to 64KiB.
  const minOffset = Math.max(0, view.byteLength - 22 - 0xffff);
  for (let i = view.byteLength - 22; i >= minOffset; i--) {
    if (view.getUint32(i, true) === ZIP_END_OF_CENTRAL_DIR) {
      return i;
    }
  }
  throw new Error("Invalid ZIP: missing end of central directory");
}

async function readZipEntry(
  buffer: ArrayBuffer,
  entryName: string,
): Promise<Uint8Array | null> {
  const view = new DataView(buffer);
  const bytes = new Uint8Array(buffer);
  const eocd = findEndOfCentralDirectory(view);
  let offset = view.getUint32(eocd + 16, true);
  const entries = view.getUint16(eocd + 10, true);

  for (let i = 0; i < entries; i++) {
    if (offset + 46 > view.byteLength) break;
    if (view.getUint32(offset, true) !== ZIP_CENTRAL_DIRECTORY) break;

    const method = view.getUint16(offset + 10, true);
    const compactSize = view.getUint32(offset + 20, true);
    const nameLen = view.getUint16(offset + 28, true);
    const extraLen = view.getUint16(offset + 30, true);
    const commentLen = view.getUint16(offset + 32, true);
    const localHeaderOffset = view.getUint32(offset + 42, true);
    const name = readAscii(bytes, offset + 46, nameLen);
    offset += 46 + nameLen + extraLen + commentLen;

    if (name !== entryName) continue;

    if (view.getUint32(localHeaderOffset, true) !== ZIP_LOCAL_FILE_HEADER) {
      throw new Error("Invalid ZIP local header");
    }
    const localNameLen = view.getUint16(localHeaderOffset + 26, true);
    const localExtraLen = view.getUint16(localHeaderOffset + 28, true);
    const dataStart = localHeaderOffset + 30 + localNameLen + localExtraLen;
    const raw = bytes.subarray(dataStart, dataStart + compactSize);
    return inflate(raw, method);
  }
  return null;
}

function xmlTextToPlain(xml: string): string {
  const paragraphs: string[] = [];
  const pRe = /<w:p[\s>][\s\S]*?<\/w:p>/g;
  let pMatch: RegExpExecArray | null;
  while ((pMatch = pRe.exec(xml)) !== null) {
    const runs: string[] = [];
    const tRe = /<w:t(?:\s[^>]*)?>([^<]*)<\/w:t>/g;
    let tMatch: RegExpExecArray | null;
    while ((tMatch = tRe.exec(pMatch[0])) !== null) {
      runs.push(decodeXmlEntities(tMatch[1]));
    }
    const line = runs.join("");
    if (line.trim()) paragraphs.push(line);
  }
  if (paragraphs.length > 0) return paragraphs.join("\n\n");

  const texts: string[] = [];
  const re = /<w:t(?:\s[^>]*)?>([^<]*)<\/w:t>/g;
  let match: RegExpExecArray | null;
  while ((match = re.exec(xml)) !== null) {
    texts.push(decodeXmlEntities(match[1]));
  }
  return texts.join("");
}

export async function extractDocxPlainText(
  buffer: ArrayBuffer,
): Promise<string> {
  const entry = await readZipEntry(buffer, DOC_ENTRY);
  if (!entry) {
    throw new Error("word/document.xml not found in docx");
  }
  const xml = new TextDecoder("utf-8").decode(entry);
  const text = xmlTextToPlain(xml).trim();
  if (!text) {
    throw new Error("docx contained no readable text");
  }
  return text;
}
