import { MessageSquare } from 'lucide-react'
import { MessageBubble } from './MessageBubble'
import { useChatStore } from '@/stores/chatStore'

export function MessageList() {
  const { messages } = useChatStore()

  if (messages.length === 0) {
    return (
      <div className="flex-1 flex flex-col items-center justify-center text-muted-foreground">
        <MessageSquare size={48} className="mb-4 opacity-30" />
        <p className="text-lg font-medium mb-2">Начните новый диалог</p>
        <p className="text-sm">Задайте вопрос или прикрепите файл для анализа</p>
      </div>
    )
  }

  return (
    <div className="flex-1 overflow-y-auto py-6 space-y-6">
      {messages.map((message, index) => (
        <MessageBubble key={message.id ?? index} message={message} isLast={index === messages.length - 1} />
      ))}
    </div>
  )
}
