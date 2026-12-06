import { MessageList } from './MessageList'
import { InputArea } from './InputArea'
import { BranchBanner } from './BranchBanner'

export function ChatWindow() {
  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
      <BranchBanner />
      <MessageList />
      <InputArea />
    </div>
  )
}
