import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Form, Input, Button, Card, Typography, message, Space } from "antd";
import { UserOutlined, LockOutlined, RobotOutlined } from "@ant-design/icons";
import apiClient from "../api/client";
import { useAuthStore } from "../stores/authStore";

const { Title, Text } = Typography;

export default function LoginPage() {
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();
  const { setTokens, setUser } = useAuthStore();

  const onFinish = async (values: { username: string; password: string }) => {
    setLoading(true);
    try {
      const res = await apiClient.post("/auth/login", values);
      setTokens(res.data.access_token, res.data.refresh_token);

      const meRes = await apiClient.get("/auth/me", {
        headers: { Authorization: `Bearer ${res.data.access_token}` },
      });
      setUser(meRes.data);

      message.success("登录成功！");
      navigate("/chat");
    } catch {
      message.error("用户名或密码错误");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        justifyContent: "center",
        alignItems: "center",
        background: "linear-gradient(135deg, #667eea 0%, #764ba2 100%)",
      }}
    >
      <Card style={{ width: 400, borderRadius: 12 }}>
        <Space direction="vertical" size="middle" style={{ width: "100%", textAlign: "center" }}>
          <RobotOutlined style={{ fontSize: 48, color: "#1677ff" }} />
          <Title level={3} style={{ margin: 0 }}>
            DefectGuard AI
          </Title>
          <Text type="secondary">智能工业视觉检测Agent平台</Text>
        </Space>

        <Form name="login" onFinish={onFinish} layout="vertical" style={{ marginTop: 24 }}>
          <Form.Item
            name="username"
            rules={[{ required: true, message: "请输入用户名" }]}
          >
            <Input prefix={<UserOutlined />} placeholder="用户名" size="large" />
          </Form.Item>
          <Form.Item
            name="password"
            rules={[{ required: true, message: "请输入密码" }]}
          >
            <Input.Password prefix={<LockOutlined />} placeholder="密码" size="large" />
          </Form.Item>
          <Form.Item>
            <Button type="primary" htmlType="submit" loading={loading} block size="large">
              登 录
            </Button>
          </Form.Item>
        </Form>

        <Text type="secondary" style={{ display: "block", textAlign: "center", fontSize: 12 }}>
          演示账户: admin / admin123
        </Text>
      </Card>
    </div>
  );
}
