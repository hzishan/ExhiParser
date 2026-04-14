/**
 * AI 文件解析面板
 * 流程：上傳 → AI 解析 → 預覽表格（衝突列黃底）→ 逐筆解決衝突 → 匯入 / 下載
 */
import { useState } from "react";
import {
  Upload, Button, Table, Input, Space, Typography,
  message, Modal, Tag, Badge, Progress,
} from "antd";
import {
  InboxOutlined, DownloadOutlined, CloudUploadOutlined,
  WarningOutlined, CheckCircleOutlined,
} from "@ant-design/icons";
import type { Vendor, AIVendorRecord } from "../../types/vendor";
import type { AIProjectRecord } from "../../types/project";
import { parserApi, vendorApi, projectApi } from "../../services/api";

const { Dragger } = Upload;
const { Title, Text } = Typography;

// ── 型別 ──────────────────────────────────────────────────────

interface Props {
  mode: "vendors" | "projects";
  onImportDone?: () => void;
}

type AnyRecord = AIVendorRecord | AIProjectRecord;
interface FieldDef { key: string; label: string }

type ConflictDecision = "pending" | "overwrite" | "add_new";

interface ParsedRow {
  key: string;
  data: AnyRecord;
  conflict: {
    existingRecord: Vendor;
    decision: ConflictDecision;
  } | null;
}

// ── 欄位定義 ──────────────────────────────────────────────────

const VENDOR_FIELDS: FieldDef[] = [
  { key: "vendor_name",   label: "廠商名稱" },
  { key: "services",      label: "服務項目" },
  { key: "contact_name",  label: "聯絡人" },
  { key: "contact_phone", label: "電話" },
  { key: "contact_email", label: "Email" },
  { key: "details",       label: "細節說明" },
  { key: "notes",         label: "備註" },
];

const PROJECT_FIELDS: FieldDef[] = [
  { key: "project_name",    label: "專案名稱" },
  { key: "project_manager", label: "PM" },
  { key: "account_manager", label: "AM" },
  { key: "tech_tags",       label: "技術標籤" },
  { key: "description",     label: "描述" },
  { key: "status",          label: "狀態" },
  { key: "buget",           label: "預算" },
  { key: "period",          label: "時程" },
];

function getNameKey(mode: "vendors" | "projects") {
  return mode === "vendors" ? "vendor_name" : "project_name";
}

// ── 模糊比對 helpers ──────────────────────────────────────────

function normalizeCompanyName(name: string): string {
  return name
    .trim()
    .toLowerCase()
    .replace(/([\s\u3000]*(股份有限公司|有限公司|corporation|corp\.?|inc\.?|ltd\.?|co\.,?\s*ltd\.?))$/i, "")
    .trim();
}

function findFuzzyVendor(normKey: string, map: Map<string, Vendor>): Vendor | null {
  if (!normKey) return null;
  const exact = map.get(normKey);
  if (exact) return exact;
  // 子字串包含關係（縮寫 vs 全名）
  for (const [ek, v] of map.entries()) {
    if (ek && (normKey.includes(ek) || ek.includes(normKey))) return v;
  }
  return null;
}

// ── 主元件 ────────────────────────────────────────────────────

interface ParseProgress {
  percent: number;
  message: string;
  stage: string;
}

