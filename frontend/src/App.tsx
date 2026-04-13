import { Layout, Menu } from "antd";
import { useState } from "react";
import { ShopOutlined, ProjectOutlined } from "@ant-design/icons";
import VendorsPage from "./pages/VendorsPage";
import ProjectsPage from "./pages/ProjectsPage";

const { Sider, Content, Header } = Layout;

const MENU_ITEMS = [
  { key: "vendors",  icon: <ShopOutlined />,   label: "廠商管理" },
  { key: "projects", icon: <ProjectOutlined />, label: "專案管理" },
];

export default function App() {
  const [page, setPage] = useState("vendors");

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Sider theme="dark" width={200}>
        <div style={{ color: "#fff", fontSize: 18, fontWeight: 700, padding: "20px 24px 12px" }}>
          VRM
        </div>
        <Menu
          theme="dark"
          selectedKeys={[page]}
          items={MENU_ITEMS}
          onClick={({ key }) => setPage(key)}
        />
      </Sider>
      <Layout>
        <Header style={{ background: "#fff", paddingLeft: 24, fontSize: 16, fontWeight: 600 }}>
          {MENU_ITEMS.find((m) => m.key === page)?.label}
        </Header>
        <Content style={{ background: "#f5f5f5", minHeight: "100%" }}>
          {page === "vendors"  && <VendorsPage />}
          {page === "projects" && <ProjectsPage />}
        </Content>
      </Layout>
    </Layout>
  );
}
