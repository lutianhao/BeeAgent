import { useEffect, useMemo, useRef, useState } from "react";
import { Dropdown } from "antd";
import type { MenuProps } from "antd";
import {
  BookOpen,
  CircleDot,
  Cpu,
  Folder,
  Gauge,
  Plus,
  Settings,
  Sparkles,
} from "lucide-react";
import { useTranslation } from "react-i18next";
import styles from "./ComposerToolsMenu.module.less";

const toolIcons = {
  loop: CircleDot,
  model: Cpu,
  context: Gauge,
  "skill-picker": Sparkles,
  "org-knowledge": BookOpen,
  "project-directory": Folder,
};

type ToolKind = keyof typeof toolIcons | "plugin";

type Tool = {
  key: string;
  kind: ToolKind;
  label: string;
  value: string;
  button: HTMLButtonElement | null;
  disabled: boolean;
};

const GROUP_ORDER = ["create", "knowledge", "other"] as const;
type GroupId = (typeof GROUP_ORDER)[number];

/** Only these belong in the + menu; outer toolbar keeps skill/approval/etc. */
const TRAY_MENU_KINDS = new Set<ToolKind>([
  "loop",
  "model",
  "context",
  "org-knowledge",
  "project-directory",
]);

function groupForKind(kind: ToolKind): GroupId {
  if (kind === "loop" || kind === "model" || kind === "context") return "create";
  if (kind === "org-knowledge" || kind === "project-directory")
    return "knowledge";
  return "other";
}

/** Read only tray-parked controls — no whole-toolbar fallback. */
function readTools(bottom: HTMLElement): Tool[] {
  const trayNodes = Array.from(
    bottom.querySelectorAll<HTMLElement>('[data-composer-tray="true"]'),
  );

  return trayNodes.flatMap((element, index) => {
    const button =
      element instanceof HTMLButtonElement
        ? element
        : element.querySelector<HTMLButtonElement>("button");
    const kind = (
      element.dataset.composerResponsiveItem ||
      (element.hasAttribute("data-composer-context")
        ? "context"
        : button?.dataset.composerTool || "plugin")
    ) as ToolKind;
    if (!TRAY_MENU_KINDS.has(kind)) return [];
    const valueNode = element.querySelector("[data-composer-collapse-content]");
    return [
      {
        key: `${kind}-${index}`,
        kind,
        label:
          button?.getAttribute("aria-label") ||
          button?.textContent?.trim() ||
          "",
        value:
          button?.dataset.composerValue ??
          (
            valueNode?.querySelector("strong")?.textContent ||
            valueNode?.textContent ||
            ""
          ).trim(),
        button,
        disabled:
          !button ||
          button.disabled ||
          button.getAttribute("aria-disabled") === "true",
      },
    ];
  });
}

export default function ComposerToolsMenu({
  className,
}: {
  className: string;
}) {
  const { t } = useTranslation();
  const ref = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const [tools, setTools] = useState<Tool[]>([]);

  useEffect(() => {
    const bottom = ref.current?.closest<HTMLElement>(
      '[class$="-sender-content-bottom"]',
    );
    if (!bottom) return;
    bottom.dataset.composerPlusTray = "true";
    return () => {
      delete bottom.dataset.composerPlusTray;
    };
  }, []);

  const menuItems = useMemo<MenuProps["items"]>(() => {
    const grouped = new Map<GroupId, Tool[]>();
    for (const tool of tools) {
      const group = groupForKind(tool.kind);
      const list = grouped.get(group) ?? [];
      list.push(tool);
      grouped.set(group, list);
    }

    const items: NonNullable<MenuProps["items"]> = [];
    for (const group of GROUP_ORDER) {
      const list = grouped.get(group);
      if (!list?.length) continue;
      if (items.length) items.push({ type: "divider" });
      items.push({
        type: "group",
        label: t(`chat.composer.groups.${group}`, {
          defaultValue:
            group === "create"
              ? "创作与模型"
              : group === "knowledge"
                ? "知识与工作区"
                : "更多",
        }),
        children: list.map((tool) => {
          const Icon =
            tool.kind === "plugin" ? Settings : toolIcons[tool.kind] || Settings;
          return {
            key: tool.key,
            disabled: tool.disabled,
            icon: <Icon size={18} />,
            label: (
              <span className={styles.row}>
                <span>
                  {tool.kind === "plugin"
                    ? tool.label
                    : t(`chat.composer.menu.${tool.kind}`, {
                        defaultValue: tool.label || tool.kind,
                      })}
                </span>
                {tool.value && (
                  <span className={styles.value} title={tool.value}>
                    {tool.value}
                  </span>
                )}
              </span>
            ),
          };
        }),
      });
    }
    return items;
  }, [t, tools]);

  return (
    <Dropdown
      trigger={["click"]}
      placement="topLeft"
      align={{ overflow: { adjustX: true, adjustY: true, shiftX: true } }}
      open={open}
      autoFocus
      overlayClassName={styles.popup}
      onOpenChange={(next) => {
        const bottom = ref.current?.closest<HTMLElement>(
          '[class$="-sender-content-bottom"]',
        );
        if (next && bottom) setTools(readTools(bottom));
        setOpen(next);
      }}
      menu={{
        items: menuItems,
        onClick: ({ key }) => {
          const tool = tools.find((item) => item.key === key);
          if (tool?.button?.isConnected && !tool.button.disabled)
            tool.button.click();
          setOpen(false);
        },
      }}
    >
      <button
        ref={ref}
        type="button"
        className={className}
        aria-label={t("chat.composer.tools")}
        aria-expanded={open}
        aria-haspopup="menu"
      >
        <Plus size="1em" />
      </button>
    </Dropdown>
  );
}
