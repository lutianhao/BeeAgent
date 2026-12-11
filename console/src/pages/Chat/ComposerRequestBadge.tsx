import { Library, Sparkles } from "lucide-react";
import { useTranslation } from "react-i18next";

import { useSkillPickerStore } from "../../stores/skillPickerStore";
import styles from "./ComposerRequestBadge.module.less";

function skillTitle(
  skillName: string,
  t: (key: string, options?: Record<string, unknown>) => string,
  labels: Record<string, string>,
): string {
  const fromStore = labels[skillName]?.trim();
  if (fromStore) return fromStore;
  const key = `chat.skillPicker.skills.${skillName}`;
  const translated = t(key, { defaultValue: "" });
  if (translated && translated !== key) return translated;
  return skillName;
}

/** Light chip above the user bubble: which skill / KB mode was applied. */
export function ComposerRequestBadge({
  skillName,
  orgKb,
}: {
  skillName?: string | null;
  orgKb?: boolean;
}) {
  const { t } = useTranslation();
  const skillLabels = useSkillPickerStore((s) => s.skillLabels);
  if (!skillName && !orgKb) return null;

  const title = skillName
    ? skillTitle(skillName, t, skillLabels)
    : null;

  return (
    <div className={styles.row} aria-hidden>
      {title ? (
        <span className={styles.chip}>
          <Sparkles size={12} />
          {t("chat.skillChip", {
            name: title,
            defaultValue: "{{name}}",
          })}
        </span>
      ) : null}
      {orgKb ? (
        <span className={styles.chip}>
          <Library size={12} />
          {t("chat.orgKbChip", { defaultValue: "企业知识" })}
        </span>
      ) : null}
    </div>
  );
}
