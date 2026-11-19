import { useEffect } from 'react'
import { Loader2, LogOut } from 'lucide-react'
import { Sidebar } from './components/sidebar/Sidebar'
import { ChatWindow } from './components/chat/ChatWindow'
import { AuthScreen } from './components/auth/AuthScreen'
import { useChatStore } from './stores/chatStore'
import { useAuthStore } from './stores/authStore'

function App() {
  const { loadConversations, currentConversation } = useChatStore()
  const { isReady, isAuthenticated, init, logout, username } = useAuthStore()

  useEffect(() => {
    init()
  }, [init])

  useEffect(() => {
    if (isAuthenticated) loadConversations()
  }, [isAuthenticated, loadConversations])

  if (!isReady) {
    return (
      <div className="flex h-screen items-center justify-center bg-background text-muted-foreground">
        <Loader2 className="animate-spin" />
      </div>
    )
  }

  if (!isAuthenticated) {
    return <AuthScreen />
  }

  return (
    <div className="flex h-screen bg-background">
      {/* Sidebar */}
      <Sidebar />

      {/* Main Chat Area */}
      <main className="flex-1 flex flex-col min-w-0">
        {/* Top bar with account controls */}
        <div className="flex items-center justify-end gap-3 border-b border-border px-4 py-2 text-sm">
          {username && <span className="text-muted-foreground">{username}</span>}
          <button
            onClick={logout}
            className="flex items-center gap-1.5 rounded-lg px-2 py-1 text-muted-foreground transition-colors hover:bg-muted/60 hover:text-foreground"
            title="Выйти"
          >
            <LogOut size={16} />
            Выйти
          </button>
        </div>

        {currentConversation ? (
          <ChatWindow />
        ) : (
          <div className="flex-1 flex items-center justify-center text-muted-foreground">
            <div className="text-center">
              <p className="text-lg font-medium mb-2">Выберите диалог или создайте новый</p>
              <p className="text-sm">Начните общение с AI-ассистентом</p>
            </div>
          </div>
        )}
      </main>
    </div>
  )
}

export default App
