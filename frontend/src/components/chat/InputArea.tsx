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
  const { isGenerating, selectedFiles, setSelectedFiles, composerError } = useChatStore()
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
      uploaded.forEach((u) => {
        setSelectedFiles([...selectedFiles, { ...u, id: crypto.randomUUID() }])
      })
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

  return (
    <div className="border-t border-border bg-secondary px-3 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] md:px-4">
      {/* Selected Files Preview */}
      {selectedFiles.length > 0 && (
        <div className="flex flex-wrap gap-2 mb-3">
          {selectedFiles.map((file: UploadedFile) => (
            <div
              key={file.id}
              className="flex items-center gap-2 px-3 py-1.5 bg-muted/50 rounded-lg text-xs group"
            >
              {file.preview ? (
                <img src={file.preview} alt={file.name} className="w-8 h-8 object-cover rounded" />
              ) : (
                <span className="text-lg">📄</span>
              )}
              <span className="max-w-32 truncate">{file.name}</span>
              <button
                onClick={() => removeFile(file.id)}
                className="p-0.5 hover:bg-muted-foreground/20 rounded-full transition-colors"
              >
                <X size={12} />
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Input Container */}
      <div
        className={`relative flex items-end gap-2 p-3 bg-muted/30 border rounded-xl transition-colors ${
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
          className="p-2 text-muted-foreground hover:text-foreground hover:bg-muted/60 rounded-lg transition-colors disabled:opacity-50"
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
          className="max-h-40 min-h-[24px] flex-1 resize-none bg-transparent py-2 text-base text-foreground placeholder:text-muted-foreground focus:outline-none md:max-h-48 md:text-sm"
          disabled={isGenerating}
          rows={1}
        />

        {/* Send / Stop Button */}
        {isGenerating ? (
          <button
            onClick={stopGeneration}
            className="flex items-center gap-1.5 px-3 py-2 bg-red-500/20 text-red-400 hover:bg-red-500/30 rounded-lg transition-colors text-sm"
            title="Остановить генерацию"
          >
            <Square size={14} fill="currentColor" />
            Стоп
          </button>
        ) : (
          <button
            onClick={handleSubmit}
            disabled={!input.trim()}
            className="p-2 bg-primary text-primary-foreground rounded-lg hover:opacity-90 transition-opacity disabled:opacity-50 disabled:cursor-not-allowed"
            title="Отправить"
          >
            <Send size={18} />
          </button>
        )}
      </div>

      {composerError && (
        <p className="text-xs text-red-400 text-center mt-2">{composerError}</p>
      )}

      {/* Hint */}
      <p className="text-xs text-muted-foreground text-center mt-2">
        AI может допускать ошибки. Проверяйте важную информацию.
      </p>
    </div>
  )
}
