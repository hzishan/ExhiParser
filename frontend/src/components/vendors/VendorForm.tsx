/**
 * 單筆廠商新增／編輯表單
 * - initialValues 有值 → 編輯模式
 * - initialValues 無值 → 新增模式
 */
import { useEffect } from "react";
import { Form, Input, Modal, message } from "antd";
import type { VendorCreate } from "../../types/vendor";

interface Props {
  open: boolean;
  onClose: () => void;
  onSubmit: (data: VendorCreate) => Promise<void>;
  initialValues?: Partial<VendorCreate>;
}

export default function VendorForm({ open, onClose, onSubmit, initialValues }: Props) {
  const [form] = Form.useForm<VendorCreate>();
  const isEdit = !!initialValues && Object.keys(initialValues).length > 0;

  // initialValues 改變時（切換到不同廠商）重新填入表單
  useEffect(() => {
    if (open) {
      form.setFieldsValue(initialValues ?? {});
    }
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
      title={isEdit ? "編輯廠商" : "新增廠商"}
      open={open}
      onOk={handleOk}
      onCancel={handleCancel}
      okText={isEdit ? "確認更新" : "確認新增"}
      cancelText="取消"
      width={600}
      destroyOnHidden
    >
      <Form
        form={form}
        layout="vertical"
        requiredMark="optional"
      >
        <Form.Item name="vendor_name" label="廠商名稱" rules={[{ required: true }]}>
          <Input placeholder="例：○○設計有限公司" />
        </Form.Item>

        <Form.Item name="services" label="服務項目" rules={[{ required: true }]}>
          <Input placeholder="例：網頁設計, 平面設計（逗號分隔）" />
        </Form.Item>

        <Form.Item name="contact_name" label="聯絡人" rules={[{ required: true }]}>
          <Input />
        </Form.Item>

        <Form.Item name="contact_phone" label="電話" rules={[{ required: true }]}>
          <Input />
        </Form.Item>

        <Form.Item
          name="contact_email"
          label="Email"
          rules={[{ required: true }, { type: "email", message: "Email 格式不正確" }]}
        >
          <Input />
        </Form.Item>

        <Form.Item name="details" label="細節說明" >
          <Input.TextArea rows={2} />
        </Form.Item>

        <Form.Item name="notes" label="備註">
          <Input.TextArea rows={4} />
        </Form.Item>

      </Form>
    </Modal>
  );
}
