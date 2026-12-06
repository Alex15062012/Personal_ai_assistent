// Chat store using Zustand

import { create } from 'zustand'
import type { Conversation, Message, UploadedFile } from '@/types'
import * as api from '@/utils/api'

const LAST_CONVERSATION_KEY = 'ai-assistant-last-conversation'

function rememberConversationId(id: number | null): void {
  if (typeof localStorage === 'undefined') return
  if (id == null) localStorage.removeItem(LAST_CONVERSATION_KEY)
  else localStorage.setItem(LAST_CONVERSATION_KEY, String(id))
}

function readRememberedConversationId(): number | null {
  if (typeof localStorage === 'undefined') return null
  const raw = localStorage.getItem(LAST_CONVERSATION_KEY)
  if (!raw) return null
  const id = Number(raw)
  return Number.isFinite(id) ? id : null
}

export function makeConversationTitle(content: string, maxLen = 60): string {
  const text = content.trim().replace(/\s+/g, ' ')
  if (!text) return 'Новый диалог'
  if (text.length <= maxLen) return text
  return `${text.slice(0, maxLen - 1).trimEnd()}…`
}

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
  branchSuggested: boolean
  /** Bumped to ask InputArea to focus the composer (e.g. after «Новый чат»). */
  composerFocusNonce: number
  streamAbort: AbortController | null

  // Actions
  loadConversations: () => Promise<void>
  restoreLastConversation: () => Promise<void>
  createConversation: (title?: string) => Promise<Conversation | null>
  branchCurrentConversation: (title?: string) => Promise<Conversation | null>
  selectConversation: (id: number) => Promise<void>
  deleteConversation: (id: number) => Promise<void>
  renameConversation: (id: number, title: string) => Promise<void>
  setBranchSuggested: (value: boolean) => void
  clearSessionState: () => void
  setStreamAbort: (controller: AbortController | null) => void
  requestComposerFocus: () => void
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

const DEFAULT_DRAFT_TITLES = new Set(['Новый диалог', 'Новый чат', ''])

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
  branchSuggested: false,
  composerFocusNonce: 0,
  streamAbort: null,

  loadConversations: async () => {
    try {
      const conversations = await api.getConversations()
      set((state) => {
        const current = state.currentConversation
        const refreshedCurrent = current
          ? conversations.find((c) => c.id === current.id) ?? current
          : null
        return {
          conversations,
          currentConversation: refreshedCurrent
          ? { ...refreshedCurrent }
          : state.currentConversation,
        branchSuggested: refreshedCurrent?.branch_suggested
          ?? (typeof refreshedCurrent?.message_count === 'number'
            ? refreshedCurrent.message_count >= 30
            : state.branchSuggested),
        }
      })
    } catch (error) {
      console.error('Failed to load conversations:', error)
    }
  },

  restoreLastConversation: async () => {
    const { conversations, currentConversation } = get()
    if (currentConversation) return
    const remembered = readRememberedConversationId()
    const targetId =
      remembered != null && conversations.some((c) => c.id === remembered)
        ? remembered
        : conversations[0]?.id
    if (targetId == null) return
    // Bail if the user already opened/created a chat while we were deciding.
    if (get().currentConversation) return
    await get().selectConversation(targetId)
  },

  createConversation: async (title?: string) => {
    const state = get()
    // Reuse an empty draft so «Новый чат» is not a no-op on mobile (same empty screen).
    if (
      !title
      && state.currentConversation
      && state.messages.length === 0
      && DEFAULT_DRAFT_TITLES.has((state.currentConversation.title || '').trim())
    ) {
      set((s) => ({
        composerError: null,
        selectedFiles: [],
        composerFocusNonce: s.composerFocusNonce + 1,
      }))
      return state.currentConversation
    }

    try {
      const conversation = await api.createConversation({ title: title || 'Новый диалог' })
      rememberConversationId(conversation.id)
      set((prev) => ({
        conversations: [conversation, ...prev.conversations],
        currentConversation: conversation,
        messages: [],
        selectedFiles: [],
        composerError: null,
        branchSuggested: false,
        composerFocusNonce: prev.composerFocusNonce + 1,
      }))
      return conversation
    } catch (error) {
      const detail = error instanceof Error ? error.message : 'Не удалось создать диалог'
      set({ composerError: detail.slice(0, 300) })
      console.error('Failed to create conversation:', error)
      return null
    }
  },

  branchCurrentConversation: async (title?: string) => {
    const current = get().currentConversation
    if (!current) return null
    try {
      const branch = await api.branchConversation(current.id, title || current.title)
      rememberConversationId(branch.id)
      const messages = await api.getMessageHistory(branch.id)
      set((state) => ({
        conversations: [branch, ...state.conversations.filter((c) => c.id !== branch.id)],
        currentConversation: branch,
        messages,
        selectedFiles: [],
        composerError: null,
        branchSuggested: Boolean(branch.branch_suggested),
        currentStreamingContent: '',
      }))
      return branch
    } catch (error) {
      const detail = error instanceof Error ? error.message : 'Не удалось создать ветку'
      set({ composerError: detail.slice(0, 300) })
      console.error('Failed to branch conversation:', error)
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
      rememberConversationId(conversation.id)
      set({
        currentConversation: conversation,
        messages,
        currentStreamingContent: '',
        isLoading: false,
        branchSuggested: Boolean(
          conversation.branch_suggested
          ?? (typeof conversation.message_count === 'number' && conversation.message_count >= 30)
          ?? messages.length >= 30,
        ),
      })
    } catch (error) {
      console.error('Failed to load conversation:', error)
      set({ isLoading: false })
    }
  },

  deleteConversation: async (id: number) => {
    try {
      await api.deleteConversation(id)
      const state = get()
      const remaining = state.conversations.filter((c) => c.id !== id)
      const deletingCurrent = state.currentConversation?.id === id
      if (deletingCurrent) {
        rememberConversationId(remaining[0]?.id ?? null)
        set({
          conversations: remaining,
          currentConversation: null,
          messages: [],
        })
        if (remaining[0]) {
          await get().selectConversation(remaining[0].id)
        }
        return
      }
      set({ conversations: remaining })
    } catch (error) {
      console.error('Failed to delete conversation:', error)
    }
  },

  renameConversation: async (id: number, title: string) => {
    try {
      const updated = await api.updateConversation(id, { title })
      set((state) => ({
        conversations: state.conversations.map((c) =>
          c.id === id ? { ...c, title: updated.title } : c,
        ),
        currentConversation:
          state.currentConversation?.id === id
            ? { ...state.currentConversation, title: updated.title }
            : state.currentConversation,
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

  setBranchSuggested: (value: boolean) => {
    set({ branchSuggested: value })
  },

  setStreamAbort: (controller: AbortController | null) => {
    set({ streamAbort: controller })
  },

  requestComposerFocus: () => {
    set((state) => ({ composerFocusNonce: state.composerFocusNonce + 1 }))
  },

  clearSessionState: () => {
    const { streamAbort } = get()
    try {
      streamAbort?.abort()
    } catch {
      /* ignore */
    }
    set({
      conversations: [],
      currentConversation: null,
      messages: [],
      isGenerating: false,
      currentStreamingContent: '',
      selectedFiles: [],
      isLoading: false,
      composerError: null,
      branchSuggested: false,
      streamAbort: null,
    })
  },
}))
