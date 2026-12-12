// @vitest-environment jsdom
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string) =>
      ({
        "files.artifactCreated": "已新增",
        "files.artifactModified": "已修改",
        "files.artifactSent": "已发送",
        "files.artifactsCollapse": "收起",
        "files.artifactsExpand": "展开更多",
      })[key] ?? key,
  }),
}));

import ResponseArtifactList from "./ResponseArtifactList";

function successfulFileIo(path: string, name = "write_file") {
  return [
    {
      id: `result-${path}`,
      type: "tool_call_output",
      status: "completed",
      content: [
        {
          data: {
            call_id: `call-${path}`,
            name,
            arguments: JSON.stringify({ file_path: path }),
          },
        },
        { data: { call_id: `call-${path}`, state: "success" } },
      ],
    },
  ];
}

/**
 * A successful ``send_file_to_user`` result in block or chat-history form.
 *
 * The DataBlock source shape varies with the delivery path: text files arrive
 * as ``{type: "url", url: "file://…"}`` while images are inlined as
 * ``{type: "base64", data: …}``. Detection keys on the block type, so the
 * base64 shape is deliberately used here as the stricter fixture — it fails
 * immediately if any ``source.url`` coupling is reintroduced.
 */
function successfulSendFile(path: string, serializedOutput = false) {
  const name = path.split("/").pop() ?? path;
  const output = [
    {
      type: "data",
      source: { type: "base64", data: "iVBORw0KGgoAAAANSUhEUg" },
      name,
    },
    { type: "text", text: "File sent successfully." },
  ];
  return [
    {
      id: `result-send-${path}`,
      type: "tool_call_output",
      status: "completed",
      content: [
        {
          data: {
            call_id: `call-send-${path}`,
            name: "send_file_to_user",
            arguments: JSON.stringify({ file_path: path }),
          },
        },
        {
          data: {
            call_id: `call-send-${path}`,
            state: "success",
            output: serializedOutput ? JSON.stringify(output) : output,
          },
        },
      ],
    },
  ];
}

/**
 * A failed ``send_file_to_user`` result. The backend reports state=success
 * even for errors, but the result carries only a TextBlock (no DataBlock),
 * so ResponseArtifactList must not surface an artifact.
 */
function failedSendFile(path: string, serializedOutput = false) {
  const output = [
    { type: "text", text: `Error: The file ${path} does not exist.` },
  ];
  return [
    {
      id: `result-sendfail-${path}`,
      type: "tool_call_output",
      status: "completed",
      content: [
        {
          data: {
            call_id: `call-sendfail-${path}`,
            name: "send_file_to_user",
            arguments: JSON.stringify({ file_path: path }),
          },
        },
        {
          data: {
            call_id: `call-sendfail-${path}`,
            state: "success",
            output: serializedOutput ? JSON.stringify(output) : output,
          },
        },
      ],
    },
  ];
}

