import { deflateRawSync } from "node:zlib";
import { describe, expect, it } from "vitest";
import { extractDocxPlainText } from "./docxTextExtract";

function u16(n: number): Uint8Array {
  const b = new Uint8Array(2);
  new DataView(b.buffer).setUint16(0, n, true);
  return b;
}

function u32(n: number): Uint8Array {
  const b = new Uint8Array(4);
  new DataView(b.buffer).setUint32(0, n, true);
  return b;
}

function concat(...parts: Uint8Array[]): Uint8Array {
  const total = parts.reduce((n, p) => n + p.length, 0);
  const out = new Uint8Array(total);
  let offset = 0;
  for (const part of parts) {
    out.set(part, offset);
    offset += part.length;
  }
  return out;
}

/** Minimal store/deflate zip with a single central-directory entry. */
function buildZip(entryName: string, content: Uint8Array, method: 0 | 8): ArrayBuffer {
  const nameBytes = new TextEncoder().encode(entryName);
  const compressed =
    method === 0 ? content : new Uint8Array(deflateRawSync(content));

  const local = concat(
    u32(0x04034b50),
    u16(20),
    u16(0),
    u16(method),
    u16(0),
    u16(0),
    u32(0),
    u32(compressed.length),
    u32(content.length),
    u16(nameBytes.length),
    u16(0),
    nameBytes,
    compressed,
  );

  const central = concat(
    u32(0x02014b50),
    u16(20),
    u16(20),
    u16(0),
    u16(method),
    u16(0),
    u16(0),
    u32(0),
    u32(compressed.length),
    u32(content.length),
    u16(nameBytes.length),
    u16(0),
    u16(0),
    u16(0),
    u16(0),
    u32(0),
    u32(0),
    nameBytes,
  );

  const eocd = concat(
    u32(0x06054b50),
    u16(0),
    u16(0),
    u16(1),
    u16(1),
    u32(central.length),
    u32(local.length),
    u16(0),
  );

  return concat(local, central, eocd).buffer;
}

describe("extractDocxPlainText", () => {
  it("extracts paragraph text from word/document.xml", async () => {
    const xml = `<?xml version="1.0"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:r><w:t>Hello</w:t></w:r><w:r><w:t xml:space="preserve"> world</w:t></w:r></w:p>
    <w:p><w:r><w:t>Second &amp; line</w:t></w:r></w:p>
  </w:body>
</w:document>`;
    const buffer = buildZip(
      "word/document.xml",
      new TextEncoder().encode(xml),
      8,
    );
    await expect(extractDocxPlainText(buffer)).resolves.toBe(
      "Hello world\n\nSecond & line",
    );
  });

  it("supports store-compressed entries", async () => {
    const xml =
      '<w:p><w:r><w:t>Stored</w:t></w:r></w:p>';
    const buffer = buildZip(
      "word/document.xml",
      new TextEncoder().encode(xml),
      0,
    );
    await expect(extractDocxPlainText(buffer)).resolves.toBe("Stored");
  });

  it("rejects archives without document.xml", async () => {
    const buffer = buildZip(
      "word/styles.xml",
      new TextEncoder().encode("<a/>"),
      0,
    );
    await expect(extractDocxPlainText(buffer)).rejects.toThrow(
      /document\.xml/,
    );
  });
});
