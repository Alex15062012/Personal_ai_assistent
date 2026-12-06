import { useEffect, useState } from 'react'
import { Loader2, LogOut, Menu, Plus } from 'lucide-react'
import { Sidebar } from './components/sidebar/Sidebar'
import { ChatWindow } from './components/chat/ChatWindow'
import { AuthScreen } from './components/auth/AuthScreen'
import { RegistrationSuccess } from './components/auth/RegistrationResult'
import { useChatStore } from './stores/chatStore'
import { useAuthStore } from './stores/authStore'
import { useIdleSession } from './hooks/useIdleSession'

function App() {
  const {
    loadConversations,
    restoreLastConversation,
    currentConversation,
    createConversation,
  } = useChatStore()
  const {
    isReady,
    isAuthenticated,
    init,
    logout,
    username,
    registrationWelcome,
    dismissRegistrationWelcome,
  } = useAuthStore()
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [creatingChat, setCreatingChat] = useState(false)

  useEffect(() => {
    init()
  }, [init])

  useIdleSession(isAuthenticated)

  useEffect(() => {
    if (!isAuthenticated || registrationWelcome) return
    let cancelled = false
    ;(async () => {
      await loadConversations()
      if (!cancelled) await restoreLastConversation()
    })()
    return () => {
      cancelled = true
    }
  }, [isAuthenticated, registrationWelcome, loadConversations, restoreLastConversation])

  const handleNewChat = async () => {
    if (creatingChat) return
    setCreatingChat(true)
    try {
      await createConversation()
      setSidebarOpen(false)
    } finally {
      setCreatingChat(false)
    }
  }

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

  if (registrationWelcome) {
    return (
      <RegistrationSuccess
        username={registrationWelcome}
        onContinue={dismissRegistrationWelcome}
      />
    )
  }

  return (
    <div className="flex h-dvh overflow-hidden bg-background">
      <Sidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />

      <main className="flex min-h-0 min-w-0 flex-1 flex-col">
        <div className="relative z-10 flex items-center gap-1 border-b border-border px-2 py-1.5 pt-[max(0.375rem,env(safe-area-inset-top))] text-sm sm:gap-2 lg:gap-3 lg:px-4 lg:py-2">
          <button
            type="button"
            onClick={() => setSidebarOpen(true)}
            className="inline-flex h-10 w-10 items-center justify-center rounded-lg text-muted-foreground hover:bg-muted/60 hover:text-foreground lg:hidden"
            aria-label="Открыть список диалогов"
          >
            <Menu size={20} />
          </button>
          <button
            type="button"
            onClick={() => void handleNewChat()}
            disabled={creatingChat}
            className="relative z-10 inline-flex h-10 w-10 items-center justify-center rounded-lg text-muted-foreground hover:bg-muted/60 hover:text-foreground disabled:opacity-50 lg:hidden"
            aria-label="Новый чат"
          >
            <Plus size={20} />
          </button>
          <span className="min-w-0 flex-1 truncate font-medium">
            {currentConversation?.title ?? 'AI-ассистент'}
          </span>
          {username && <span className="hidden shrink-0 text-muted-foreground md:inline">{username}</span>}
          <button
            type="button"
            onClick={() => logout('manual')}
            className="relative z-10 inline-flex h-10 shrink-0 items-center gap-1.5 rounded-lg px-2 text-muted-foreground transition-colors hover:bg-muted/60 hover:text-foreground"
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
