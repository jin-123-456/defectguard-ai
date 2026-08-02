import { useEffect, useState } from "react";
import { Card, Col, Row, Statistic, Typography, Table, Tag, Spin, Empty } from "antd";
import {
  AlertOutlined, CheckCircleOutlined, FileTextOutlined, ThunderboltOutlined,
} from "@ant-design/icons";
import { useAuthStore } from "../stores/authStore";

const { Title } = Typography;

interface Overview {
  total_inspections: number;
  recent_inspections_7d: number;
  total_defects: number;
  defects_by_severity: Record<string, number>;
  total_reports: number;
}

interface TopDefect {
  defect_type: string;
  count: number;
  avg_confidence: number;
}

const TYPE_CN: Record<string, string> = {
  scratch: "划痕", crack: "裂纹", dent: "凹陷", discoloration: "色差",
  missing_component: "缺件", misalignment: "错位", burr: "毛刺",
  contamination: "污染", deformation: "变形", corrosion: "腐蚀",
};

export default function DashboardPage() {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [topDefects, setTopDefects] = useState<TopDefect[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const token = useAuthStore.getState().accessToken;
    Promise.all([
      fetch("/api/v1/dashboard/overview", { headers: { Authorization: `Bearer ${token}` } }),
      fetch("/api/v1/dashboard/top-defects?limit=8", { headers: { Authorization: `Bearer ${token}` } }),
    ])
      .then(async ([r1, r2]) => {
        if (r1.ok) setOverview(await r1.json());
        if (r2.ok) setTopDefects(await r2.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <div style={{ textAlign: "center", padding: 80 }}><Spin size="large" /></div>;

  return (
    <div style={{ padding: 24 }}>
      <Title level={4}>数据仪表板</Title>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} sm={12} lg={6}>
          <Card><Statistic title="检测总数" value={overview?.total_inspections || 0} prefix={<CheckCircleOutlined />} valueStyle={{ color: "#3f8600" }} /></Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card><Statistic title="发现缺陷" value={overview?.total_defects || 0} prefix={<AlertOutlined />} valueStyle={{ color: "#cf1322" }} /></Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card><Statistic title="生成报告" value={overview?.total_reports || 0} prefix={<FileTextOutlined />} valueStyle={{ color: "#1677ff" }} /></Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card><Statistic title="近7天检测" value={overview?.recent_inspections_7d || 0} prefix={<ThunderboltOutlined />} /></Card>
        </Col>
      </Row>

      <Row gutter={16} style={{ marginTop: 16 }}>
        <Col xs={24} lg={12}>
          <Card title="严重度分布">
            {overview?.defects_by_severity ? (
              <Row gutter={8}>
                <Col span={8}><Card size="small" style={{ background: "#fff1f0" }}><Statistic title="严重" value={overview.defects_by_severity.critical || 0} valueStyle={{ color: "#cf1322", fontSize: 28 }} /></Card></Col>
                <Col span={8}><Card size="small" style={{ background: "#fff7e6" }}><Statistic title="主要" value={overview.defects_by_severity.major || 0} valueStyle={{ color: "#d46b08", fontSize: 28 }} /></Card></Col>
                <Col span={8}><Card size="small" style={{ background: "#e6f7ff" }}><Statistic title="轻微" value={overview.defects_by_severity.minor || 0} valueStyle={{ color: "#1677ff", fontSize: 28 }} /></Card></Col>
              </Row>
            ) : <Empty description="暂无数据" />}
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card title="缺陷类型排行">
            {topDefects.length > 0 ? (
              <Table
                dataSource={topDefects.map((d, i) => ({ ...d, key: i }))}
                columns={[
                  { title: "类型", dataIndex: "defect_type", render: (t: string) => TYPE_CN[t] || t },
                  { title: "数量", dataIndex: "count" },
                  { title: "平均置信度", dataIndex: "avg_confidence", render: (c: number) => `${(c * 100).toFixed(1)}%` },
                ]}
                pagination={false} size="small"
              />
            ) : <Empty description="暂无检测数据" />}
          </Card>
        </Col>
      </Row>
    </div>
  );
}
