import { useEffect, useState } from 'react'
import { Loader2, LogOut, Menu, Plus } from 'lucide-react'
import { Sidebar } from './components/sidebar/Sidebar'
import { ChatWindow } from './components/chat/ChatWindow'
import { AuthScreen } from './components/auth/AuthScreen'
import { useChatStore } from './stores/chatStore'
import { useAuthStore } from './stores/authStore'

function App() {
  const { loadConversations, currentConversation, createConversation } = useChatStore()
  const { isReady, isAuthenticated, init, logout, username } = useAuthStore()
  const [sidebarOpen, setSidebarOpen] = useState(false)

  useEffect(() => {
    init()
  }, [init])

  useEffect(() => {
    if (isAuthenticated) loadConversations()
  }, [isAuthenticated, loadConversations])

  if (!isReady) {
    return (
      <div className="flex h-dvh items-center justify-center bg-background text-muted-foreground">
        <Loader2 className="animate-spin" />
      </div>
    )
  }

  if (!isAuthenticated) {
    return <AuthScreen />
  }

  return (
    <div className="flex h-dvh overflow-hidden bg-background">
      <Sidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />

      <main className="flex min-h-0 min-w-0 flex-1 flex-col">
        <div className="flex items-center gap-1 border-b border-border px-2 py-1.5 pt-[max(0.375rem,env(safe-area-inset-top))] text-sm md:gap-3 md:px-4 md:py-2">
          <button
            type="button"
            onClick={() => setSidebarOpen(true)}
            className="rounded-lg p-2 text-muted-foreground hover:bg-muted/60 hover:text-foreground md:hidden"
            aria-label="Открыть список диалогов"
          >
            <Menu size={20} />
          </button>
          <button
            type="button"
            onClick={() => {
              createConversation()
              setSidebarOpen(false)
            }}
            className="rounded-lg p-2 text-muted-foreground hover:bg-muted/60 hover:text-foreground md:hidden"
            aria-label="Новый чат"
          >
            <Plus size={20} />
          </button>
          <span className="min-w-0 flex-1 truncate font-medium">
            {currentConversation?.title ?? 'AI-ассистент'}
          </span>
          {username && <span className="hidden shrink-0 text-muted-foreground sm:inline">{username}</span>}
          <button
            onClick={logout}
            className="flex shrink-0 items-center gap-1.5 rounded-lg px-2 py-2 text-muted-foreground transition-colors hover:bg-muted/60 hover:text-foreground"
            title="Выйти"
          >
            <LogOut size={16} />
            <span className="hidden sm:inline">Выйти</span>
          </button>
        </div>

        <ChatWindow />
      </main>
    </div>
  )
}

export default App
