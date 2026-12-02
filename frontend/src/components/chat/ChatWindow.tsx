import { MessageList } from './MessageList'
import { InputArea } from './InputArea'

export function ChatWindow() {
  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
      <MessageList />
      <InputArea />
    </div>
  )
}
