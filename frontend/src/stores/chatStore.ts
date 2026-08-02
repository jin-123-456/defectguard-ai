import { create } from "zustand";
import { persist } from "zustand/middleware";

interface ChatStore {
  activeConversationId: string | null;
  setActiveConversation: (id: string | null) => void;
}

export const useChatStore = create<ChatStore>()(
  persist(
    (set) => ({
      activeConversationId: null,
      setActiveConversation: (id) => set({ activeConversationId: id }),
    }),
    { name: "defectguard-chat" }
  )
);
