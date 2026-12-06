import { MessageSquare } from 'lucide-react'
import { MessageBubble } from './MessageBubble'
import { useChatStore } from '@/stores/chatStore'

export function MessageList() {
  const { messages } = useChatStore()

  if (messages.length === 0) {
    return (
      <div className="flex min-h-0 flex-1 flex-col items-center justify-center px-6 text-center text-muted-foreground">
        <MessageSquare size={40} className="mb-4 opacity-30 sm:h-12 sm:w-12" />
        <p className="mb-2 text-base font-medium sm:text-lg">Начните новый диалог</p>
        <p className="max-w-sm text-sm">Задайте вопрос или прикрепите файл для анализа</p>
      </div>
    )
  }

  return (
    <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain py-4 md:py-6">
      <div className="mx-auto w-full max-w-3xl space-y-4 md:space-y-6">
        {messages.map((message, index) => (
          <MessageBubble key={message.id ?? index} message={message} isLast={index === messages.length - 1} />
        ))}
      </div>
    </div>
  )
}
