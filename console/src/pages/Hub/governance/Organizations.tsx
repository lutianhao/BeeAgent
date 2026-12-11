import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  App,
  Button,
  Input,
  Modal,
  Select,
  Skeleton,
  Tag,
} from "antd";
import { Building2, Plus, RefreshCw, Trash2, UserPlus } from "lucide-react";
import type { HubUser } from "../../../api/modules/hub";
import { governanceRequest as request } from "../../../api/modules/hubGovernance";
import { governanceErrorMessage } from "./errors";
import styles from "./governance.module.less";

type Org = {
  org_id: string;
  name: string;
  description: string;
  member_count: number;
  created_at?: string;
};

type OrgMember = {
  org_id: string;
  user_id: string;
  username: string;
  member_role: "member" | "admin" | string;
  assigned_at?: string;
};

type Props = {
  users: HubUser[];
};

export default function Organizations({ users }: Props) {
  const { t } = useTranslation();
  const { message, modal } = App.useApp();
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [orgs, setOrgs] = useState<Org[]>([]);
  const [selectedOrgId, setSelectedOrgId] = useState<string>();
  const [members, setMembers] = useState<OrgMember[]>([]);
  const [createOpen, setCreateOpen] = useState(false);
  const [newOrgId, setNewOrgId] = useState("");
  const [newOrgName, setNewOrgName] = useState("");
  const [newOrgDesc, setNewOrgDesc] = useState("");
  const [addUserId, setAddUserId] = useState<string>();
  const [addRole, setAddRole] = useState<"member" | "admin">("member");

  const loadOrgs = useCallback(async () => {
    setLoading(true);
    try {
      const payload = await request<{ organizations: Org[] }>(
        "admin/organizations",
      );
      setOrgs(payload.organizations || []);
      if (
        selectedOrgId &&
        !(payload.organizations || []).some((o) => o.org_id === selectedOrgId)
      ) {
        setSelectedOrgId(undefined);
        setMembers([]);
      }
    } catch (e) {
      message.error(governanceErrorMessage(e, t));
    } finally {
      setLoading(false);
    }
  }, [message, selectedOrgId, t]);

  const loadMembers = useCallback(
    async (orgId: string) => {
      try {
        const payload = await request<{ members: OrgMember[] }>(
          `admin/organizations/${orgId}/members`,
        );
        setMembers(payload.members || []);
      } catch (e) {
        message.error(governanceErrorMessage(e, t));
      }
    },
    [message, t],
  );

  useEffect(() => {
    void loadOrgs();
  }, [loadOrgs]);

  useEffect(() => {
    if (selectedOrgId) void loadMembers(selectedOrgId);
  }, [loadMembers, selectedOrgId]);

  const createOrg = async () => {
    if (!newOrgId.trim() || !newOrgName.trim()) {
      message.error(t("hub.organizations.required"));
      return;
    }
    setBusy(true);
    try {
      await request("admin/organizations", "POST", {
        org_id: newOrgId.trim().toLowerCase(),
        name: newOrgName.trim(),
        description: newOrgDesc.trim(),
      });
      setCreateOpen(false);
      setNewOrgId("");
      setNewOrgName("");
      setNewOrgDesc("");
      await loadOrgs();
      message.success(t("hub.organizations.saved"));
    } catch (e) {
      message.error(governanceErrorMessage(e, t));
    } finally {
      setBusy(false);
    }
  };

  const deleteOrg = (org: Org) => {
    modal.confirm({
      title: t("hub.organizations.deleteTitle", { name: org.name }),
      content: t("hub.organizations.deleteHint"),
      okButtonProps: { danger: true },
      onOk: async () => {
        await request(`admin/organizations/${org.org_id}`, "DELETE");
        if (selectedOrgId === org.org_id) {
          setSelectedOrgId(undefined);
          setMembers([]);
        }
        await loadOrgs();
        message.success(t("hub.organizations.saved"));
      },
    });
  };

  const addMember = async () => {
    if (!selectedOrgId || !addUserId) {
      message.error(t("hub.organizations.memberRequired"));
      return;
    }
    setBusy(true);
    try {
      await request(`admin/organizations/${selectedOrgId}/members`, "PUT", {
        user_id: addUserId,
        member_role: addRole,
      });
      setAddUserId(undefined);
      setAddRole("member");
      await loadMembers(selectedOrgId);
      await loadOrgs();
      message.success(t("hub.organizations.saved"));
    } catch (e) {
      message.error(governanceErrorMessage(e, t));
    } finally {
      setBusy(false);
    }
  };

  const removeMember = (member: OrgMember) => {
    if (!selectedOrgId) return;
    modal.confirm({
      title: t("hub.organizations.removeMemberTitle", {
        user: member.username || member.user_id,
      }),
      onOk: async () => {
        await request(
          `admin/organizations/${selectedOrgId}/members/${member.user_id}`,
          "DELETE",
        );
        await loadMembers(selectedOrgId);
        await loadOrgs();
        message.success(t("hub.organizations.saved"));
      },
    });
  };

  if (loading && !orgs.length) {
    return <Skeleton active paragraph={{ rows: 6 }} />;
  }

  const selected = orgs.find((o) => o.org_id === selectedOrgId);
  const memberIds = new Set(members.map((m) => m.user_id));

  return (
    <div className={styles.panel}>
      <div className={styles.heading}>
        <div>
          <h2>{t("hub.organizations.title")}</h2>
          <p>{t("hub.organizations.description")}</p>
        </div>
        <div className={styles.inline}>
          <Button
            icon={<RefreshCw size={14} />}
            onClick={() => void loadOrgs()}
            disabled={busy}
          >
            {t("common.refresh")}
          </Button>
          <Button
            type="primary"
            icon={<Plus size={14} />}
            onClick={() => setCreateOpen(true)}
          >
            {t("hub.organizations.create")}
          </Button>
        </div>
      </div>

      <div className={styles.grid}>
        <article className={styles.card}>
          <h3>{t("hub.organizations.list")}</h3>
          {orgs.length === 0 ? (
            <p>{t("hub.organizations.empty")}</p>
          ) : (
            <div className={styles.stack}>
              {orgs.map((org) => (
                <button
                  key={org.org_id}
                  type="button"
                  className={styles.rowButton}
                  data-active={selectedOrgId === org.org_id ? "true" : "false"}
                  onClick={() => setSelectedOrgId(org.org_id)}
                >
                  <span>
                    <Building2 size={14} /> {org.name}
                    <small> ({org.org_id})</small>
                  </span>
                  <span className={styles.inline}>
                    <Tag>
                      {t("hub.organizations.memberCount", {
                        count: org.member_count,
                      })}
                    </Tag>
                    <Button
                      size="small"
                      danger
                      icon={<Trash2 size={12} />}
                      onClick={(event) => {
                        event.stopPropagation();
                        deleteOrg(org);
                      }}
                    />
                  </span>
                </button>
              ))}
            </div>
          )}
        </article>

        <article className={styles.card}>
          <h3>{t("hub.organizations.members")}</h3>
          {!selected ? (
            <p>{t("hub.organizations.selectHint")}</p>
          ) : (
            <>
              <p>
                {selected.name} · <code>{selected.org_id}</code>
                {selected.description ? ` — ${selected.description}` : ""}
              </p>
              <div className={styles.inline} style={{ marginBottom: 12 }}>
                <Select
                  showSearch
                  optionFilterProp="label"
                  placeholder={t("hub.organizations.pickUser")}
                  style={{ minWidth: 220, flex: 1 }}
                  value={addUserId}
                  onChange={setAddUserId}
                  options={users
                    .filter((u) => !memberIds.has(u.user_id))
                    .map((u) => ({
                      value: u.user_id,
                      label: `${u.username} (${u.role})`,
                    }))}
                />
                <Select
                  value={addRole}
                  style={{ width: 120 }}
                  onChange={(v) => setAddRole(v)}
                  options={[
                    {
                      value: "member",
                      label: t("hub.organizations.roleMember"),
                    },
                    {
                      value: "admin",
                      label: t("hub.organizations.roleAdmin"),
                    },
                  ]}
                />
                <Button
                  type="primary"
                  icon={<UserPlus size={14} />}
                  loading={busy}
                  onClick={() => void addMember()}
                >
                  {t("hub.organizations.addMember")}
                </Button>
              </div>
              {members.length === 0 ? (
                <p>{t("hub.organizations.noMembers")}</p>
              ) : (
                <div className={styles.stack}>
                  {members.map((member) => (
                    <div key={member.user_id} className={styles.row}>
                      <span>
                        {member.username || member.user_id}
                        <Tag style={{ marginLeft: 8 }}>
                          {member.member_role === "admin"
                            ? t("hub.organizations.roleAdmin")
                            : t("hub.organizations.roleMember")}
                        </Tag>
                      </span>
                      <Button
                        size="small"
                        danger
                        onClick={() => removeMember(member)}
                      >
                        {t("hub.organizations.removeMember")}
                      </Button>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </article>
      </div>

      <Modal
        title={t("hub.organizations.create")}
        open={createOpen}
        onCancel={() => setCreateOpen(false)}
        onOk={() => void createOrg()}
        confirmLoading={busy}
        destroyOnHidden
      >
        <div className={styles.stack}>
          <label>
            {t("hub.organizations.orgId")}
            <Input
              value={newOrgId}
              onChange={(e) => setNewOrgId(e.target.value)}
              placeholder="taizhou-bank"
            />
          </label>
          <label>
            {t("hub.organizations.orgName")}
            <Input
              value={newOrgName}
              onChange={(e) => setNewOrgName(e.target.value)}
              placeholder={t("hub.organizations.orgNamePlaceholder")}
            />
          </label>
          <label>
            {t("hub.organizations.orgDescription")}
            <Input.TextArea
              value={newOrgDesc}
              onChange={(e) => setNewOrgDesc(e.target.value)}
              rows={3}
            />
          </label>
        </div>
      </Modal>
    </div>
  );
}
