import { useState } from "react";
import { Outlet, useNavigate, useLocation } from "react-router-dom";
import { Layout, Menu, Button, Typography, Avatar, Dropdown } from "antd";
import {
  MessageOutlined,
  DashboardOutlined,
  CameraOutlined,
  BookOutlined,
  FileTextOutlined,
  LogoutOutlined,
  UserOutlined,
  RobotOutlined,
} from "@ant-design/icons";
import { useAuthStore } from "../../stores/authStore";

const { Header, Sider, Content } = Layout;
const { Text } = Typography;

const menuItems = [
  { key: "/chat", icon: <MessageOutlined />, label: "AI 助手" },
  { key: "/inspection", icon: <CameraOutlined />, label: "缺陷检测" },
  { key: "/dashboard", icon: <DashboardOutlined />, label: "数据仪表板" },
  { key: "/knowledge", icon: <BookOutlined />, label: "知识库" },
  { key: "/reports", icon: <FileTextOutlined />, label: "质检报告" },
];

export default function AppLayout() {
  const [collapsed, setCollapsed] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const { user, logout } = useAuthStore();

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  const userMenu = {
    items: [
      { key: "role", label: `角色: ${user?.role === "admin" ? "管理员" : user?.role === "inspector" ? "质检员" : user?.role || "未知"}`, disabled: true },
      { type: "divider" as const },
      { key: "logout", icon: <LogoutOutlined />, label: "退出登录", onClick: handleLogout },
    ],
  };

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Sider
        collapsible
        collapsed={collapsed}
        onCollapse={setCollapsed}
        theme="dark"
        width={220}
      >
        <div
          style={{
            height: 64,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            gap: 8,
            borderBottom: "1px solid rgba(255,255,255,0.1)",
          }}
        >
          <RobotOutlined style={{ fontSize: collapsed ? 20 : 24, color: "#1677ff" }} />
          {!collapsed && <Text style={{ color: "white", fontWeight: 600, fontSize: 16 }}>DefectGuard AI</Text>}
        </div>
        <Menu
          theme="dark"
          mode="inline"
          selectedKeys={[location.pathname]}
          items={menuItems}
          onClick={({ key }) => navigate(key)}
        />
      </Sider>
      <Layout>
        <Header
          style={{
            background: "#fff",
            padding: "0 24px",
            display: "flex",
            justifyContent: "flex-end",
            alignItems: "center",
            borderBottom: "1px solid #f0f0f0",
          }}
        >
          <Dropdown menu={userMenu} placement="bottomRight">
            <Button type="text" icon={<Avatar size="small" icon={<UserOutlined />} />}>
              {user?.full_name || user?.username || "用户"}
            </Button>
          </Dropdown>
        </Header>
        <Content style={{ margin: 0, background: "#fff", overflow: "auto" }}>
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  );
}
