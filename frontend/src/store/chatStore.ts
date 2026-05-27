import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { ChatSession, ChatMessage, BIResponse } from "@/types";

interface ChatStore {
  sessions: ChatSession[];
  activeSessionId: string | null;
  isLoading: boolean;
  createSession: () => string;
  deleteSession: (id: string) => void;
  setActiveSession: (id: string) => void;
  addMessage: (sessionId: string, message: ChatMessage) => void;
  setLoading: (loading: boolean) => void;
  toggleFavorite: (responseId: string) => void;
  getActiveSession: () => ChatSession | undefined;
}

export const useChatStore = create<ChatStore>()(
  persist(
    (set, get) => ({
      sessions: [],
      activeSessionId: null,
      isLoading: false,
      createSession: () => {
        const id = crypto.randomUUID();
        const session: ChatSession = {
          id,
          title: "New conversation",
          messages: [],
          created_at: new Date().toISOString(),
        };
        set((s) => ({
          sessions: [session, ...s.sessions],
          activeSessionId: id,
        }));
        return id;
      },
      deleteSession: (id) => set((s) => {
        const remaining = s.sessions.filter(session => session.id !== id);
        return {
          sessions: remaining,
          activeSessionId: (s.activeSessionId === id) ? (remaining.length > 0 ? remaining[0].id : null) : s.activeSessionId
        };
      }),
      setActiveSession: (id) => set({ activeSessionId: id }),
      addMessage: (sessionId, message) =>
        set((s) => ({
          sessions: s.sessions.map((session) => {
            if (session.id !== sessionId) return session;
            const messages = [...session.messages, message];
            const title =
              session.messages.length === 1 && message.role === "user"
                ? message.content.slice(0, 50)
                : session.title;
            return { ...session, messages, title };
          }),
        })),
      setLoading: (isLoading) => set({ isLoading }),
      toggleFavorite: (responseId) =>
        set((s) => ({
          sessions: s.sessions.map((session) => ({
            ...session,
            messages: session.messages.map((msg) => {
              if (msg.response?.id === responseId) {
                return {
                  ...msg,
                  response: { ...msg.response, is_favorite: !msg.response.is_favorite },
                };
              }
              return msg;
            }),
          })),
        })),
      getActiveSession: () => {
        const state = get();
        return state.sessions.find((s) => s.id === state.activeSessionId);
      },
    }),
    {
      name: "talking-bi-chat-storage",
      partialize: (state) => ({ sessions: state.sessions, activeSessionId: state.activeSessionId }),
    }
  )
);
