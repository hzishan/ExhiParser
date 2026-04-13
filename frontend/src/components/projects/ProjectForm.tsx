import { useEffect } from "react";
import { Form, Input, Modal, Select, message } from "antd";
import type { ProjectCreate } from "../../types/project";
import { STATUS_OPTIONS } from "../../types/project";

interface Props {
  open: boolean;
  onClose: () => void;
  onSubmit: (data: ProjectCreate) => Promise<void>;
  initialValues?: Partial<ProjectCreate>;
}

export default function ProjectForm({ open, onClose, onSubmit, initialValues }: Props) {
  const [form] = Form.useForm<ProjectCreate>();
  const isEdit = !!initialValues && Object.keys(initialValues).length > 0;

  useEffect(() => {
    if (open) form.setFieldsValue(initialValues ?? {});
  }, [open, initialValues]);

  const handleOk = async () => {
    try {
      const values = await form.validateFields();
      await onSubmit(values);
      form.resetFields();
      onClose();
    } catch (err: any) {
      if (err?.errorFields) return;
      message.error("操作失敗，請稍後再試");
    }
  };

  const handleCancel = () => {
    form.resetFields();
    onClose();
  };

  return (
    <Modal
      title={isEdit ? "編輯專案" : "新增專案"}
      open={open}
      onOk={handleOk}
      onCancel={handleCancel}
      okText={isEdit ? "確認更新" : "確認新增"}
      cancelText="取消"
      width={640}
      destroyOnHidden
    >
      <Form form={form} layout="vertical" requiredMark="optional">
        <Form.Item name="project_name" label="專案名稱" rules={[{ required: true }]}>
          <Input placeholder="例：AI 品質檢測系統" />
        </Form.Item>

        <Form.Item name="status" label="狀態" initialValue="規劃中">
          <Select options={STATUS_OPTIONS.map((s) => ({ label: s, value: s }))} />
        </Form.Item>

        <Form.Item name="project_manager" label="專案經理 (PM)">
          <Input placeholder="姓名" />
        </Form.Item>

        <Form.Item name="account_manager" label="業務 (AM)">
          <Input placeholder="姓名" />
        </Form.Item>

        <Form.Item name="tech_tags" label="技術標籤">
          <Input placeholder="例：LLM, YOLO, React（逗號分隔）" />
        </Form.Item>

        <Form.Item name="buget" label="預算">
          <Input placeholder="例：500,000 或 50萬" />
        </Form.Item>

        <Form.Item name="period" label="時程">
          <Input placeholder="例：2026-Q2 或 2026-04~2026-09" />
        </Form.Item>

        <Form.Item name="description" label="專案描述">
          <Input.TextArea rows={4} placeholder="專案背景、目標、範圍…" />
        </Form.Item>
      </Form>
    </Modal>
  );
}
