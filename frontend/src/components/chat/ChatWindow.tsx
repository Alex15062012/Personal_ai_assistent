import { MessageList } from './MessageList'
import { InputArea } from './InputArea'

export function ChatWindow() {
  return (
    <div className="flex flex-col h-screen">
      <MessageList />
      <InputArea />
    </div>
  )
}
