import { useState, useRef, useEffect } from "react";
import {
  Input,
  Button,
  Card,
  Space,
  Typography,
  Tag,
  Upload,
  message,
  Empty,
  Spin,
} from "antd";
import {
  SendOutlined,
  CameraOutlined,
  StopOutlined,
  ClearOutlined,
  RobotOutlined,
  UserOutlined,
  ToolOutlined,
} from "@ant-design/icons";
import { useChat, ChatMessage, ToolCall } from "../hooks/useChat";
import { useAuthStore } from "../stores/authStore";
import { useChatStore } from "../stores/chatStore";

const { Text, Paragraph } = Typography;
const { TextArea } = Input;

/** Render text content with clickable URLs */
function renderContent(text: string) {
  // Match URLs: http/https, plus /api/ paths (relative report download links)
  const urlRegex = /(https?:\/\/[^\s<>"]+?\.\w{2,}[^\s<>"]*)|(\/api\/v1\/reports\/[a-f0-9-]+\/download)/gi;
  const parts: Array<{ text: string; url?: string }> = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;

  while ((match = urlRegex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push({ text: text.slice(lastIndex, match.index) });
    }
    parts.push({ text: match[0], url: match[0] });
    lastIndex = match.index + match[0].length;
  }
  if (lastIndex < text.length) {
    parts.push({ text: text.slice(lastIndex) });
  }

  if (parts.length === 0) return text;

  return (
    <>
      {parts.map((p, i) =>
        p.url ? (
          <a
            key={i}
            href={p.url}
            target={p.url.startsWith("http") ? "_blank" : undefined}
            rel="noopener noreferrer"
            style={{ color: "#1677ff", textDecoration: "underline", wordBreak: "break-all" }}
            onClick={(e) => {
              if (!p.url!.startsWith("http")) {
                e.preventDefault();
                const token = useAuthStore.getState().accessToken;
                if (!token) return;
                fetch(p.url!, { headers: { Authorization: `Bearer ${token}` } })
                  .then(async (res) => {
                    if (!res.ok) throw new Error("Download failed");
                    const blob = await res.blob();
                    const url = URL.createObjectURL(blob);
                    const a = document.createElement("a");
                    a.href = url;
                    a.download = `report-${Date.now()}.pdf`;
                    a.click();
                    URL.revokeObjectURL(url);
                  })
                  .catch(() => message.error("下载失败"));
              }
            }}
          >
            {p.text}
          </a>
        ) : (
          <span key={i}>{p.text}</span>
        )
      )}
    </>
  );
}

function MessageBubble({ msg }: { msg: ChatMessage }) {
  const isUser = msg.role === "user";

  return (
    <div
      style={{
        display: "flex",
        justifyContent: isUser ? "flex-end" : "flex-start",
        marginBottom: 16,
      }}
    >
      <div style={{ maxWidth: "75%", display: "flex", gap: 8 }}>
        {!isUser && (
          <RobotOutlined
            style={{ fontSize: 24, color: "#1677ff", marginTop: 4 }}
          />
        )}
        <div>
          <Card
            size="small"
            style={{
              background: isUser ? "#e6f4ff" : "#fafafa",
              borderRadius: 12,
              border: isUser ? "1px solid #91caff" : "1px solid #f0f0f0",
            }}
          >
            {msg.isStreaming && !msg.content ? (
              <Text type="secondary">
                <Spin size="small" /> 思考中...
              </Text>
            ) : (
              <Paragraph
                style={{ margin: 0, whiteSpace: "pre-wrap" }}
              >
                {renderContent(msg.content)}
                {msg.isStreaming && <Text type="secondary"> ▌</Text>}
              </Paragraph>
            )}

            {/* 工具调用展示 */}
            {msg.tool_calls && msg.tool_calls.length > 0 && (
              <div style={{ marginTop: 8 }}>
                {msg.tool_calls.map((tc, i) => (
                  <ToolCallCard key={i} toolCall={tc} />
                ))}
              </div>
            )}
          </Card>
        </div>
        {isUser && (
          <UserOutlined
            style={{ fontSize: 24, color: "#666", marginTop: 4 }}
          />
        )}
      </div>
    </div>
  );
}

function ToolCallCard({ toolCall }: { toolCall: ToolCall }) {
  return (
    <Card
      size="small"
      style={{
        background: "#fffbe6",
        border: "1px solid #ffe58f",
        borderRadius: 8,
        marginTop: 4,
      }}
    >
      <Space direction="vertical" size={4}>
        <Space>
          <ToolOutlined />
          <Text strong style={{ fontSize: 12 }}>
            {toolCall.agent && `${toolCall.agent}: `}
            {toolCall.tool_name}
          </Text>
          {toolCall.result ? (
            <Tag color="success" style={{ fontSize: 10 }}>完成</Tag>
          ) : (
            <Tag color="processing" style={{ fontSize: 10 }}>执行中...</Tag>
          )}
        </Space>
        {toolCall.result && (
          <Text type="secondary" style={{ fontSize: 11 }}>
            {toolCall.result.length > 200
              ? toolCall.result.slice(0, 200) + "..."
              : toolCall.result}
          </Text>
        )}
        {toolCall.duration_ms && (
          <Text type="secondary" style={{ fontSize: 10 }}>
            {toolCall.duration_ms}ms
          </Text>
        )}
      </Space>
    </Card>
  );
}