describe("ResponseArtifactList", () => {
  it("does not surface write/edit/append as delivery cards", () => {
    const { container } = render(
      <ResponseArtifactList
        messages={[
          ...successfulFileIo("snack-shop/public/main.js"),
          ...successfulFileIo("notes.md", "edit_file"),
          ...successfulFileIo("journal.md", "append_file"),
        ]}
      />,
    );

    expect(container).toBeEmptyDOMElement();
  });

  it("renders each sent file as a flat preview entry", () => {
    render(
      <ResponseArtifactList
        messages={[
          ...successfulSendFile("snack-shop/public/main.js"),
          ...successfulSendFile("snack-shop/package.json"),
        ]}
      />,
    );

    expect(screen.getByText("main.js")).toBeInTheDocument();
    expect(screen.getByText("snack-shop/public/main.js")).toBeInTheDocument();
    expect(screen.getByText("package.json")).toBeInTheDocument();
    expect(screen.getAllByText("已发送")).toHaveLength(2);
    expect(screen.getAllByText("已发送")[0].tagName).toBe("SMALL");
  });

  it("collapses files beyond two rows and allows expanding them", () => {
    render(
      <ResponseArtifactList
        messages={Array.from({ length: 3 }, (_, index) =>
          successfulSendFile(`file-${index}.md`),
        ).flat()}
      />,
    );

    const toggle = screen.getByRole("button", { name: /展开更多/ });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("收起")).toBeInTheDocument();
  });

  it("shows two columns when the response has enough width", () => {
    const rect = vi
      .spyOn(HTMLElement.prototype, "getBoundingClientRect")
      .mockReturnValue({ width: 700 } as DOMRect);
    render(
      <ResponseArtifactList
        messages={Array.from({ length: 5 }, (_, index) =>
          successfulSendFile(`wide-${index}.md`),
        ).flat()}
      />,
    );

    expect(
      screen.queryByRole("button", { name: "wide-0.md wide-0.md" }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /展开更多/ }),
    ).toBeInTheDocument();
    rect.mockRestore();
  });

  it("opens the existing file preview when clicked", () => {
    const listener = vi.fn();
    window.addEventListener("qwenpaw:open-file-preview", listener);
    render(
      <ResponseArtifactList
        messages={successfulSendFile("reports/final.md")}
      />,
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "final.md reports/final.md",
      }),
    );

    const event = listener.mock.calls[0][0] as CustomEvent;
    expect(event.detail.target).toEqual({
      source: "workspace",
      path: "reports/final.md",
      root: "project",
    });
    window.removeEventListener("qwenpaw:open-file-preview", listener);
  });

  it("renders nothing when the response has no successful file IO", () => {
    const { container } = render(
      <ResponseArtifactList
        messages={[
          { type: "message", content: [{ text: "hello" }] },
          {
            type: "tool_call_output",
            content: [
              {
                data: {
                  name: "shell",
                  arguments: JSON.stringify({
                    file_path: "not-an-artifact.md",
                  }),
                },
              },
              { data: { state: "success" } },
            ],
          },
        ]}
      />,
    );

    expect(container).toBeEmptyDOMElement();
  });

  it("pairs live SSE send_file call and result into a delivery card", () => {
    const liveOutput = [
      {
        id: "send-call",
        type: "tool_call",
        content: [
          {
            data: {
              call_id: "send-call",
              name: "send_file_to_user",
              arguments: JSON.stringify({ file_path: "result.md" }),
            },
          },
        ],
      },
      {
        id: "send-output",
        type: "tool_call_output",
        content: [
          {
            data: {
              call_id: "send-call",
              state: "success",
              output: [
                {
                  type: "data",
                  source: { type: "base64", data: "abc" },
                  name: "result.md",
                },
              ],
            },
          },
        ],
      },
    ];
    render(<ResponseArtifactList messages={liveOutput} />);

    expect(
      screen.getByRole("button", { name: "result.md result.md" }),
    ).toBeInTheDocument();
  });

  it("does not surface unpaired write_file live SSE as a delivery card", () => {
    const liveOutput = [
      {
        id: "write-call",
        type: "tool_call",
        content: [
          {
            data: {
              call_id: "write-call",
              name: "write_file",
              arguments: JSON.stringify({ file_path: "result.md" }),
            },
          },
        ],
      },
      {
        id: "write-output",
        type: "tool_call_output",
        content: [{ data: { call_id: "write-call", state: "success" } }],
      },
    ];
    const { container } = render(
      <ResponseArtifactList messages={liveOutput} />,
    );

    expect(container).toBeEmptyDOMElement();
  });

  it("does not show failed file operations", () => {
    const { container } = render(
      <ResponseArtifactList
        messages={[
          {
            type: "tool_call_output",
            status: "failed",
            content: [
              {
                data: {
                  call_id: "failed-write",
                  name: "write_file",
                  arguments: JSON.stringify({ file_path: "failed.md" }),
                },
              },
              { data: { call_id: "failed-write", state: "failed" } },
            ],
          },
        ]}
      />,
    );

    expect(container).toBeEmptyDOMElement();
  });

  it("surfaces a successfully sent file as an artifact", () => {
    render(
      <ResponseArtifactList
        messages={successfulSendFile("reports/summary.pdf")}
      />,
    );

    expect(screen.getByText("summary.pdf")).toBeInTheDocument();
    expect(screen.getByText("reports/summary.pdf")).toBeInTheDocument();
  });

  it("hides intermediate write_file helpers when send_file_to_user delivered", () => {
    render(
      <ResponseArtifactList
        messages={[
          ...successfulFileIo("build_docx.py"),
          ...successfulSendFile("台州银行报告.docx"),
        ]}
      />,
    );

    expect(
      screen.getByRole("button", {
        name: "台州银行报告.docx 台州银行报告.docx",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText("已发送")).toBeInTheDocument();
    expect(screen.queryByText("build_docx.py")).not.toBeInTheDocument();
    expect(screen.queryByText("已新增")).not.toBeInTheDocument();
  });

  it("surfaces a sent file from serialized chat history output", () => {
    render(
      <ResponseArtifactList
        messages={successfulSendFile("reports/summary.pdf", true)}
      />,
    );

    expect(screen.getByText("summary.pdf")).toBeInTheDocument();
    expect(screen.getByText("已发送")).toBeInTheDocument();
  });

  it("marks sent files with the sent status", () => {
    render(<ResponseArtifactList messages={successfulSendFile("notes.txt")} />);

    expect(screen.getByText("已发送")).toBeInTheDocument();
  });

  it("does not show send_file_to_user when the result has no DataBlock", () => {
    const { container } = render(
      <ResponseArtifactList messages={failedSendFile("missing.pdf")} />,
    );

    expect(container).toBeEmptyDOMElement();
  });

  it("requires a data block for serialized send artifacts", () => {
    const { container } = render(
      <ResponseArtifactList messages={failedSendFile("missing.pdf", true)} />,
    );

    expect(container).toBeEmptyDOMElement();
  });

  it("surfaces an absolute path as an attachment artifact", () => {
    render(
      <ResponseArtifactList
        messages={successfulSendFile("/tmp/workspace/export.csv")}
      />,
    );

    expect(screen.getByText("export.csv")).toBeInTheDocument();
    expect(screen.getByText("已发送")).toBeInTheDocument();
  });

  it("maps sandbox /workspace absolute paths to project workspace targets", () => {
    const listener = vi.fn();
    window.addEventListener("qwenpaw:open-file-preview", listener);
    render(
      <ResponseArtifactList
        messages={successfulSendFile(
          "/workspace/预案口径/deliverables/报告.docx",
        )}
      />,
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "报告.docx /workspace/预案口径/deliverables/报告.docx",
      }),
    );

    const event = listener.mock.calls[0][0] as CustomEvent;
    expect(event.detail.target).toEqual({
      source: "workspace",
      path: "预案口径/deliverables/报告.docx",
      root: "project",
    });
    window.removeEventListener("qwenpaw:open-file-preview", listener);
  });

  it("strips /workspace/workspaces/<id>/ so paths sit under the agent root", () => {
    const listener = vi.fn();
    window.addEventListener("qwenpaw:open-file-preview", listener);
    render(
      <ResponseArtifactList
        messages={successfulSendFile(
          "/workspace/workspaces/default/deliverables/贵州银行.xlsx",
        )}
      />,
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "贵州银行.xlsx /workspace/workspaces/default/deliverables/贵州银行.xlsx",
      }),
    );

    const event = listener.mock.calls[0][0] as CustomEvent;
    expect(event.detail.target).toEqual({
      source: "workspace",
      path: "deliverables/贵州银行.xlsx",
      root: "project",
    });
    window.removeEventListener("qwenpaw:open-file-preview", listener);
  });

  it("strips agent workspace prefix for files directly under workspaces/<id>", () => {
    const listener = vi.fn();
    window.addEventListener("qwenpaw:open-file-preview", listener);
    render(
      <ResponseArtifactList
        messages={successfulSendFile(
          "/workspace/workspaces/default/华兴银行正面宣传信息_续筛标注4.xlsx",
        )}
      />,
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "华兴银行正面宣传信息_续筛标注4.xlsx /workspace/workspaces/default/华兴银行正面宣传信息_续筛标注4.xlsx",
      }),
    );

    const event = listener.mock.calls[0][0] as CustomEvent;
    expect(event.detail.target).toEqual({
      source: "workspace",
      path: "华兴银行正面宣传信息_续筛标注4.xlsx",
      root: "project",
    });
    window.removeEventListener("qwenpaw:open-file-preview", listener);
  });

  it("routes a ~ path to the attachment preview the backend expands", () => {
    // parseInternalFileLink would treat `~` as a workspace-relative segment;
    // the preview endpoint expanduser()s it instead, so it must reach the
    // attachment branch.
    const listener = vi.fn();
    window.addEventListener("qwenpaw:open-file-preview", listener);
    render(
      <ResponseArtifactList
        messages={successfulSendFile("~/reports/summary.md")}
      />,
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "summary.md ~/reports/summary.md",
      }),
    );

    const event = listener.mock.calls[0][0] as CustomEvent;
    expect(event.detail.target.source).toBe("attachment");
    expect(event.detail.target.path).toBe("~/reports/summary.md");
    window.removeEventListener("qwenpaw:open-file-preview", listener);
  });

  it("surfaces a filename containing a literal #", () => {
    // Tool paths are filesystem paths, not Markdown hrefs: `#` must stay part
    // of the name instead of being parsed as a line-reference fragment.
    const listener = vi.fn();
    window.addEventListener("qwenpaw:open-file-preview", listener);
    render(
      <ResponseArtifactList
        messages={successfulSendFile("reports/Report #3.pdf")}
      />,
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Report #3.pdf reports/Report #3.pdf",
      }),
    );

    const event = listener.mock.calls[0][0] as CustomEvent;
    expect(event.detail.target).toEqual({
      source: "workspace",
      path: "reports/Report #3.pdf",
      root: "project",
    });
    window.removeEventListener("qwenpaw:open-file-preview", listener);
  });

  it("still rejects parent-segment traversal", () => {
    const { container } = render(
      <ResponseArtifactList
        messages={successfulSendFile("../shared/report.pdf")}
      />,
    );

    expect(container).toBeEmptyDOMElement();
  });
});
