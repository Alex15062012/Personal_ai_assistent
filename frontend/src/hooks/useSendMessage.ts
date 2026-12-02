// Hook for sending messages with streaming

import { useRef, useCallback } from 'react'
import { useChatStore } from '@/stores/chatStore'
import { sendMessageStream } from '@/utils/api'
import type { UploadedFile } from '@/types'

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
      if (!conversation) {
        conversation = await store.createConversation()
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

      try {
        await sendMessageStream(
          {
            conversation_id: conversation.id,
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
          },
          // onDone
          () => {
            finishStreaming()
          },
          controller.signal,
        )
      } catch (error) {
        console.error('Send message error:', error)
        setGenerating(false)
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
