// Hook for sending messages with streaming

import { useRef, useCallback } from 'react'
import { makeConversationTitle, useChatStore } from '@/stores/chatStore'
import { sendMessageStream } from '@/utils/api'
import type { UploadedFile } from '@/types'

const DEFAULT_TITLES = new Set(['Новый диалог', 'Новый чат', ''])

export function useSendMessage() {
  const {
    addMessage,
    startAssistantMessage,
    setGenerating,
    updateStreamingMessage,
    finishStreaming,
    setSelectedFiles,
  } = useChatStore()

  const abortControllerRef = useRef<AbortController | null>(null)

  const sendMessage = useCallback(
    async (content: string, files?: UploadedFile[]) => {
      if (!content.trim()) return false

      const store = useChatStore.getState()
      let conversation = store.currentConversation
      const title = makeConversationTitle(content)
      if (!conversation) {
        conversation = await store.createConversation(title)
      } else if (DEFAULT_TITLES.has((conversation.title || '').trim())) {
        void store.renameConversation(conversation.id, title)
      }
      if (!conversation) return false

      // Create user message
      const userMessage = {
        id: Date.now(),
        conversation_id: conversation.id,
        role: 'user' as const,
        content,
        created_at: new Date().toISOString(),
        attachments: files?.map((f) => ({
          id: 0,
          original_filename: f.name,
          stored_filename: f.name,
          file_size: f.size,
          file_type: f.type,
        })),
      }

      addMessage(userMessage)
      startAssistantMessage()
      setGenerating(true)

      // Clear selected files
      setSelectedFiles([])

      const controller = new AbortController()
      abortControllerRef.current = controller
      const conversationId = conversation.id

      try {
        await sendMessageStream(
          {
            conversation_id: conversationId,
            role: 'user',
            content,
          },
          // onChunk
          (chunk) => {
            updateStreamingMessage(chunk)
          },
          // onError — show the reason in the assistant bubble instead of failing silently
          (error) => {
            console.error('Streaming error:', error)
            updateStreamingMessage(`⚠️ Не удалось получить ответ: ${error}`)
            finishStreaming()
            void useChatStore.getState().loadConversations()
          },
          // onDone — refresh sidebar titles/order; keep the open dialogue
          (meta) => {
            finishStreaming()
            if (meta?.suggest_branch) {
              useChatStore.getState().setBranchSuggested(true)
            } else if (typeof meta?.message_count === 'number') {
              useChatStore.getState().setBranchSuggested(meta.message_count >= 30)
            }
            void useChatStore.getState().loadConversations()
          },
          controller.signal,
        )
      } catch (error) {
        console.error('Send message error:', error)
        setGenerating(false)
        void useChatStore.getState().loadConversations()
      }
      return true
    },
    [addMessage, startAssistantMessage, setGenerating, updateStreamingMessage, finishStreaming, setSelectedFiles],
  )

  const stopGeneration = useCallback(() => {
    abortControllerRef.current?.abort()
    abortControllerRef.current = null
    // Keep the text already received and just stop the "typing" state.
    finishStreaming()
  }, [finishStreaming])

  return { sendMessage, stopGeneration }
}