export default function ChatPage() {
  const {
    messages,
    isStreaming,
    currentAgent,
    conversationId,
    conversations,
    sendMessage,
    stopStreaming,
    clearMessages,
    loadConversation,
  } = useChat();

  const [input, setInput] = useState("");
  const [uploadedImages, setUploadedImages] = useState<string[]>([]);
  const [showHistory, setShowHistory] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleSend = async () => {
    if (!input.trim() && uploadedImages.length === 0) return;
    await sendMessage(
      input.trim() || "请分析这张图片的缺陷",
      uploadedImages.length > 0 ? uploadedImages : undefined
    );
    setInput("");
    setUploadedImages([]);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const [uploading, setUploading] = useState(false);

  const handleUpload = async (file: File) => {
    setUploading(true);
    try {
      const token = useAuthStore.getState().accessToken;
      const formData = new FormData();
      formData.append("file", file);

      const response = await fetch("/api/v1/inspections/upload", {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: formData,
      });

      if (!response.ok) {
        const err = await response.json();
        message.error(`上传失败: ${err.detail || "未知错误"}`);
        return false;
      }

      const data = await response.json();
      setUploadedImages((prev) => [...prev, data.object_key]);
      message.success(`图片 "${file.name}" 已上传`);
    } catch {
      message.error("上传失败，请重试");
    } finally {
      setUploading(false);
    }
    return false;
  };

  return (
    <div style={{ height: "calc(100vh - 64px)", display: "flex", flexDirection: "column" }}>
      {/* 顶部标题栏 */}
      <div
        style={{
          padding: "12px 24px",
          borderBottom: "1px solid #f0f0f0",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
        }}
      >
        <Space>
          <RobotOutlined style={{ fontSize: 20, color: "#1677ff" }} />
          <Text strong>AI 质检助手</Text>
          {currentAgent && <Tag color="processing">{currentAgent}</Tag>}
        </Space>
        <Button
          icon={<ClearOutlined />}
          onClick={() => {
            clearMessages();
            useChatStore().setActiveConversation(null);
          }}
          disabled={isStreaming}
        >
          新对话
        </Button>
        {conversations.length > 0 && (
          <Button onClick={() => setShowHistory(!showHistory)} size="small">
            {showHistory ? "收起" : `历史 (${conversations.length})`}
          </Button>
        )}
      </div>

      {/* 历史对话 */}
      {showHistory && conversations.length > 0 && (
        <div style={{ padding: "8px 24px", background: "#fafafa", borderBottom: "1px solid #f0f0f0", maxHeight: 200, overflow: "auto" }}>
          {conversations.map((c) => (
            <div key={c.uuid} onClick={() => { loadConversation(c.uuid); setShowHistory(false); }}
              style={{ padding: "6px 12px", cursor: "pointer", borderRadius: 6,
                background: c.uuid === conversationId ? "#e6f4ff" : "transparent",
                marginBottom: 4, display: "flex", justifyContent: "space-between" }}>
              <Text style={{ fontSize: 13 }}>{c.title || "未命名对话"}</Text>
              <Text type="secondary" style={{ fontSize: 11 }}>{c.message_count} 条消息</Text>
            </div>
          ))}
        </div>
      )}

      {/* 消息列表 */}
      <div
        style={{
          flex: 1,
          overflow: "auto",
          padding: "16px 24px",
          background: "#f5f5f5",
        }}
      >
        {messages.length === 0 ? (
          <div
            style={{
              display: "flex",
              justifyContent: "center",
              alignItems: "center",
              height: "100%",
            }}
          >
            <Empty
              description={
                <Space direction="vertical" size={8}>
                  <Text>开始与 DefectGuard AI 对话</Text>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    试试输入: "检测这张图片的缺陷" |
                    "IPC-A-610 对划痕的标准是什么？" |
                    "生成质检报告"
                  </Text>
                </Space>
              }
            />
          </div>
        ) : (
          messages.map((msg) => <MessageBubble key={msg.id} msg={msg} />)
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* 底部输入区 */}
      <div
        style={{
          padding: "12px 24px",
          borderTop: "1px solid #f0f0f0",
          background: "#fff",
        }}
      >
        {uploadedImages.length > 0 && (
          <div style={{ marginBottom: 8 }}>
            {uploadedImages.map((key, i) => (
              <Tag
                key={i}
                closable
                onClose={() =>
                  setUploadedImages((prev) => prev.filter((_, j) => j !== i))
                }
              >
                图片 {key.split("/").pop()?.slice(0, 20) || key.slice(0, 20)}
              </Tag>
            ))}
          </div>
        )}
        <Space.Compact style={{ width: "100%" }}>
          <Upload
            beforeUpload={handleUpload}
            showUploadList={false}
            accept="image/*"
          >
            <Button icon={<CameraOutlined />} disabled={isStreaming}>
              上传图片
            </Button>
          </Upload>
          <TextArea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="描述缺陷情况，或询问质量标准..."
            autoSize={{ minRows: 1, maxRows: 4 }}
            disabled={isStreaming}
            style={{ flex: 1 }}
          />
          {isStreaming ? (
            <Button
              danger
              icon={<StopOutlined />}
              onClick={stopStreaming}
            >
              停止
            </Button>
          ) : (
            <Button
              type="primary"
              icon={<SendOutlined />}
              onClick={handleSend}
            >
              发送
            </Button>
          )}
        </Space.Compact>
      </div>
    </div>
  );
}
