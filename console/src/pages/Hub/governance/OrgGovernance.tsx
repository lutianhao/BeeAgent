import { useCallback, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  App,
  Button,
  Input,
  Select,
  Skeleton,
  Tabs,
  Tag,
} from "antd";
import { RefreshCw, Save, Trash2, UserPlus } from "lucide-react";
import { hubApi } from "../../../api/modules/hub";
import {
  governanceRequest as request,
  type RbacEntitlements,
  type RbacRole,
} from "../../../api/modules/hubGovernance";
import { governanceErrorMessage } from "./errors";
import styles from "./governance.module.less";

type OrgMembership = {
  org_id: string;
  name: string;
  description?: string;
  member_role: "member" | "admin" | string;
};

type OrgMember = {
  org_id: string;
  user_id: string;
  username: string;
  member_role: "member" | "admin" | string;
  assigned_at?: string;
};

type Props = {
  /** Orgs this caller may administer (from console-profile / entitlements). */
  adminOrgIds: string[];
};

export default function OrgGovernance({ adminOrgIds }: Props) {
  const { t } = useTranslation();
  const { message, modal } = App.useApp();
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [orgs, setOrgs] = useState<OrgMembership[]>([]);
  const [orgId, setOrgId] = useState<string>();
  const [members, setMembers] = useState<OrgMember[]>([]);
  const [addUsername, setAddUsername] = useState("");
  const [addRole, setAddRole] = useState<"member" | "admin">("member");
  const [roles, setRoles] = useState<RbacRole[]>([]);
  const [selectedUserId, setSelectedUserId] = useState<string>();
  const [entitlements, setEntitlements] = useState<RbacEntitlements | null>(
    null,
  );
  const [pickedRoles, setPickedRoles] = useState<string[]>([]);
  const [quotaChat, setQuotaChat] = useState<number>(-1);
  const [quotaToken, setQuotaToken] = useState<number>(-1);
  const [quotaTz, setQuotaTz] = useState("Asia/Shanghai");
  const [quotaInherited, setQuotaInherited] = useState(true);

  const loadOrgs = useCallback(async () => {
    setLoading(true);
    try {
      const mine = await hubApi.meOrganizations();
      const adminSet = new Set(adminOrgIds);
      const manageable = (mine.organizations || []).filter(
        (o) =>
          adminSet.has(o.org_id) ||
          String(o.member_role || "") === "admin",
      );
      setOrgs(manageable);
      setOrgId((prev) => {
        if (prev && manageable.some((o) => o.org_id === prev)) return prev;
        return manageable[0]?.org_id;
      });
    } catch (e) {
      message.error(governanceErrorMessage(e, t));
    } finally {
      setLoading(false);
    }
  }, [adminOrgIds, message, t]);

  const loadMembers = useCallback(
    async (id: string) => {
      try {
        const payload = await request<{ members: OrgMember[] }>(
          `orgs/${id}/members`,
        );
        setMembers(payload.members || []);
      } catch (e) {
        message.error(governanceErrorMessage(e, t));
      }
    },
    [message, t],
  );

  const loadQuota = useCallback(
    async (id: string) => {
      try {
        const payload = await request<{
          defaults: {
            daily_chat_limit?: number;
            daily_token_limit?: number;
            timezone?: string;
            inherited_from_hub?: boolean;
          };
        }>(`orgs/${id}/quota-defaults`);
        const d = payload.defaults || {};
        setQuotaChat(
          typeof d.daily_chat_limit === "number" ? d.daily_chat_limit : -1,
        );
        setQuotaToken(
          typeof d.daily_token_limit === "number" ? d.daily_token_limit : -1,
        );
        setQuotaTz(d.timezone || "Asia/Shanghai");
        setQuotaInherited(Boolean(d.inherited_from_hub));
      } catch (e) {
        message.error(governanceErrorMessage(e, t));
      }
    },
    [message, t],
  );

  const loadRoles = useCallback(
    async (id: string) => {
      try {
        const payload = await request<{ roles: RbacRole[] }>(
          `orgs/${id}/rbac/roles`,
        );
        setRoles(
          (payload.roles || []).filter(
            (r) => !String(r.role_id || "").startsWith("custom."),
          ),
        );
      } catch (e) {
        message.error(governanceErrorMessage(e, t));
      }
    },
    [message, t],
  );

  const loadMemberEntitlements = useCallback(
    async (id: string, userId: string) => {
      setBusy(true);
      try {
        const ent = await request<RbacEntitlements>(
          `orgs/${id}/rbac/users/${userId}/entitlements`,
        );
        setEntitlements(ent);
        setPickedRoles(
          (ent.roles || []).filter((rid) => !rid.startsWith("custom.")),
        );
      } catch (e) {
        message.error(governanceErrorMessage(e, t));
      } finally {
        setBusy(false);
      }
    },
    [message, t],
  );

  useEffect(() => {
    void loadOrgs();
  }, [loadOrgs]);

  useEffect(() => {
    if (!orgId) return;
    void loadMembers(orgId);
    void loadRoles(orgId);
    void loadQuota(orgId);
    setSelectedUserId(undefined);
    setEntitlements(null);
  }, [orgId, loadMembers, loadRoles, loadQuota]);

  useEffect(() => {
    if (orgId && selectedUserId) {
      void loadMemberEntitlements(orgId, selectedUserId);
    }
  }, [orgId, selectedUserId, loadMemberEntitlements]);

  const currentOrg = useMemo(
    () => orgs.find((o) => o.org_id === orgId),
    [orgs, orgId],
  );

  const addMember = async () => {
    if (!orgId || !addUsername.trim()) {
      message.error("请输入要加入的用户名");
      return;
    }
    setBusy(true);
    try {
      await request(`orgs/${orgId}/members`, "PUT", {
        username: addUsername.trim(),
        member_role: addRole,
      });
      message.success("已加入组织");
      setAddUsername("");
      setAddRole("member");
      await loadMembers(orgId);
    } catch (e) {
      message.error(governanceErrorMessage(e, t));
    } finally {
      setBusy(false);
    }
  };

  const changeMemberRole = async (
    member: OrgMember,
    member_role: "member" | "admin",
  ) => {
    if (!orgId) return;
    setBusy(true);
    try {
      await request(`orgs/${orgId}/members`, "PUT", {
        user_id: member.user_id,
        member_role,
      });
      message.success("已更新组织角色");
      await loadMembers(orgId);
    } catch (e) {
      message.error(governanceErrorMessage(e, t));
    } finally {
      setBusy(false);
    }
  };

  const removeMember = (member: OrgMember) => {
    if (!orgId) return;
    modal.confirm({
      title: `移出组织：${member.username}`,
      content: "确认将该成员移出本组织？其 RBAC 角色不会自动删除。",
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          await request(
            `orgs/${orgId}/members/${member.user_id}`,
            "DELETE",
          );
          message.success("已移出");
          if (selectedUserId === member.user_id) {
            setSelectedUserId(undefined);
            setEntitlements(null);
          }
          await loadMembers(orgId);
        } catch (e) {
          message.error(governanceErrorMessage(e, t));
        }
      },
    });
  };

  const saveRoles = async () => {
    if (!orgId || !selectedUserId) return;
    setBusy(true);
    try {
      await request(
        `orgs/${orgId}/rbac/users/${selectedUserId}/roles`,
        "PUT",
        { role_ids: pickedRoles },
      );
      message.success("已保存本组织成员角色");
      await loadMemberEntitlements(orgId, selectedUserId);
    } catch (e) {
      message.error(governanceErrorMessage(e, t));
    } finally {
      setBusy(false);
    }
  };

  const saveQuota = async () => {
    if (!orgId) return;
    setBusy(true);
    try {
      await request(`orgs/${orgId}/quota-defaults`, "PUT", {
        daily_chat_limit: quotaChat,
        daily_token_limit: quotaToken,
        timezone: quotaTz,
      });
      message.success("已保存本组织配额默认值");
      setQuotaInherited(false);
      await loadQuota(orgId);
    } catch (e) {
      message.error(governanceErrorMessage(e, t));
    } finally {
      setBusy(false);
    }
  };

  if (loading) {
    return <Skeleton active paragraph={{ rows: 8 }} />;
  }

  if (!orgs.length) {
    return (
      <article className={styles.card}>
        <h3>本组织治理</h3>
        <p>当前账号不是任何组织的管理员。</p>
      </article>
    );
  }

  return (
    <div className={styles.grid}>
      <article className={styles.card} style={{ gridColumn: "1 / -1" }}>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            gap: 12,
            flexWrap: "wrap",
          }}
        >
          <div>
            <h3>本组织治理</h3>
            <p style={{ marginBottom: 0 }}>
              管理本组织成员、能力角色与配额。技能货架运营请到「技能市场」；不能跨组织、不能改平台超管、不能发布全平台可见。
            </p>
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <Select
              style={{ minWidth: 220 }}
              value={orgId}
              onChange={setOrgId}
              options={orgs.map((o) => ({
                value: o.org_id,
                label: `${o.name} (${o.org_id})`,
              }))}
            />
            <Button
              icon={<RefreshCw size={15} />}
              onClick={() => {
                void loadOrgs();
                if (orgId) {
                  void loadMembers(orgId);
                  void loadRoles(orgId);
                  void loadQuota(orgId);
                }
              }}
            >
              刷新
            </Button>
          </div>
        </div>
        {currentOrg ? (
          <p style={{ marginTop: 8 }}>
            当前组织：<Tag color="blue">{currentOrg.name}</Tag>
            <Tag>组织管理员</Tag>
          </p>
        ) : null}
      </article>

      <Tabs
        style={{ gridColumn: "1 / -1" }}
        items={[
          {
            key: "members",
            label: "成员",
            children: (
              <div className={styles.grid}>
                <article className={styles.card}>
                  <h3>添加成员</h3>
                  <div className={styles.form}>
                    <label>
                      用户名
                      <Input
                        value={addUsername}
                        placeholder="已有 Hub 账号的用户名"
                        onChange={(e) => setAddUsername(e.target.value)}
                      />
                    </label>
                    <label>
                      组织角色
                      <Select
                        value={addRole}
                        onChange={setAddRole}
                        options={[
                          { value: "member", label: "成员" },
                          { value: "admin", label: "组织管理员" },
                        ]}
                      />
                    </label>
                    <Button
                      type="primary"
                      icon={<UserPlus size={15} />}
                      loading={busy}
                      onClick={() => void addMember()}
                    >
                      加入本组织
                    </Button>
                  </div>
                </article>
                <article className={styles.card}>
                  <h3>成员列表（{members.length}）</h3>
                  {!members.length ? (
                    <p>暂无成员</p>
                  ) : (
                    <div className={styles.list}>
                      {members.map((m) => (
                        <div key={m.user_id} className={styles.listRow}>
                          <div>
                            <strong>{m.username || m.user_id}</strong>
                            <div>
                              <Tag
                                color={
                                  m.member_role === "admin" ? "gold" : "default"
                                }
                              >
                                {m.member_role === "admin"
                                  ? "组织管理员"
                                  : "成员"}
                              </Tag>
                            </div>
                          </div>
                          <div style={{ display: "flex", gap: 8, flexShrink: 0 }}>
                            <Select
                              size="small"
                              value={
                                m.member_role === "admin" ? "admin" : "member"
                              }
                              style={{ width: 130 }}
                              options={[
                                { value: "member", label: "成员" },
                                { value: "admin", label: "组织管理员" },
                              ]}
                              onChange={(v) =>
                                void changeMemberRole(
                                  m,
                                  v as "member" | "admin",
                                )
                              }
                            />
                            <Button
                              size="small"
                              danger
                              icon={<Trash2 size={14} />}
                              onClick={() => removeMember(m)}
                            />
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </article>
              </div>
            ),
          },
          {
            key: "rbac",
            label: "能力角色",
            children: (
              <div className={styles.grid}>
                <article className={styles.card}>
                  <h3>选择成员</h3>
                  <Select
                    showSearch
                    optionFilterProp="label"
                    style={{ width: "100%" }}
                    placeholder="选择本组织成员"
                    value={selectedUserId}
                    onChange={setSelectedUserId}
                    options={members.map((m) => ({
                      value: m.user_id,
                      label: `${m.username} (${m.member_role})`,
                    }))}
                  />
                  <p>仅可管理本组织成员的业务角色（不可分配 bee.operator）。</p>
                </article>
                <article className={styles.card}>
                  <h3>角色绑定</h3>
                  {!selectedUserId ? (
                    <p>请先选择成员</p>
                  ) : (
                    <>
                      <Select
                        mode="multiple"
                        style={{ width: "100%" }}
                        value={pickedRoles}
                        onChange={setPickedRoles}
                        options={roles.map((r) => ({
                          value: r.role_id,
                          label: `${r.name} (${r.role_id})`,
                        }))}
                      />
                      <div style={{ marginTop: 12 }}>
                        <Button
                          type="primary"
                          icon={<Save size={15} />}
                          loading={busy}
                          onClick={() => void saveRoles()}
                        >
                          保存角色
                        </Button>
                      </div>
                      {entitlements ? (
                        <div style={{ marginTop: 16 }}>
                          <strong>当前权限摘要</strong>
                          <div className={styles.tags}>
                            {(entitlements.permissions || [])
                              .slice(0, 24)
                              .map((p) => (
                                <Tag key={p}>{p}</Tag>
                              ))}
                          </div>
                          <strong>允许的官方技能</strong>
                          <div className={styles.tags}>
                            {(entitlements.allowed_skills || []).map((s) => (
                              <Tag key={s} color="blue">
                                {s}
                              </Tag>
                            ))}
                          </div>
                        </div>
                      ) : null}
                    </>
                  )}
                </article>
              </div>
            ),
          },
          {
            key: "quota",
            label: "配额",
            children: (
              <article className={styles.card}>
                <h3>本组织日配额默认值</h3>
                <p>
                  对本组织成员生效（用户未单独覆盖时）。-1 表示不限。
                  {quotaInherited ? (
                    <Tag color="default" style={{ marginLeft: 8 }}>
                      当前继承平台默认
                    </Tag>
                  ) : (
                    <Tag color="blue" style={{ marginLeft: 8 }}>
                      已自定义
                    </Tag>
                  )}
                </p>
                <div className={styles.form}>
                  <label>
                    每日对话上限
                    <Input
                      type="number"
                      value={quotaChat}
                      onChange={(e) =>
                        setQuotaChat(Number(e.target.value || -1))
                      }
                    />
                  </label>
                  <label>
                    每日 Token 上限
                    <Input
                      type="number"
                      value={quotaToken}
                      onChange={(e) =>
                        setQuotaToken(Number(e.target.value || -1))
                      }
                    />
                  </label>
                  <label>
                    时区
                    <Input
                      value={quotaTz}
                      onChange={(e) => setQuotaTz(e.target.value)}
                    />
                  </label>
                  <Button
                    type="primary"
                    icon={<Save size={15} />}
                    loading={busy}
                    onClick={() => void saveQuota()}
                  >
                    保存配额
                  </Button>
                </div>
              </article>
            ),
          },
          {
            key: "skills",
            label: "技能运营",
            children: (
              <article className={styles.card}>
                <h3>本组织技能货架</h3>
                <p>
                  组织管理员可在「技能市场」对本组织技能做精选、分类、下架，以及标记「组织官方」。
                  全平台可见与平台官方仅平台超管可设。
                </p>
                <Button
                  type="primary"
                  onClick={() => {
                    window.location.hash = "#/marketplace";
                  }}
                >
                  打开技能市场
                </Button>
              </article>
            ),
          },
        ]}
      />
    </div>
  );
}
