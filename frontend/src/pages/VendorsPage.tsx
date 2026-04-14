/**
 * 廠商管理主頁面
 * - Table 列表
 * - 單筆新增 Modal
 * - 批次 CSV/JSON 上傳
 * - AI 文件解析（切換 Tab）
 */
import { useEffect, useState } from "react";
import {
  Button, Table, Space, Tabs, Typography,
  Upload, message, Tag, Popconfirm, Tooltip,
} from "antd";
import {
  PlusOutlined, UploadOutlined, RobotOutlined,
} from "@ant-design/icons";
import type { ColumnsType } from "antd/es/table";
import type { Vendor, VendorCreate } from "../types/vendor";
import { vendorApi } from "../services/api";
import VendorForm from "../components/vendors/VendorForm";
import DocParser from "../components/ai/DocParser";

const { Title } = Typography;

export default function VendorsPage() {
  const [vendors, setVendors]       = useState<Vendor[]>([]);
  const [loading, setLoading]       = useState(false);
  const [formOpen, setFormOpen]     = useState(false);
  const [editingVendor, setEditingVendor] = useState<Vendor | null>(null);

  const fetchVendors = async () => {
    setLoading(true);
    try {
      const resp = await vendorApi.list();
      setVendors(resp.data.list ?? []);
    } catch {
      message.error("載入失敗");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchVendors(); }, []);

  const handleCreate = async (data: VendorCreate) => {
    await vendorApi.create(data);
    message.success("新增成功");
    fetchVendors();
  };

  const handleUpdate = async (data: VendorCreate) => {
    if (!editingVendor) return;
    await vendorApi.update(editingVendor.Id, data);
    message.success("更新成功");
    setEditingVendor(null);
    fetchVendors();
  };

  const openEdit = (vendor: Vendor) => {
    setEditingVendor(vendor);
    setFormOpen(true);
  };

  const closeForm = () => {
    setFormOpen(false);
    setEditingVendor(null);
  };

  const handleDelete = async (id: number) => {
    await vendorApi.delete(id);
    message.success("已刪除");
    fetchVendors();
  };

  // 批次：接受 JSON 陣列檔案
  const handleJsonUpload = async (file: File) => {
    const text = await file.text();
    try {
      const records: VendorCreate[] = JSON.parse(text);
      await vendorApi.createBulk({ records });
      message.success(`批次上傳 ${records.length} 筆成功`);
      fetchVendors();
    } catch {
      message.error("JSON 格式錯誤");
    }
    return false;
  };

  const MAX_TAGS = 4;

  const columns: ColumnsType<Vendor> = [
    {
      title: "廠商名稱", dataIndex: "vendor_name", key: "vendor_name",
      fixed: "left", width: 150, ellipsis: { showTitle: true },
    },
    {
      title: "服務項目", dataIndex: "services", key: "services", width: 230,
      render: (v: string) => {
        if (!v) return "-";
        const tags = v.split(",").map((s) => s.trim()).filter(Boolean);
        const shown = tags.slice(0, MAX_TAGS);
        const hidden = tags.slice(MAX_TAGS);
        return (
          <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
            {shown.map((s) => (
              <Tag key={s} color="blue" style={{ margin: 0, maxWidth: 160, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{s}</Tag>
            ))}
            {hidden.length > 0 && (
              <Tooltip title={hidden.join("、")}>
                <Tag style={{ margin: 0, cursor: "pointer" }}>+{hidden.length} 項</Tag>
              </Tooltip>
            )}
          </div>
        );
      },
    },
    { title: "聯絡人",  dataIndex: "contact_name",  key: "contact_name",  width: 90,  ellipsis: { showTitle: true } },
    { title: "電話",    dataIndex: "contact_phone",  key: "contact_phone", width: 130 },
    { title: "Email",   dataIndex: "contact_email",  key: "contact_email", width: 180, ellipsis: { showTitle: true } },
    {
      title: "細節說明", dataIndex: "details", key: "details", width: 250,
      render: (v: string) => {
        if (!v) return "-";
        const parts = v.split(/(https?:\/\/[^\s]+)/g);
        const rendered = parts.map((part, i) =>
          /^https?:\/\//.test(part)
            ? <a key={i} href={part} target="_blank" rel="noreferrer">{part}</a>
            : <span key={i}>{part}</span>
        );
        return (
          <Tooltip title={v}>
            <div style={{ overflow: "hidden", display: "-webkit-box", WebkitLineClamp: 3, WebkitBoxOrient: "vertical" }}>
              {rendered}
            </div>
          </Tooltip>
        );
      },
    },
    {
      title: "備註", dataIndex: "notes", key: "notes", width: 190,
      render: (v: string) => {
        if (!v) return "-";
        return (
          <Tooltip title={v}>
            <div style={{ overflow: "hidden", display: "-webkit-box", WebkitLineClamp: 3, WebkitBoxOrient: "vertical", whiteSpace: "pre-wrap" }}>
              {v}
            </div>
          </Tooltip>
        );
      },
    },
    {
      title: "操作", key: "action", fixed: "right", width: 120,
      render: (_, record) => (
        <Space>
          <Button size="small" onClick={() => openEdit(record)}>編輯</Button>
          <Popconfirm title="確定刪除？" onConfirm={() => handleDelete(record.Id)}>
            <Button danger size="small">刪除</Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const tabItems = [
    {
      key: "list",
      label: "廠商列表",
      children: (
        <Space direction="vertical" style={{ width: "100%" }}>
          <Space>
            <Button type="primary" icon={<PlusOutlined />} onClick={() => setFormOpen(true)}>
              新增廠商
            </Button>
            <Upload beforeUpload={handleJsonUpload} accept=".json" showUploadList={false}>
              <Button icon={<UploadOutlined />}>批次上傳 JSON</Button>
            </Upload>
          </Space>
          <Table
            className="vendors-table"
            columns={columns}
            dataSource={vendors}
            rowKey="Id"
            loading={loading}
            scroll={{ x: 1340 }}
            size="middle"
          />
        </Space>
      ),
    },
    {
      key: "ai",
      label: (
        <span><RobotOutlined /> AI 文件解析</span>
      ),
      children: <DocParser mode="vendors" onImportDone={fetchVendors} />,
    },
  ];

  return (
    <div style={{ padding: 24 }}>
      <style>{`
        .vendors-table .ant-table-cell {
          vertical-align: top !important;
        }
      `}</style>
      <Title level={3}>廠商管理</Title>
      <Tabs items={tabItems} />
      <VendorForm
        open={formOpen}
        onClose={closeForm}
        onSubmit={editingVendor ? handleUpdate : handleCreate}
        initialValues={editingVendor ?? undefined}
      />
    </div>
  );
}
