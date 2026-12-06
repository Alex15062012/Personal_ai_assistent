import { useState } from 'react'
import { Copy, Check, User, Bot } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeHighlight from 'rehype-highlight'
import type { Message } from '@/types'

interface MessageBubbleProps {
  message: Message
  isLast: boolean
}

export function MessageBubble({ message }: MessageBubbleProps) {
  const [copied, setCopied] = useState(false)
  const isUser = message.role === 'user'

  const handleCopy = () => {
    if (message.content) {
      navigator.clipboard.writeText(message.content)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    }
  }

  return (
    <div className={`flex gap-3 px-3 py-3 sm:gap-4 sm:px-6 ${isUser ? '' : 'bg-muted/20'}`}>
      {/* Avatar */}
      <div className={`flex-shrink-0 w-8 h-8 rounded-full flex items-center justify-center ${
        isUser
          ? 'bg-primary/20 text-primary'
          : 'bg-muted text-muted-foreground'
      }`}>
        {isUser ? <User size={16} /> : <Bot size={16} />}
      </div>

      {/* Content */}
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 mb-1">
          <span className="text-sm font-medium text-muted-foreground">
            {isUser ? 'Вы' : 'Ассистент'}
          </span>
          {message.content && (
            <button
              onClick={handleCopy}
              className="ml-auto p-1 hover:bg-muted/60 rounded transition-colors"
              title="Копировать"
            >
              {copied ? (
                <Check size={14} className="text-green-400" />
              ) : (
                <Copy size={14} className="text-muted-foreground" />
              )}
            </button>
          )}
        </div>

        {typeof message.content === 'string' && message.content.length > 0 ? (
          <div className="markdown-body text-sm">
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              rehypePlugins={[rehypeHighlight]}
              components={{
                pre: ({ children }) => (
                  <pre className="bg-muted/50 rounded-lg p-4 overflow-x-auto">
                    {children}
                  </pre>
                ),
                code: ({ className, children }) => {
                  const isInline = !className?.includes('language-')
                  if (isInline) {
                    return <code className="bg-muted/50 px-1.5 py-0.5 rounded text-sm font-mono">{children}</code>
                  }
                  return <code className={className}>{children}</code>
                },
              }}
            >
              {message.content}
            </ReactMarkdown>
          </div>
        ) : (
          <div className="flex items-center gap-1 py-2">
            <span className="w-2 h-2 bg-muted-foreground/40 rounded-full animate-bounce" style={{ animationDelay: '0ms' }} />
            <span className="w-2 h-2 bg-muted-foreground/40 rounded-full animate-bounce" style={{ animationDelay: '150ms' }} />
            <span className="w-2 h-2 bg-muted-foreground/40 rounded-full animate-bounce" style={{ animationDelay: '300ms' }} />
          </div>
        )}

        {/* Attachments */}
        {Array.isArray(message.attachments) && message.attachments.length > 0 && (
          <div className="flex flex-wrap gap-2 mt-3">
            {message.attachments.map((file, index) => {
              const sizeKb =
                typeof file.file_size === 'number' && Number.isFinite(file.file_size)
                  ? (file.file_size / 1024).toFixed(1)
                  : null
              return (
                <div
                  key={file.id ?? `att-${index}`}
                  className="flex max-w-full items-center gap-2 rounded-lg bg-muted/40 px-3 py-1.5 text-xs"
                >
                  <span className="text-muted-foreground">📎</span>
                  <span className="max-w-[12rem] truncate text-foreground sm:max-w-xs">
                    {file.original_filename || 'файл'}
                  </span>
                  {sizeKb != null && (
                    <span className="text-muted-foreground">({sizeKb} КБ)</span>
                  )}
                </div>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}
