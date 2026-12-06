import { useState, useRef, useEffect } from 'react'
import { Send, Paperclip, X, Square } from 'lucide-react'
import TextareaAutosize from 'react-textarea-autosize'
import { useSendMessage } from '@/hooks/useSendMessage'
import { useFileUpload } from '@/hooks/useFileUpload'
import { useChatStore } from '@/stores/chatStore'
import type { UploadedFile } from '@/types'

export function InputArea() {
  const [input, setInput] = useState('')
  const { sendMessage, stopGeneration } = useSendMessage()
  const { isGenerating, selectedFiles, setSelectedFiles, composerError, composerFocusNonce } =
    useChatStore()
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  const {
    fileInputRef,
    isDragging,
    handleFiles,
    handleDragOver,
    handleDragLeave,
    handleDrop,
    triggerFileInput,
  } = useFileUpload()

  const handleSubmit = async () => {
    if (!input.trim() || isGenerating) return

    const message = input.trim()
    const sent = await sendMessage(message, selectedFiles.length > 0 ? selectedFiles : undefined)
    if (sent) setInput('')
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSubmit()
    }
  }

  const handleFileSelect = (files: FileList | null) => {
    if (files?.length) {
      const uploaded = handleFiles(files)
      const next = uploaded.map((u) => ({
        id: crypto.randomUUID(),
        file: u.file,
        preview: u.preview,
        name: u.file.name,
        size: u.file.size,
        type: u.file.type,
      }))
      setSelectedFiles([...selectedFiles, ...next])
    }
  }

  const removeFile = (id: string) => {
    setSelectedFiles(selectedFiles.filter((f) => f.id !== id))
  }

  useEffect(() => {
    if (input && textareaRef.current) {
      textareaRef.current.style.height = 'auto'
    }
  }, [input])

  useEffect(() => {
    if (!composerFocusNonce) return
    // Defer until after drawer close / layout settle on mobile.
    const id = window.setTimeout(() => {
      textareaRef.current?.focus({ preventScroll: true })
    }, 50)
    return () => window.clearTimeout(id)
  }, [composerFocusNonce])

  return (
    <div className="shrink-0 border-t border-border bg-secondary px-3 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:px-4">
      <div className="mx-auto w-full max-w-3xl">
      {/* Selected Files Preview */}
      {selectedFiles.length > 0 && (
        <div className="mb-3 flex flex-wrap gap-2">
          {selectedFiles.map((file: UploadedFile) => (
            <div
              key={file.id}
              className="group flex max-w-full items-center gap-2 rounded-lg bg-muted/50 px-3 py-1.5 text-xs"
            >
              {file.preview ? (
                <img src={file.preview} alt={file.name} className="h-8 w-8 rounded object-cover" />
              ) : (
                <span className="text-lg">📄</span>
              )}
              <span className="max-w-[10rem] truncate sm:max-w-32">{file.name}</span>
              <button
                onClick={() => removeFile(file.id)}
                className="rounded-full p-1.5 transition-colors hover:bg-muted-foreground/20"
              >
                <X size={12} />
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Input Container */}
      <div
        className={`relative flex items-end gap-1.5 rounded-xl border bg-muted/30 p-2 transition-colors sm:gap-2 sm:p-3 ${
          isDragging ? 'border-primary bg-primary/5' : 'border-border'
        }`}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
      >
        {/* File Attachment Button */}
        <button
          onClick={triggerFileInput}
          disabled={isGenerating}
          className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-muted/60 hover:text-foreground disabled:opacity-50"
          title="Прикрепить файл"
        >
          <Paperclip size={20} />
        </button>

        <input
          ref={fileInputRef}
          type="file"
          multiple
          accept=".pdf,.doc,.docx,.txt,.rtf,.md,.xlsx,.xls,.csv,.png,.jpg,.jpeg,.webp"
          onChange={(e) => handleFileSelect(e.target.files)}
          className="hidden"
        />

        {/* Textarea */}
        <TextareaAutosize
          ref={textareaRef as any}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Напишите сообщение..."
          className="max-h-36 min-h-[40px] flex-1 resize-none bg-transparent py-2 text-base text-foreground placeholder:text-muted-foreground focus:outline-none sm:max-h-48 sm:min-h-[24px] sm:text-sm"
          disabled={isGenerating}
          rows={1}
        />

        {/* Send / Stop Button */}
        {isGenerating ? (
          <button
            onClick={stopGeneration}
            className="inline-flex h-10 shrink-0 items-center gap-1.5 rounded-lg bg-red-500/20 px-3 text-sm text-red-400 transition-colors hover:bg-red-500/30"
            title="Остановить генерацию"
          >
            <Square size={14} fill="currentColor" />
            Стоп
          </button>
        ) : (
          <button
            onClick={handleSubmit}
            disabled={!input.trim()}
            className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
            title="Отправить"
          >
            <Send size={18} />
          </button>
        )}
      </div>

      {composerError && (
        <p className="mt-2 break-words text-center text-xs text-red-400">{composerError}</p>
      )}

      {/* Hint */}
      <p className="mt-2 hidden text-center text-xs text-muted-foreground sm:block">
        AI может допускать ошибки. Проверяйте важную информацию.
      </p>
      </div>
    </div>
  )
}