export default function DocParser({ mode, onImportDone }: Props) {
  const [parsing, setParsing]     = useState(false);
  const [importing, setImporting] = useState(false);
  const [rows, setRows]           = useState<ParsedRow[]>([]);
  const [conflictRow, setConflictRow] = useState<ParsedRow | null>(null);
  const [editingData, setEditingData] = useState<AnyRecord | null>(null);
  const [progress, setProgress]   = useState<ParseProgress>({ percent: 0, message: "", stage: "idle" });

  const fields  = mode === "vendors" ? VENDOR_FIELDS : PROJECT_FIELDS;
  const nameKey = getNameKey(mode);

  const pendingConflicts = rows.filter(r => r.conflict?.decision === "pending").length;

  // ── 上傳 / 解析 ───────────────────────────────────────────
  // beforeUpload 必須同步 return false，async 工作另起函式
  // 避免 Ant Design 在 Promise resolve 時觸發內部狀態更新重置畫面

  const handleUpload = (file: File) => {
    void doParse(file);
    return false;
  };

  const doParse = async (file: File) => {
    setParsing(true);
    setRows([]);
    setProgress({ percent: 3, message: "準備中…", stage: "idle" });

    const calcPercent = (data: any): number => {
      if (data.stage === "extracting") return 5;
      if (data.stage === "section")    return data.total > 0 ? 5 + Math.round((data.current / data.total) * 85) : 50;
      if (data.stage === "merging")    return 93;
      if (data.stage === "done")       return 100;
      return 0;
    };

    try {
      let parsed: AnyRecord[] = [];

      if (mode === "vendors") {
        // ── 串流解析（廠商）──────────────────────────────────
        const baseURL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://localhost:8000/api/v1";
        const form = new FormData();
        form.append("file", file);
        const resp = await fetch(`${baseURL}/parser/vendors/stream`, { method: "POST", body: form });
        if (!resp.ok || !resp.body) throw new Error(`HTTP ${resp.status}`);

        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const parts = buffer.split("\n\n");
          buffer = parts.pop() ?? "";
          for (const part of parts) {
            if (!part.startsWith("data: ")) continue;
            const data = JSON.parse(part.slice(6));
            setProgress({ percent: calcPercent(data), message: data.message ?? "", stage: data.stage });
            if (data.stage === "done") parsed = data.result.parsed as AnyRecord[];
          }
        }
      } else {
        // ── 一般解析（專案）──────────────────────────────────
        setProgress({ percent: 50, message: "AI 解析中…", stage: "text_chunk" });
        const resp = await parserApi.parseProjectFile(file);
        parsed = resp.data.parsed as AnyRecord[];
        setProgress({ percent: 100, message: "解析完成！", stage: "done" });
      }

      // ── 衝突偵測（廠商）：抓全部清單做 fuzzy 比對 ────────
      const existingNormMap = new Map<string, Vendor>();
      if (mode === "vendors") {
        try {
          const res = await vendorApi.list(1000);
          for (const v of (res.data.list ?? [])) {
            const normKey = normalizeCompanyName(v.vendor_name ?? "");
            if (normKey) existingNormMap.set(normKey, v);
          }
        } catch { /* 跳過衝突偵測 */ }
      }

      const newRows: ParsedRow[] = parsed.map((r, i) => {
        const name = ((r as any)[nameKey] ?? "").trim();
        const existing = mode === "vendors"
          ? findFuzzyVendor(normalizeCompanyName(name), existingNormMap)
          : null;
        return { key: String(i), data: r, conflict: existing ? { existingRecord: existing, decision: "pending" } : null };
      });

      if (newRows.length === 0) message.warning("AI 未解析到任何資料，請確認文件內容或換用其他格式");
      setRows(newRows);
    } catch {
      message.error("解析失敗，請確認檔案格式或稍後再試");
      setProgress({ percent: 0, message: "", stage: "idle" });
    } finally {
      setParsing(false);
    }
  };

  // ── 預覽表格 row 編輯 ─────────────────────────────────────

  const updateRowField = (key: string, fieldKey: string, value: string) => {
    setRows(prev => prev.map(r =>
      r.key !== key ? r : { ...r, data: { ...r.data, [fieldKey]: value || undefined } }
    ));
  };

  const deleteRow = (key: string) => {
    setRows(prev => prev.filter(r => r.key !== key));
  };

  // ── 衝突 Modal 操作 ───────────────────────────────────────

  const openConflict = (row: ParsedRow) => {
    setConflictRow(row);
    setEditingData({ ...row.data });
  };

  const closeConflict = () => {
    setConflictRow(null);
    setEditingData(null);
  };

  const updateEditingField = (fieldKey: string, value: string) => {
    setEditingData(prev => prev ? { ...prev, [fieldKey]: value || undefined } : prev);
  };

  const resolveConflict = (decision: "overwrite" | "add_new") => {
    if (!conflictRow || !editingData) return;
    setRows(prev => prev.map(r =>
      r.key !== conflictRow.key ? r : {
        ...r,
        data: editingData,
        conflict: r.conflict ? { ...r.conflict, decision } : null,
      }
    ));
    closeConflict();
  };

  // ── 匯入 ──────────────────────────────────────────────────

  const handleImport = async () => {
    setImporting(true);
    try {
      const creates: AnyRecord[] = rows
        .filter(r => r.conflict === null || r.conflict.decision === "add_new")
        .map(r => r.data);
      const updates = rows
        .filter(r => r.conflict?.decision === "overwrite")
        .map(r => ({ id: r.conflict!.existingRecord.Id, data: r.data }));

      for (const u of updates) {
        await vendorApi.update(u.id, u.data as any);
      }
      if (creates.length > 0) {
        if (mode === "vendors") {
          await vendorApi.createBulk({ records: creates as AIVendorRecord[] });
        } else {
          await projectApi.createBulk({ records: creates as AIProjectRecord[] });
        }
      }

      message.success(`完成：新增 ${creates.length} 筆，覆蓋更新 ${updates.length} 筆`);
      setRows([]);
      onImportDone?.();
    } catch {
      message.error("匯入失敗，請稍後再試");
    } finally {
      setImporting(false);
    }
  };

  const handleDownload = () => {
    const data = rows.map(r => r.data);
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url  = URL.createObjectURL(blob);
    const a    = document.createElement("a");
    a.href = url;
    a.download = `${mode}_parsed.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  // ── 表格欄位 ──────────────────────────────────────────────

  const makeEditableCol = (title: string, fieldKey: string, width?: number) => ({
    title,
    dataIndex: fieldKey,
    key: fieldKey,
    width,
    render: (v: string, row: ParsedRow) => (
      <Input
        value={(row.data as any)[fieldKey] ?? ""}
        placeholder="—"
        size="small"
        onChange={e => updateRowField(row.key, fieldKey, e.target.value)}
      />
    ),
  });

  const vendorCols = [
    makeEditableCol("廠商名稱", "vendor_name", 140),
    makeEditableCol("服務項目", "services", 160),
    makeEditableCol("聯絡人",   "contact_name", 90),
    makeEditableCol("電話",     "contact_phone", 120),
    makeEditableCol("Email",    "contact_email", 160),
    makeEditableCol("細節說明", "details"),
    makeEditableCol("備註",     "notes", 120),
    {
      title: "", key: "action", width: 120, fixed: "right" as const,
      render: (_: unknown, row: ParsedRow) => (
        <Space size={4}>
          {row.conflict && (
            <Button
              size="small"
              type={row.conflict.decision === "pending" ? "primary" : "default"}
              danger={row.conflict.decision === "pending"}
              icon={row.conflict.decision === "pending"
                ? <WarningOutlined />
                : <CheckCircleOutlined />}
              onClick={() => openConflict(row)}
            >
              {row.conflict.decision === "pending" ? "解決衝突" : "已解決"}
            </Button>
          )}
          <Button danger size="small" onClick={() => deleteRow(row.key)}>刪除</Button>
        </Space>
      ),
    },
  ];

  const projectCols = [
    makeEditableCol("專案名稱", "project_name", 140),
    makeEditableCol("PM",       "project_manager", 90),
    makeEditableCol("AM",       "account_manager", 90),
    makeEditableCol("技術標籤", "tech_tags"),
    makeEditableCol("狀態",     "status", 90),
    makeEditableCol("預算",     "buget", 100),
    makeEditableCol("時程",     "period", 120),
    {
      title: "", key: "action", width: 60, fixed: "right" as const,
      render: (_: unknown, row: ParsedRow) => (
        <Button danger size="small" onClick={() => deleteRow(row.key)}>刪除</Button>
      ),
    },
  ];

  const columns = mode === "vendors" ? vendorCols : projectCols;

  // ── 衝突 Modal ────────────────────────────────────────────

  const renderConflictModal = () => {
    if (!conflictRow?.conflict || !editingData) return null;
    const existing = conflictRow.conflict.existingRecord;

    const tableData = fields.map(f => {
      const existVal = (existing as any)[f.key] as string | undefined;
      const newVal   = (editingData as any)[f.key] as string | undefined;
      const isDiff   = (existVal ?? "") !== (newVal ?? "");
      return { key: f.key, label: f.label, existVal, newVal, isDiff };
    });

    const modalCols = [
      {
        title: "欄位", dataIndex: "label", key: "label", width: 90,
        render: (v: string, row: any) => (
          <Space size={4}>
            {row.isDiff && <span style={{ color: "#faad14" }}>●</span>}
            <Text>{v}</Text>
          </Space>
        ),
      },
      {
        title: <Tag color="blue">NocoDB 現有</Tag>,
        dataIndex: "existVal", key: "exist",
        render: (v: string | undefined, row: any) => (
          <span style={{
            display: "block",
            padding: "4px 8px",
            borderRadius: 4,
            background: row.isDiff ? "#fff7e6" : undefined,
            minHeight: 24,
            color: v ? undefined : "#bbb",
          }}>
            {v ?? "—"}
          </span>
        ),
      },
      {
        title: <Tag color="green">新解析（可編輯）</Tag>,
        dataIndex: "newVal", key: "new",
        render: (v: string | undefined, row: any) => (
          <Input
            value={v ?? ""}
            placeholder="—"
            style={{ background: row.isDiff ? "#fff7e6" : undefined }}
            onChange={e => updateEditingField(row.key, e.target.value)}
          />
        ),
      },
    ];

    const currentDecision = conflictRow.conflict.decision;

    return (
      <Modal
        open={!!conflictRow}
        title={
          <Space>
            <WarningOutlined style={{ color: "#faad14" }} />
            <span>解決衝突：{(editingData as any)[nameKey]}</span>
          </Space>
        }
        width={780}
        onCancel={closeConflict}
        footer={
          <Space style={{ width: "100%", justifyContent: "flex-end" }}>
            <Button onClick={closeConflict}>取消</Button>
            <Button
              onClick={() => resolveConflict("add_new")}
              type={currentDecision === "add_new" ? "primary" : "default"}
            >
              新增一筆（保留現有不動）
            </Button>
            <Button
              type="primary"
              onClick={() => resolveConflict("overwrite")}
            >
              覆蓋現有記錄
            </Button>
          </Space>
        }
      >
        <Table
          dataSource={tableData}
          columns={modalCols}
          rowKey="key"
          size="small"
          pagination={false}
          style={{ marginTop: 8 }}
        />
        <div style={{ marginTop: 12, color: "#888", fontSize: 12 }}>
          橘色 ● 表示新舊資料此欄位有差異。編輯「新解析」欄後選擇處理方式。
        </div>
      </Modal>
    );
  };

  // ── 渲染 ──────────────────────────────────────────────────

  return (
    <>
      <style>{`
        .conflict-pending td { background-color: #fffbe6 !important; }
        .conflict-resolved td { background-color: #f6ffed !important; }
      `}</style>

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

        {parsing && (
          <div style={{ padding: "8px 0" }}>
            <Progress
              percent={progress.percent}
              status={progress.stage === "done" ? "success" : "active"}
              strokeColor={{ from: "#108ee9", to: "#87d068" }}
            />
            <Text type="secondary" style={{ display: "block", textAlign: "center", marginTop: 6 }}>
              {progress.message || "準備中…"}
            </Text>
          </div>
        )}

        {rows.length > 0 && (
          <Space direction="vertical" style={{ width: "100%" }}>
            <Space style={{ justifyContent: "space-between", width: "100%" }}>
              <Title level={5} style={{ margin: 0 }}>
                解析結果（共 {rows.length} 筆）
                {pendingConflicts > 0 && (
                  <Badge
                    count={`${pendingConflicts} 筆衝突待確認`}
                    style={{ marginLeft: 12, backgroundColor: "#faad14" }}
                  />
                )}
              </Title>
            </Space>

            <Table
              dataSource={rows}
              columns={columns}
              rowKey="key"
              size="small"
              scroll={{ x: true }}
              pagination={false}
              rowClassName={(row: ParsedRow) => {
                if (!row.conflict) return "";
                return row.conflict.decision === "pending"
                  ? "conflict-pending"
                  : "conflict-resolved";
              }}
            />

            <Space>
              <Button
                type="primary"
                icon={<CloudUploadOutlined />}
                loading={importing}
                disabled={pendingConflicts > 0}
                title={pendingConflicts > 0 ? `還有 ${pendingConflicts} 筆衝突需先解決` : ""}
                onClick={handleImport}
                size="large"
              >
                {pendingConflicts > 0
                  ? `還有 ${pendingConflicts} 筆衝突待確認`
                  : `直接匯入（${rows.filter(r => !r.conflict || r.conflict.decision !== "overwrite").length} 筆新增，${rows.filter(r => r.conflict?.decision === "overwrite").length} 筆覆蓋）`
                }
              </Button>
              <Button icon={<DownloadOutlined />} onClick={handleDownload} size="large">
                下載 JSON
              </Button>
            </Space>
          </Space>
        )}
      </Space>

      {renderConflictModal()}
    </>
  );
}
