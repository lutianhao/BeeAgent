import { useCallback, useEffect, useState } from "react";
import { App, Button, Form, Input, Modal, Select, Skeleton, Switch, Tag } from "antd";
import { Plus, RefreshCw } from "lucide-react";
import { hubApi, type HubChangelog } from "../../../api/modules/hub";
import styles from "./governance.module.less";

export default function ChangelogAdmin() {
  const { message } = App.useApp();
  const [loading, setLoading] = useState(true);
  const [items, setItems] = useState<HubChangelog[]>([]);
  const [error, setError] = useState("");
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<HubChangelog | null>(null);
  const [busy, setBusy] = useState(false);
  const [form] = Form.useForm<{
    title: string;
    body: string;
    version?: string;
    publish?: boolean;
    status?: "draft" | "published";
  }>();

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await hubApi.adminListChangelogs(100);
      setItems(res.items || []);
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const openCreate = () => {
    setEditing(null);
    form.setFieldsValue({
      title: "",
      body: "",
      version: "",
      publish: true,
    });
    setModalOpen(true);
  };

  const openEdit = (item: HubChangelog) => {
    setEditing(item);
    form.setFieldsValue({
      title: item.title,
      body: item.body,
      version: item.version || "",
      status: item.status === "published" ? "published" : "draft",
    });
    setModalOpen(true);
  };

  const submit = async () => {
    const values = await form.validateFields();
    setBusy(true);
    try {
      if (editing) {
        await hubApi.adminUpdateChangelog(editing.changelog_id, {
          title: values.title,
          body: values.body,
          version: values.version || "",
          status: values.status,
        });
        message.success("已更新");
      } else {
        await hubApi.adminCreateChangelog({
          title: values.title,
          body: values.body,
          version: values.version || "",
          publish: Boolean(values.publish),
        });
        message.success("已创建");
      }
      setModalOpen(false);
      await load();
    } catch (e) {
      message.error(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={styles.stack}>
      <div className={styles.actions}>
        <Button icon={<RefreshCw size={15} />} onClick={() => void load()}>
          刷新
        </Button>
        <Button type="primary" icon={<Plus size={15} />} onClick={openCreate}>
          发布更新日志
        </Button>
      </div>
      {loading ? (
        <Skeleton active />
      ) : error ? (
        <p className={styles.muted}>{error}</p>
      ) : items.length === 0 ? (
        <p className={styles.muted}>暂无更新日志</p>
      ) : (
        <div className={styles.stack}>
          {items.map((item) => (
            <article key={item.changelog_id} className={styles.card}>
              <div className={styles.row}>
                <strong>{item.title}</strong>
                <Tag color={item.status === "published" ? "green" : "default"}>
                  {item.status === "published" ? "已发布" : "草稿"}
                </Tag>
              </div>
              <p className={styles.muted}>
                {item.version ? `版本 ${item.version} · ` : ""}
                {item.published_at || item.updated_at || ""}
              </p>
              <p className={styles.muted} style={{ whiteSpace: "pre-wrap" }}>
                {item.body.slice(0, 240)}
                {item.body.length > 240 ? "…" : ""}
              </p>
              <div className={styles.actions}>
                <Button size="small" onClick={() => openEdit(item)}>
                  编辑
                </Button>
                {item.status !== "published" ? (
                  <Button
                    size="small"
                    type="primary"
                    onClick={() =>
                      void hubApi
                        .adminUpdateChangelog(item.changelog_id, {
                          status: "published",
                        })
                        .then(load)
                        .catch((e) =>
                          message.error(
                            e instanceof Error ? e.message : String(e),
                          ),
                        )
                    }
                  >
                    发布
                  </Button>
                ) : (
                  <Button
                    size="small"
                    onClick={() =>
                      void hubApi
                        .adminUpdateChangelog(item.changelog_id, {
                          status: "draft",
                        })
                        .then(load)
                        .catch((e) =>
                          message.error(
                            e instanceof Error ? e.message : String(e),
                          ),
                        )
                    }
                  >
                    下线
                  </Button>
                )}
              </div>
            </article>
          ))}
        </div>
      )}

      <Modal
        open={modalOpen}
        title={editing ? "编辑更新日志" : "新建更新日志"}
        onCancel={() => setModalOpen(false)}
        onOk={() => void submit()}
        confirmLoading={busy}
        width={640}
        destroyOnClose
      >
        <Form form={form} layout="vertical">
          <Form.Item
            name="title"
            label="标题"
            rules={[{ required: true, message: "请输入标题" }]}
          >
            <Input maxLength={200} />
          </Form.Item>
          <Form.Item name="version" label="版本号（可选）">
            <Input maxLength={64} placeholder="如 2026-12-15" />
          </Form.Item>
          <Form.Item
            name="body"
            label="正文（纯文本，可直接粘贴微信稿）"
            rules={[{ required: true, message: "请输入正文" }]}
          >
            <Input.TextArea rows={12} maxLength={20000} />
          </Form.Item>
          {editing ? (
            <Form.Item name="status" label="状态">
              <Select
                options={[
                  { value: "draft", label: "草稿" },
                  { value: "published", label: "已发布" },
                ]}
              />
            </Form.Item>
          ) : (
            <Form.Item
              name="publish"
              label="立即发布"
              valuePropName="checked"
            >
              <Switch />
            </Form.Item>
          )}
        </Form>
      </Modal>
    </div>
  );
}
