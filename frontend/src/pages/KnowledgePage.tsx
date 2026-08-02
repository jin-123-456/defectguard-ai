import { useEffect, useState } from "react";
import { Card, Typography, Upload, Button, Table, Tag, Space, Input, message, Spin, Empty } from "antd";
import { UploadOutlined, SearchOutlined, BookOutlined, ReloadOutlined, DeleteOutlined } from "@ant-design/icons";
import { useAuthStore } from "../stores/authStore";

const { Title, Text } = Typography;

interface DocItem {
  id: number;
  uuid: string;
  title: string;
  category?: string;
  file_type: string;
  status: string;
  chunk_count: number;
  file_size: number;
  updated_at?: string;
}

export default function KnowledgePage() {
  const [docs, setDocs] = useState<DocItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [searching, setSearching] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<Array<{ content: string; metadata: any; score: number }>>([]);

  const token = useAuthStore.getState().accessToken;

  const fetchDocs = async () => {
    setLoading(true);
    try {
      const res = await fetch("/api/v1/knowledge/documents", {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) setDocs((await res.json()).items || []);
    } catch { message.error("获取文档列表失败"); }
    finally { setLoading(false); }
  };

  useEffect(() => { fetchDocs(); }, []);

  const handleUpload = async (file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("title", file.name);
    try {
      const res = await fetch("/api/v1/knowledge/upload", {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: formData,
      });
      if (res.ok) { message.success(`"${file.name}" 上传成功`); fetchDocs(); }
      else { message.error("上传失败"); }
    } catch { message.error("上传失败"); }
    return false;
  };

  const handleSearch = async () => {
    if (!searchQuery.trim()) return;
    setSearching(true);
    try {
      const res = await fetch(`/api/v1/knowledge/search?query=${encodeURIComponent(searchQuery)}&top_k=5`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) setSearchResults((await res.json()).results || []);
    } catch { message.error("搜索失败"); }
    finally { setSearching(false); }
  };

  const handleDelete = async (id: number) => {
    try {
      const res = await fetch(`/api/v1/knowledge/documents/${id}`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) { message.success("已删除"); fetchDocs(); }
    } catch { message.error("删除失败"); }
  };

  return (
    <div style={{ padding: 24 }}>
      <Title level={4}>知识库</Title>

      <Card style={{ marginTop: 16 }}>
        <Space style={{ width: "100%", justifyContent: "space-between", marginBottom: 16 }}>
          <Space>
            <Upload accept=".pdf,.md,.txt" beforeUpload={handleUpload} showUploadList={false}>
              <Button icon={<UploadOutlined />} type="primary">上传文档</Button>
            </Upload>
            <Button icon={<ReloadOutlined />} onClick={fetchDocs}>刷新</Button>
          </Space>
          <Space.Compact>
            <Input
              placeholder="搜索知识库..."
              prefix={<SearchOutlined />}
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              onPressEnter={handleSearch}
              style={{ width: 260 }}
            />
            <Button onClick={handleSearch} loading={searching}>搜索</Button>
          </Space.Compact>
        </Space>

        {searchResults.length > 0 && (
          <Card title={`搜索结果 (${searchResults.length})`} size="small" style={{ marginBottom: 16, background: "#fafafa" }}>
            {searchResults.map((r, i) => (
              <div key={i} style={{ marginBottom: 8, padding: 8, background: "#fff", borderRadius: 6 }}>
                <Text strong>{r.metadata?.title || "未知文档"}</Text>
                <Tag style={{ marginLeft: 8 }}>相关度: {(r.score * 100).toFixed(0)}%</Tag>
                <Text type="secondary" style={{ display: "block", fontSize: 12 }}>{r.content?.slice(0, 200)}...</Text>
              </div>
            ))}
          </Card>
        )}

        {loading ? <div style={{ textAlign: "center", padding: 40 }}><Spin /></div>
          : docs.length === 0 ? <Empty description="暂无文档，请上传 PDF/Markdown/TXT 文件" />
            : (
              <Table
                dataSource={docs.map((d) => ({ ...d, key: d.id }))}
                columns={[
                  { title: "标题", dataIndex: "title", render: (t: string) => <><BookOutlined /> {t}</> },
                  { title: "分类", dataIndex: "category", render: (c: string) => c ? <Tag>{c}</Tag> : "-" },
                  { title: "格式", dataIndex: "file_type" },
                  {
                    title: "状态", dataIndex: "status",
                    render: (s: string) => <Tag color={s === "indexed" ? "green" : "orange"}>{s === "indexed" ? "已索引" : s}</Tag>,
                  },
                  { title: "分块", dataIndex: "chunk_count" },
                  { title: "大小", dataIndex: "file_size", render: (s: number) => `${(s / 1024).toFixed(1)} KB` },
                  {
                    title: "操作", key: "act",
                    render: (_: unknown, r: DocItem) => (
                      <Button icon={<DeleteOutlined />} size="small" danger onClick={() => handleDelete(r.id)} />
                    ),
                  },
                ]}
                pagination={{ pageSize: 10 }} size="small"
              />
            )}
      </Card>
    </div>
  );
}
