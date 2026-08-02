import { useState, useCallback, useRef, useEffect } from "react";
import { useAuthStore } from "../stores/authStore";
import { useChatStore } from "../stores/chatStore";

export interface ToolCall {
  agent: string;
  tool_name: string;
  tool_input: Record<string, unknown>;
  result?: string;
  duration_ms?: number;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "system" | "tool";
  content: string;
  tool_calls?: ToolCall[];
  isStreaming?: boolean;
}

export function useChat() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [currentAgent, setCurrentAgent] = useState<string>("");
  const [conversationId, setConversationId] = useState<string | null>(
    useChatStore.getState().activeConversationId
  );
  const [conversations, setConversations] = useState<Array<{uuid:string;title:string;message_count:number}>>([]);
  const abortRef = useRef<AbortController | null>(null);
  const [historyLoaded, setHistoryLoaded] = useState(false);

  // Load conversation history from backend on mount
  const loadHistory = useCallback(async () => {
    const token = useAuthStore.getState().accessToken;
    if (!token) return;
    try {
      const res = await fetch("/api/v1/chat/conversations", {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) {
        const data = await res.json();
        setConversations(data.items || []);
      }
    } catch {}
  }, []);

  // Load messages for a specific conversation
  const loadConversation = useCallback(async (convId: string) => {
    const token = useAuthStore.getState().accessToken;
    if (!token) return;
    try {
      const res = await fetch(`/api/v1/chat/conversations/${convId}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) {
        const data = await res.json();
        const msgs: ChatMessage[] = (data.messages || []).map((m: any) => ({
          id: m.id,
          role: m.role,
          content: m.content,
          tool_calls: m.tool_calls || undefined,
        }));
        setMessages(msgs);
        setConversationId(convId);
        useChatStore.getState().setActiveConversation(convId);
      }
    } catch {}
    setHistoryLoaded(true);
  }, []);

  // On mount: load conversation list + restore active conversation
  useEffect(() => {
    loadHistory();
    const savedId = useChatStore.getState().activeConversationId;
    if (savedId) {
      loadConversation(savedId);
    } else {
      setHistoryLoaded(true);
    }
  }, []);

  const sendMessage = useCallback(
    async (content: string, imageKeys?: string[]) => {
      const token = useAuthStore.getState().accessToken;
      if (!token) return;

      // Add user message
      const userMsg: ChatMessage = {
        id: crypto.randomUUID(),
        role: "user",
        content,
      };
      setMessages((prev) => [...prev, userMsg]);

      // Create assistant placeholder
      const assistantId = crypto.randomUUID();
      const assistantMsg: ChatMessage = {
        id: assistantId,
        role: "assistant",
        content: "",
        isStreaming: true,
      };
      setMessages((prev) => [...prev, assistantMsg]);

      setIsStreaming(true);

      // Prepare SSE request
      const controller = new AbortController();
      abortRef.current = controller;

      try {
        const response = await fetch("/api/v1/chat/stream", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({
            content,
            conversation_id: conversationId,
            image_keys: imageKeys,
          }),
          signal: controller.signal,
        });

        if (!response.ok) throw new Error(`HTTP ${response.status}`);

        // Parse SSE stream
        const reader = response.body?.getReader();
        if (!reader) throw new Error("No response body");

        const decoder = new TextDecoder();
        let buffer = "";

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop() || "";

          let currentEvent = "";
          for (const line of lines) {
            if (line.startsWith("event: ")) {
              currentEvent = line.slice(7).trim();
              continue;
            }
            if (line.startsWith("data: ")) {
              try {
                const data = JSON.parse(line.slice(6));
                const eventType = currentEvent || data.type || "";

                setMessages((prev) =>
                  prev.map((msg) => {
                    if (msg.id !== assistantId) return msg;

                    switch (eventType) {
                      case "token":
                        return { ...msg, content: msg.content + (data.content || "") };

                      case "thinking":
                        setCurrentAgent("Thinking...");
                        return msg;

                      case "agent_start":
                        setCurrentAgent(data.agent || "");
                        return msg;

                      case "tool_call":
                        return {
                          ...msg,
                          tool_calls: [
                            ...(msg.tool_calls || []),
                            {
                              agent: data.agent || "",
                              tool_name: data.tool_name || "",
                              tool_input: data.tool_input || {},
                            },
                          ],
                        };

                      case "tool_result": {
                        const updatedCalls = [...(msg.tool_calls || [])];
                        const idx = updatedCalls.length - 1;
                        if (idx >= 0 && updatedCalls[idx]) {
                          updatedCalls[idx] = {
                            ...updatedCalls[idx],
                            result: data.result || data.content || "",
                            duration_ms: data.duration_ms,
                          };
                        }
                        return { ...msg, tool_calls: updatedCalls };
                      }

                      case "agent_done":
                        setCurrentAgent("");
                        return msg;

                      case "done":
                        setConversationId(data.conversation_id);
                        useChatStore.getState().setActiveConversation(data.conversation_id);
                        loadHistory();
                        return { ...msg, isStreaming: false };

                      case "error":
                        return {
                          ...msg,
                          content: msg.content + `\n⚠️ Error: ${data.message || "Unknown error"}`,
                          isStreaming: false,
                        };

                      default:
                        return msg;
                    }
                  })
                );
              } catch {
                // Skip invalid JSON lines
              }
            }
          }
        }
      } catch (error: unknown) {
        if (error instanceof Error && error.name === "AbortError") return;

        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === assistantId
              ? { ...msg, content: msg.content || `Error: ${String(error)}`, isStreaming: false }
              : msg
          )
        );
      } finally {
        setIsStreaming(false);
        setCurrentAgent("");
      }
    },
    [conversationId]
  );

  const stopStreaming = useCallback(() => {
    abortRef.current?.abort();
  }, []);

  const clearMessages = useCallback(() => {
    setMessages([]);
    setConversationId(null);
  }, []);

  return {
    messages,
    isStreaming,
    currentAgent,
    conversationId,
    conversations,
    sendMessage,
    stopStreaming,
    clearMessages,
    loadConversation,
    loadHistory,
  };
}
