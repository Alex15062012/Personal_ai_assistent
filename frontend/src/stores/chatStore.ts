// Chat store using Zustand

import { create } from 'zustand'
import type { Conversation, Message, UploadedFile } from '@/types'
import * as api from '@/utils/api'

interface ChatState {
  // State
  conversations: Conversation[]
  currentConversation: Conversation | null
  messages: Message[]
  isGenerating: boolean
  currentStreamingContent: string
  selectedFiles: UploadedFile[]
  isLoading: boolean
  composerError: string | null

  // Actions
  loadConversations: () => Promise<void>
  createConversation: (title?: string) => Promise<Conversation | null>
  selectConversation: (id: number) => Promise<void>
  deleteConversation: (id: number) => Promise<void>
  renameConversation: (id: number, title: string) => Promise<void>
  addMessage: (message: Message) => void
  startAssistantMessage: () => void
  updateStreamingMessage: (content: string) => void
  finishStreaming: () => void
  setGenerating: (generating: boolean) => void
  setSelectedFiles: (files: UploadedFile[]) => void
  addSelectedFile: (file: UploadedFile) => void
  removeSelectedFile: (id: string) => void
  setLoading: (loading: boolean) => void
}

export const useChatStore = create<ChatState>((set, get) => ({
  // Initial state
  conversations: [],
  currentConversation: null,
  messages: [],
  isGenerating: false,
  currentStreamingContent: '',
  selectedFiles: [],
  isLoading: false,
  composerError: null,

  loadConversations: async () => {
    try {
      const conversations = await api.getConversations()
      set({ conversations })
    } catch (error) {
      console.error('Failed to load conversations:', error)
    }
  },

  createConversation: async (title?: string) => {
    try {
      const conversation = await api.createConversation({ title: title || 'Новый диалог' })
      set((state) => ({
        conversations: [conversation, ...state.conversations],
        currentConversation: conversation,
        messages: [],
        selectedFiles: [],
        composerError: null,
      }))
      return conversation
    } catch (error) {
      const detail = error instanceof Error ? error.message : 'Не удалось создать диалог'
      set({ composerError: detail.slice(0, 300) })
      console.error('Failed to create conversation:', error)
      return null
    }
  },

  selectConversation: async (id: number) => {
    try {
      set({ isLoading: true, selectedFiles: [] })
      const [conversation, messages] = await Promise.all([
        api.getConversation(id),
        api.getMessageHistory(id),
      ])
      set({
        currentConversation: conversation,
        messages,
        currentStreamingContent: '',
        isLoading: false,
      })
    } catch (error) {
      console.error('Failed to load conversation:', error)
      set({ isLoading: false })
    }
  },

  deleteConversation: async (id: number) => {
    try {
      await api.deleteConversation(id)
      set((state) => ({
        conversations: state.conversations.filter((c) => c.id !== id),
        currentConversation: state.currentConversation?.id === id ? null : state.currentConversation,
        messages: state.currentConversation?.id === id ? [] : state.messages,
      }))
    } catch (error) {
      console.error('Failed to delete conversation:', error)
    }
  },

  renameConversation: async (id: number, title: string) => {
    try {
      const updated = await api.updateConversation(id, { title })
      set((state) => ({
        conversations: state.conversations.map((c) =>
          c.id === id ? { ...c, title } : c,
        ),
        currentConversation:
          state.currentConversation?.id === id ? { ...state.currentConversation, title } : state.currentConversation,
      }))
    } catch (error) {
      console.error('Failed to rename conversation:', error)
    }
  },

  addMessage: (message: Message) => {
    set((state) => ({
      messages: [...state.messages, message],
    }))
  },

  // Placeholder assistant bubble shown immediately, so the user sees a reaction
  // while the model is still generating (filled in by updateStreamingMessage).
  startAssistantMessage: () => {
    set((state) => ({
      messages: [
        ...state.messages,
        {
          id: Date.now(),
          conversation_id: state.currentConversation?.id ?? 0,
          role: 'assistant' as const,
          content: '',
          created_at: new Date().toISOString(),
        },
      ],
    }))
  },

  updateStreamingMessage: (content: string) => {
    set((state) => {
      const lastMsg = state.messages[state.messages.length - 1]
      if (lastMsg?.role === 'assistant') {
        return {
          messages: [
            ...state.messages.slice(0, -1),
            { ...lastMsg, content: lastMsg.content ? lastMsg.content + content : content },
          ],
        }
      }
      return { currentStreamingContent: state.currentStreamingContent + content }
    })
  },

  finishStreaming: () => {
    set({
      isGenerating: false,
      currentStreamingContent: '',
    })
  },

  setGenerating: (generating: boolean) => {
    set({ isGenerating: generating })
  },

  setSelectedFiles: (files: UploadedFile[]) => {
    set({ selectedFiles: files })
  },

  addSelectedFile: (file: UploadedFile) => {
    set((state) => ({
      selectedFiles: [...state.selectedFiles, file],
    }))
  },

  removeSelectedFile: (id: string) => {
    set((state) => ({
      selectedFiles: state.selectedFiles.filter((f) => f.id !== id),
    }))
  },

  setLoading: (loading: boolean) => {
    set({ isLoading: loading })
  },
}))
