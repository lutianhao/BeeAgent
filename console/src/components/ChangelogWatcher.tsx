import { useCallback, useContext, useEffect, useState } from "react";
import { Button, Modal } from "antd";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { hubApi, type HubChangelog } from "../api/modules/hub";
import { HubModeContext } from "../contexts/HubModeContext";
import styles from "./ChangelogWatcher.module.less";

/**
 * After login, show the latest unread changelog once.
 */
export default function ChangelogWatcher() {
  const hubMode = useContext(HubModeContext);
  const navigate = useNavigate();
  const { t } = useTranslation();
  const [item, setItem] = useState<HubChangelog | null>(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!hubMode) return;
    let cancelled = false;
    void hubApi
      .latestChangelog()
      .then((res) => {
        if (cancelled) return;
        const next = res.item;
        if (next && next.unseen) {
          setItem(next);
          setOpen(true);
        }
      })
      .catch(() => {
        // Hub-only feature; ignore when endpoint unavailable.
      });
    return () => {
      cancelled = true;
    };
  }, [hubMode]);

  const dismiss = useCallback(async () => {
    if (!item) {
      setOpen(false);
      return;
    }
    setBusy(true);
    try {
      await hubApi.markChangelogRead(item.changelog_id);
    } catch {
      // Still close so the user is not stuck.
    } finally {
      setBusy(false);
      setOpen(false);
    }
  }, [item]);

  const openAll = useCallback(async () => {
    await dismiss();
    navigate("/changelog");
  }, [dismiss, navigate]);

  if (!hubMode || !item) return null;

  return (
    <Modal
      open={open}
      title={item.title}
      onCancel={() => void dismiss()}
      footer={[
        <Button key="all" onClick={() => void openAll()} disabled={busy}>
          {t("changelog.viewAll", { defaultValue: "查看全部" })}
        </Button>,
        <Button
          key="ok"
          type="primary"
          loading={busy}
          onClick={() => void dismiss()}
        >
          {t("changelog.gotIt", { defaultValue: "我知道了" })}
        </Button>,
      ]}
      width={560}
      destroyOnClose
    >
      {item.version ? (
        <div className={styles.version}>
          {t("changelog.version", {
            defaultValue: "版本",
          })}
          ：{item.version}
        </div>
      ) : null}
      <pre className={styles.body}>{item.body}</pre>
    </Modal>
  );
}
