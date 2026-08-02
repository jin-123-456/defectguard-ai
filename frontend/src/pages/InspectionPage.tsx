import { useState } from "react";
import {
  Card, Upload, Button, Space, Typography, Table, Tag, Descriptions,
  Image, Spin, message, Progress, Row, Col,
} from "antd";
import {
  InboxOutlined, ThunderboltOutlined, DownloadOutlined,
  CheckCircleOutlined, CloseCircleOutlined, WarningOutlined,
} from "@ant-design/icons";
import type { UploadFile } from "antd";
import { useAuthStore } from "../stores/authStore";

const { Title, Text } = Typography;
const { Dragger } = Upload;

interface DefectItem {
  defect_type: string;
  severity: string;
  confidence: number;
  description?: string;
  bbox: { x: number; y: number; w: number; h: number };
  simulated?: boolean;
}

interface InspectResult {
  id: number;
  status: string;
  original_image_url: string;
  annotated_image_url?: string;
  total_defects: number;
  critical_count: number;
  major_count: number;
  minor_count: number;
  defects: DefectItem[];
  processing_time_ms?: number;
}

const SEV_COLORS: Record<string, string> = { critical: "red", major: "orange", minor: "blue" };
const SEV_LABELS: Record<string, string> = { critical: "严重", major: "主要", minor: "轻微" };
const TYPE_LABELS: Record<string, string> = {
  scratch: "划痕", crack: "裂纹", dent: "凹陷", discoloration: "色差",
  missing_component: "缺件", misalignment: "错位", burr: "毛刺",
  contamination: "污染", deformation: "变形", corrosion: "腐蚀",
};

export default function InspectionPage() {
  const [fileList, setFileList] = useState<UploadFile[]>([]);
  const [inspecting, setInspecting] = useState(false);
  const [result, setResult] = useState<InspectResult | null>(null);
  const [uploadedKey, setUploadedKey] = useState<string>("");
  const [previewUrl, setPreviewUrl] = useState<string>("");

  const handleUpload = async (file: File) => {
    const token = useAuthStore.getState().accessToken;
    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await fetch("/api/v1/inspections/upload", {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: formData,
      });
      if (!res.ok) throw new Error("Upload failed");
      const data = await res.json();
      setUploadedKey(data.object_key);
      setPreviewUrl(data.url);
      message.success(`"${file.name}" 上传成功`);
    } catch {
      message.error("上传失败");
    }
    return false;
  };

  const handleInspect = async () => {
    if (!uploadedKey) return;
    setInspecting(true);
    setResult(null);

    try {
      const token = useAuthStore.getState().accessToken;
      const res = await fetch(`/api/v1/inspections/detect?image_key=${encodeURIComponent(uploadedKey)}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ confidence_threshold: 0.3 }),
      });

      if (!res.ok) {
        const err = await res.json();
        message.error(err.detail || "检测失败");
        return;
      }

      const data: InspectResult = await res.json();
      setResult(data);
      if (data.total_defects > 0) {
        message.success(`检测完成！发现 ${data.total_defects} 个缺陷`);
      } else {
        message.info("未发现缺陷");
      }
    } catch {
      message.error("检测请求失败");
    } finally {
      setInspecting(false);
    }
  };

  return (
    <div style={{ padding: 24 }}>
      <Title level={4}>缺陷检测</Title>

      <Row gutter={16}>
        <Col xs={24} lg={12}>
          <Card title="上传图像" style={{ marginTop: 16 }}>
            <Dragger
              fileList={fileList}
              onChange={({ fileList: fl }) => setFileList(fl)}
              beforeUpload={handleUpload}
              accept="image/*"
              maxCount={1}
            >
              <p className="ant-upload-drag-icon"><InboxOutlined /></p>
              <p>点击或拖拽产品图片到此区域</p>
              <p style={{ color: "#999", fontSize: 12 }}>支持 JPG、PNG，最大 50MB</p>
            </Dragger>

            <Button
              type="primary"
              icon={<ThunderboltOutlined />}
              onClick={handleInspect}
              loading={inspecting}
              disabled={!uploadedKey}
              size="large"
              block
              style={{ marginTop: 16 }}
            >
              {inspecting ? "正在检测..." : "开始检测"}
            </Button>

            {previewUrl && (
              <div style={{ marginTop: 16 }}>
                <Text strong>原图预览：</Text>
                <Image src={previewUrl} style={{ maxWidth: "100%", maxHeight: 300 }} />
              </div>
            )}
          </Card>
        </Col>

        <Col xs={24} lg={12}>
          {result && (
            <Card title="检测结果" style={{ marginTop: 16 }}>
              <Descriptions bordered size="small" column={2}>
                <Descriptions.Item label="缺陷总数">
                  <Text strong style={{ fontSize: 18 }}>{result.total_defects}</Text>
                </Descriptions.Item>
                <Descriptions.Item label="处理耗时">{result.processing_time_ms}ms</Descriptions.Item>
                <Descriptions.Item label="严重">
                  <Tag color="red">{result.critical_count}</Tag>
                </Descriptions.Item>
                <Descriptions.Item label="主要">
                  <Tag color="orange">{result.major_count}</Tag>
                </Descriptions.Item>
                <Descriptions.Item label="轻微">
                  <Tag color="blue">{result.minor_count}</Tag>
                </Descriptions.Item>
              </Descriptions>

              {result.annotated_image_url && (
                <div style={{ marginTop: 16 }}>
                  <Text strong>标注图像（带检测框）：</Text>
                  <Image
                    src={result.annotated_image_url}
                    style={{ width: "100%", maxHeight: 350, objectFit: "contain" }}
                    fallback="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
                  />
                </div>
              )}
            </Card>
          )}
        </Col>
      </Row>

      {result && result.defects.length > 0 && (
        <Card title="缺陷明细" style={{ marginTop: 16 }}>
          <Table
            dataSource={result.defects.map((d, i) => ({ ...d, key: i }))}
            columns={[
              {
                title: "缺陷类型", dataIndex: "defect_type", key: "type",
                render: (t: string) => TYPE_LABELS[t] || t,
              },
              {
                title: "严重程度", dataIndex: "severity", key: "sev",
                render: (s: string) => <Tag color={SEV_COLORS[s] || "default"}>{SEV_LABELS[s] || s}</Tag>,
              },
              {
                title: "置信度", dataIndex: "confidence", key: "conf",
                render: (c: number) => (
                  <Progress percent={Math.round(c * 100)} size="small"
                    strokeColor={c > 0.8 ? "#52c41a" : c > 0.6 ? "#faad14" : "#ff4d4f"}
                    format={(p) => `${p}%`} style={{ minWidth: 100 }} />
                ),
              },
              { title: "描述", dataIndex: "description", key: "desc", ellipsis: true },
              {
                title: "检测方法", dataIndex: "method", key: "method",
                render: (m: string) => m
                  ? <Tag color="blue">{m}</Tag>
                  : <Tag color="green">YOLO</Tag>,
              },
            ]}
            pagination={false}
            size="small"
          />
        </Card>
      )}
    </div>
  );
}
