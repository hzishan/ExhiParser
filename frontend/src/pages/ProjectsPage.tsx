import { useEffect, useState } from "react";
import {
  Button, Table, Space, Tabs, Typography,
  Upload, message, Tag, Popconfirm,
} from "antd";
import { PlusOutlined, UploadOutlined, RobotOutlined } from "@ant-design/icons";
import type { ColumnsType } from "antd/es/table";
import type { Project, ProjectCreate } from "../types/project";
import { projectApi } from "../services/api";
import ProjectForm from "../components/projects/ProjectForm";
import DocParser from "../components/ai/DocParser";

const { Title } = Typography;

const STATUS_COLOR: Record<string, string> = {
  "規劃中": "blue",
  "進行中": "green",
  "完成":   "default",
  "暫停":   "orange",
};

export default function ProjectsPage() {
  const [projects, setProjects]       = useState<Project[]>([]);
  const [loading, setLoading]         = useState(false);
  const [formOpen, setFormOpen]       = useState(false);
  const [editingProject, setEditingProject] = useState<Project | null>(null);

  const fetchProjects = async () => {
    setLoading(true);
    try {
      const resp = await projectApi.list();
      setProjects(resp.data.list ?? []);
    } catch {
      message.error("載入失敗");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchProjects(); }, []);

  const handleCreate = async (data: ProjectCreate) => {
    await projectApi.create(data);
    message.success("新增成功");
    fetchProjects();
  };

  const handleUpdate = async (data: ProjectCreate) => {
    if (!editingProject) return;
    await projectApi.update(editingProject.Id, data);
    message.success("更新成功");
    setEditingProject(null);
    fetchProjects();
  };

  const handleDelete = async (id: number) => {
    await projectApi.delete(id);
    message.success("已刪除");
    fetchProjects();
  };

  const openEdit = (project: Project) => {
    setEditingProject(project);
    setFormOpen(true);
  };

  const closeForm = () => {
    setFormOpen(false);
    setEditingProject(null);
  };

  const handleJsonUpload = async (file: File) => {
    const text = await file.text();
    try {
      const records: ProjectCreate[] = JSON.parse(text);
      await projectApi.createBulk({ records });
      message.success(`批次上傳 ${records.length} 筆成功`);
      fetchProjects();
    } catch {
      message.error("JSON 格式錯誤");
    }
    return false;
  };

  const columns: ColumnsType<Project> = [
    {
      title: "專案名稱", dataIndex: "project_name", key: "project_name",
      fixed: "left", width: 180,
    },
    {
      title: "狀態", dataIndex: "status", key: "status", width: 90,
      render: (v: string) => <Tag color={STATUS_COLOR[v] ?? "default"}>{v ?? "—"}</Tag>,
    },
    { title: "PM", dataIndex: "project_manager", key: "project_manager", width: 100 },
    { title: "AM", dataIndex: "account_manager", key: "account_manager", width: 100 },
    {
      title: "技術標籤", dataIndex: "tech_tags", key: "tech_tags",
      render: (v: string) =>
        v ? v.split(",").map((t) => <Tag key={t.trim()} color="purple">{t.trim()}</Tag>) : "—",
    },
    { title: "預算",  dataIndex: "buget",  key: "buget",  width: 110 },
    { title: "時程",  dataIndex: "period", key: "period", width: 160 },
    {
      title: "操作", key: "action", fixed: "right", width: 140,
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
      label: "專案列表",
      children: (
        <Space direction="vertical" style={{ width: "100%" }}>
          <Space>
            <Button type="primary" icon={<PlusOutlined />} onClick={() => setFormOpen(true)}>
              新增專案
            </Button>
            <Upload beforeUpload={handleJsonUpload} accept=".json" showUploadList={false}>
              <Button icon={<UploadOutlined />}>批次上傳 JSON</Button>
            </Upload>
          </Space>
          <Table
            columns={columns}
            dataSource={projects}
            rowKey="Id"
            loading={loading}
            scroll={{ x: 1000 }}
            size="middle"
          />
        </Space>
      ),
    },
    {
      key: "ai",
      label: <span><RobotOutlined /> AI 文件解析</span>,
      children: <DocParser mode="projects" onImportDone={fetchProjects} />,
    },
  ];

  return (
    <div style={{ padding: 24 }}>
      <Title level={3}>專案管理</Title>
      <Tabs items={tabItems} />
      <ProjectForm
        open={formOpen}
        onClose={closeForm}
        onSubmit={editingProject ? handleUpdate : handleCreate}
        initialValues={editingProject ?? undefined}
      />
    </div>
  );
}
