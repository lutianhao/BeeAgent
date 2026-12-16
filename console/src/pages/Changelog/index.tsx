import { useCallback, useContext, useEffect, useState } from "react";
import { Empty, Skeleton, Tag } from "antd";
import { useTranslation } from "react-i18next";
import { PageHeader } from "@/components/PageHeader";
import { hubApi, type HubChangelog } from "../../api/modules/hub";
import { HubModeContext } from "../../contexts/HubModeContext";
import styles from "./index.module.less";

function formatWhen(value?: string | null): string {
  if (!value) return "";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString();
}

export default function ChangelogPage() {
  const { t } = useTranslation();
  const hubMode = useContext(HubModeContext);
  const [loading, setLoading] = useState(true);
  const [items, setItems] = useState<HubChangelog[]>([]);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    if (!hubMode) {
      setItems([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const res = await hubApi.listChangelogs(50);
      setItems(res.items || []);
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setItems([]);
    } finally {
      setLoading(false);
    }
  }, [hubMode]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className={styles.page}>
      <PageHeader
        current={t("nav.changelog", { defaultValue: "更新日志" })}
        subRow={t("changelog.pageHint", {
          defaultValue: "查看系统近期更新内容",
        })}
      />
      {!hubMode ? (
        <Empty
          description={t("changelog.hubOnly", {
            defaultValue: "更新日志仅在 Hub 模式下可用",
          })}
        />
      ) : loading ? (
        <Skeleton active paragraph={{ rows: 6 }} />
      ) : error ? (
        <Empty description={error} />
      ) : items.length === 0 ? (
        <Empty
          description={t("changelog.empty", {
            defaultValue: "暂无更新日志",
          })}
        />
      ) : (
        <div className={styles.list}>
          {items.map((item) => (
            <article key={item.changelog_id} className={styles.card}>
              <header className={styles.cardHeader}>
                <h3 className={styles.title}>{item.title}</h3>
                <div className={styles.meta}>
                  {item.version ? (
                    <Tag color="blue">{item.version}</Tag>
                  ) : null}
                  <span className={styles.time}>
                    {formatWhen(item.published_at || item.updated_at)}
                  </span>
                </div>
              </header>
              <pre className={styles.body}>{item.body}</pre>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
