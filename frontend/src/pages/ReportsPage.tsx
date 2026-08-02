import { useEffect, useState } from "react";
import { Card, Typography, Button, Table, Tag, Space, message, Spin, Empty } from "antd";
import { FilePdfOutlined, FileExcelOutlined, DownloadOutlined, ReloadOutlined } from "@ant-design/icons";
import { useAuthStore } from "../stores/authStore";

const { Title, Text } = Typography;

interface ReportItem {
  uuid: string;
  title: string;
  report_type: string;
  format: string;
  status: string;
  file_size?: number;
  inspection_count: number;
  created_at: string;
}

const TYPE_LABELS: Record<string, string> = {
  single_defect: "单项分析", batch: "批次检测", shift_summary: "班次汇总",
};

export default function ReportsPage() {
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [downloading, setDownloading] = useState<string>("");

  const fetchReports = async () => {
    setLoading(true);
    try {
      const token = useAuthStore.getState().accessToken;
      const res = await fetch("/api/v1/reports/list", {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) {
        const data = await res.json();
        setReports(data.items || []);
      }
    } catch {
      message.error("获取报告列表失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchReports(); }, []);

  const handleDownload = async (uuid: string) => {
    setDownloading(uuid);
    try {
      const token = useAuthStore.getState().accessToken;
      const res = await fetch(`/api/v1/reports/${uuid}/download`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.redirected) {
        // Follow redirect and download as blob
        const blobRes = await fetch(res.url);
        const blob = await blobRes.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url; a.download = `report-${uuid.slice(0, 8)}.pdf`; a.click();
        URL.revokeObjectURL(url);
        message.success("下载完成");
      }
    } catch { message.error("下载失败"); }
    setTimeout(() => setDownloading(""), 2000);
  };

  return (
    <div style={{ padding: 24 }}>
      <Space style={{ width: "100%", justifyContent: "space-between" }}>
        <Title level={4} style={{ margin: 0 }}>质检报告</Title>
        <Button icon={<ReloadOutlined />} onClick={fetchReports} loading={loading}>
          刷新
        </Button>
      </Space>

      <Card style={{ marginTop: 16 }}>
        {loading ? (
          <div style={{ textAlign: "center", padding: 40 }}><Spin /></div>
        ) : reports.length === 0 ? (
          <Empty description="暂无报告，请先在检测后点击生成报告" />
        ) : (
          <Table
            dataSource={reports.map((r) => ({ ...r, key: r.uuid }))}
            columns={[
              { title: "报告标题", dataIndex: "title", key: "title" },
              {
                title: "类型", dataIndex: "report_type", key: "type",
                render: (t: string) => <Tag>{TYPE_LABELS[t] || t}</Tag>,
              },
              {
                title: "格式", dataIndex: "format", key: "fmt",
                render: (f: string) =>
                  f === "pdf" ? <Tag icon={<FilePdfOutlined />} color="red">PDF</Tag>
                    : <Tag icon={<FileExcelOutlined />} color="green">{f.toUpperCase()}</Tag>,
              },
              {
                title: "状态", dataIndex: "status", key: "status",
                render: (s: string) => (
                  <Tag color={s === "completed" ? "green" : "orange"}>
                    {s === "completed" ? "已完成" : s}
                  </Tag>
                ),
              },
              { title: "检测数", dataIndex: "inspection_count", key: "cnt" },
              {
                title: "大小", dataIndex: "file_size", key: "size",
                render: (s: number) => s ? `${(s / 1024).toFixed(1)} KB` : "-",
              },
              {
                title: "时间", dataIndex: "created_at", key: "time",
                render: (t: string) => t ? new Date(t).toLocaleString("zh-CN") : "-",
              },
              {
                title: "操作", key: "action",
                render: (_: unknown, r: ReportItem) => (
                  <Button
                    icon={<DownloadOutlined />}
                    size="small"
                    loading={downloading === r.uuid}
                    disabled={r.status !== "completed"}
                    onClick={() => handleDownload(r.uuid)}
                  >
                    下载
                  </Button>
                ),
              },
            ]}
            pagination={{ pageSize: 10 }}
            size="small"
          />
        )}
      </Card>
    </div>
  );
}
