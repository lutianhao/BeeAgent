import { useCallback, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { App, Button, Select, Skeleton, Tag } from "antd";
import { RefreshCw, Save } from "lucide-react";
import { governanceRequest as request } from "../../../api/modules/hubGovernance";
import { governanceErrorMessage } from "./errors";
import styles from "./governance.module.less";

type GrantItem = {
  skill_key: string;
  org_ids: string[];
  scope: "platform" | "orgs" | string;
};

type CatalogPayload = {
  official_skills: string[];
  items: GrantItem[];
};

type OrgRow = {
  org_id: string;
  name: string;
};

type Props = {
  /** Optional: refresh parent after save */
  onSaved?: () => void;
};

export default function SkillOrgGrants(_props: Props) {
  const { t } = useTranslation();
  const { message } = App.useApp();
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [items, setItems] = useState<GrantItem[]>([]);
  const [orgs, setOrgs] = useState<OrgRow[]>([]);
  const [draft, setDraft] = useState<Record<string, string[]>>({});
  const [dirtyKeys, setDirtyKeys] = useState<Set<string>>(new Set());

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [catalog, orgPayload] = await Promise.all([
        request<CatalogPayload>("admin/skill-org-grants"),
        request<{ organizations: OrgRow[] }>("admin/organizations"),
      ]);
      setItems(catalog.items || []);
      setOrgs(orgPayload.organizations || []);
      const next: Record<string, string[]> = {};
      for (const row of catalog.items || []) {
        next[row.skill_key] = [...(row.org_ids || [])];
      }
      setDraft(next);
      setDirtyKeys(new Set());
      setError("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const orgOptions = useMemo(
    () =>
      orgs.map((o) => ({
        value: o.org_id,
        label: `${o.name} (${o.org_id})`,
      })),
    [orgs],
  );

  const saveOne = async (skillKey: string) => {
    setBusy(true);
    try {
      const orgIds = draft[skillKey] || [];
      await request("admin/skill-org-grants", "PUT", {
        skill_key: skillKey,
        org_ids: orgIds,
      });
      message.success(
        orgIds.length
          ? `已限制 ${skillKey} → ${orgIds.join(", ")}`
          : `已恢复 ${skillKey} 为全平台`,
      );
      setDirtyKeys((prev) => {
        const next = new Set(prev);
        next.delete(skillKey);
        return next;
      });
      await load();
      _props.onSaved?.();
    } catch (e) {
      message.error(governanceErrorMessage(e, t));
    } finally {
      setBusy(false);
    }
  };

  if (loading) {
    return <Skeleton active paragraph={{ rows: 6 }} />;
  }

  return (
    <div className={styles.grid}>
      <article className={styles.card} style={{ gridColumn: "1 / -1" }}>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            gap: 12,
            alignItems: "flex-start",
          }}
        >
          <div>
            <h3>平台官方技能 · 组织授权</h3>
            <p style={{ marginBottom: 0 }}>
              未勾选任何组织 ={" "}
              <Tag color="blue">全平台</Tag>
              （所有组织可同步，仍受用户 RBAC{" "}
              <code>skill:use</code> 约束）。勾选后仅这些组织的成员可获得该官方技能。
            </p>
          </div>
          <Button
            icon={<RefreshCw size={15} />}
            onClick={() => void load()}
            disabled={busy}
          >
            刷新
          </Button>
        </div>
        {error ? <p style={{ color: "var(--ant-color-error)" }}>{error}</p> : null}
      </article>

      {items.map((row) => {
        const selected = draft[row.skill_key] || [];
        const dirty = dirtyKeys.has(row.skill_key);
        const scope =
          selected.length === 0 ? "platform" : "orgs";
        return (
          <article key={row.skill_key} className={styles.card}>
            <h3>
              {row.skill_key}{" "}
              <Tag color={scope === "platform" ? "blue" : "orange"}>
                {scope === "platform" ? "全平台" : "按组织"}
              </Tag>
              {dirty ? <Tag color="gold">未保存</Tag> : null}
            </h3>
            <Select
              mode="multiple"
              allowClear
              placeholder="留空 = 全平台；选择组织 = 仅这些组织"
              style={{ width: "100%" }}
              options={orgOptions}
              value={selected}
              onChange={(value) => {
                setDraft((prev) => ({
                  ...prev,
                  [row.skill_key]: value,
                }));
                setDirtyKeys((prev) => new Set(prev).add(row.skill_key));
              }}
            />
            <div style={{ marginTop: 12 }}>
              <Button
                type="primary"
                icon={<Save size={15} />}
                loading={busy}
                disabled={!dirty}
                onClick={() => void saveOne(row.skill_key)}
              >
                保存
              </Button>
            </div>
          </article>
        );
      })}
    </div>
  );
}
