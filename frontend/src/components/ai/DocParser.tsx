/**
 * AI 文件解析面板
 * 流程：上傳檔案 → AI 解析 → 預覽 / 編輯 → 下載 JSON → 回到列表用「批次上傳 JSON」匯入
 */
import { useState } from "react";
import {
  Upload, Button, Alert, Table, Input,
  Space, Typography, Spin, message,
} from "antd";
import { InboxOutlined, DownloadOutlined, CloudUploadOutlined } from "@ant-design/icons";
import type { AIVendorRecord } from "../../types/vendor";
import type { AIProjectRecord } from "../../types/project";
import { parserApi, vendorApi, projectApi } from "../../services/api";

const { Dragger } = Upload;
const { Title } = Typography;

interface Props {
  mode: "vendors" | "projects";
}

type AnyRecord = AIVendorRecord | AIProjectRecord;

export default function DocParser({ mode }: Props) {
  const [parsing, setParsing]       = useState(false);
  const [importing, setImporting]   = useState(false);
  const [warnings, setWarnings]     = useState<string[]>([]);
  const [records, setRecords]       = useState<AnyRecord[]>([]);

  const handleUpload = async (file: File) => {
    setParsing(true);
    setRecords([]);
    setWarnings([]);
    try {
      const resp = mode === "vendors"
        ? await parserApi.parseVendorFile(file)
        : await parserApi.parseProjectFile(file);
      setRecords(resp.data.parsed as AnyRecord[]);
      setWarnings(resp.data.warnings ?? []);
    } catch {
      message.error("解析失敗，請確認檔案格式或稍後再試");
    } finally {
      setParsing(false);
    }
    return false;
  };

  const handleImport = async () => {
    setImporting(true);
    try {
      if (mode === "vendors") {
        await vendorApi.createBulk({ records: records as AIVendorRecord[] });
      } else {
        await projectApi.createBulk({ records: records as AIProjectRecord[] });
      }
      message.success(`成功匯入 ${records.length} 筆資料`);
      setRecords([]);
      setWarnings([]);
    } catch {
      message.error("匯入失敗，請稍後再試");
    } finally {
      setImporting(false);
    }
  };

  const handleDownload = () => {
    const json = JSON.stringify(records, null, 2);
    const blob = new Blob([json], { type: "application/json" });
    const url  = URL.createObjectURL(blob);
    const a    = document.createElement("a");
    a.href     = url;
    a.download = `${mode}_parsed.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  // ── 廠商欄位 ──────────────────────────────────────────────
  const vendorColumns = [
    {
      title: "廠商名稱", dataIndex: "vendor_name", key: "vendor_name",
      render: (v: string, _: AnyRecord, idx: number) => (
        <Input value={v} onChange={(e) => {
          const next = [...records] as AIVendorRecord[];
          next[idx] = { ...next[idx], vendor_name: e.target.value };
          setRecords(next);
        }} />
      ),
    },
    {
      title: "服務項目", dataIndex: "services", key: "services",
      render: (v: string, _: AnyRecord, idx: number) => (
        <Input value={v} onChange={(e) => {
          const next = [...records] as AIVendorRecord[];
          next[idx] = { ...next[idx], services: e.target.value };
          setRecords(next);
        }} />
      ),
    },
    { title: "聯絡人",  dataIndex: "contact_name",  key: "contact_name",  width: 100 },
    { title: "電話",    dataIndex: "contact_phone",  key: "contact_phone", width: 130 },
    { title: "Email",   dataIndex: "contact_email",  key: "contact_email" },
    { title: "細節說明", dataIndex: "details",        key: "details" },
    { title: "備註",    dataIndex: "notes",           key: "notes" },
    {
      title: "", key: "del", width: 60,
      render: (_: unknown, __: unknown, idx: number) => (
        <Button danger size="small" onClick={() => setRecords(records.filter((_, i) => i !== idx))}>
          刪除
        </Button>
      ),
    },
  ];

  // ── 專案欄位 ──────────────────────────────────────────────
  const projectColumns = [
    {
      title: "專案名稱", dataIndex: "project_name", key: "project_name",
      render: (v: string, _: AnyRecord, idx: number) => (
        <Input value={v} onChange={(e) => {
          const next = [...records] as AIProjectRecord[];
          next[idx] = { ...next[idx], project_name: e.target.value };
          setRecords(next);
        }} />
      ),
    },
    { title: "PM",   dataIndex: "project_manager", key: "project_manager", width: 100 },
    { title: "AM",   dataIndex: "account_manager", key: "account_manager", width: 100 },
    { title: "狀態", dataIndex: "status",          key: "status",          width: 90  },
    { title: "預算", dataIndex: "buget",           key: "buget",           width: 110 },
    { title: "時程", dataIndex: "period",          key: "period",          width: 140 },
    {
      title: "", key: "del", width: 60,
      render: (_: unknown, __: unknown, idx: number) => (
        <Button danger size="small" onClick={() => setRecords(records.filter((_, i) => i !== idx))}>
          刪除
        </Button>
      ),
    },
  ];

  const columns = mode === "vendors" ? vendorColumns : projectColumns;

  return (
    <Space direction="vertical" style={{ width: "100%" }} size="large">
      <Dragger
        accept=".pdf,.docx,.png,.jpg,.jpeg,.txt"
        beforeUpload={handleUpload}
        showUploadList={false}
        disabled={parsing}
      >
        <p className="ant-upload-drag-icon"><InboxOutlined /></p>
        <p className="ant-upload-text">拖曳或點擊上傳文件</p>
        <p className="ant-upload-hint">支援 PDF、Word (.docx)、圖片（JPG/PNG）、TXT</p>
      </Dragger>

      {parsing && <Spin tip="AI 解析中，請稍候…" size="large" />}

      {records.length > 0 && (
        <Space direction="vertical" style={{ width: "100%" }}>
          {warnings.length > 0 && (
            <Alert
              type="warning"
              message="AI 解析提示"
              description={warnings.map((w, i) => <div key={i}>{w}</div>)}
              showIcon
            />
          )}

          <Title level={5}>
            解析結果（共 {records.length} 筆）— 確認後可直接匯入或下載 JSON
          </Title>

          <Table
            dataSource={records}
            columns={columns}
            rowKey={(_, i) => String(i)}
            size="small"
            scroll={{ x: true }}
            pagination={false}
          />

          <Space>
            <Button
              type="primary"
              icon={<CloudUploadOutlined />}
              loading={importing}
              disabled={records.length === 0}
              onClick={handleImport}
              size="large"
            >
              直接匯入（{records.length} 筆）
            </Button>
            <Button
              icon={<DownloadOutlined />}
              disabled={records.length === 0}
              onClick={handleDownload}
              size="large"
            >
              下載 JSON
            </Button>
          </Space>
        </Space>
      )}
    </Space>
  );
}
