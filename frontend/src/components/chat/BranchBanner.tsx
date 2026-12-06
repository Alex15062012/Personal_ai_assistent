import { useEffect, useState } from 'react'
import { GitBranch, Loader2, X } from 'lucide-react'
import { useChatStore } from '@/stores/chatStore'

const BRANCH_THRESHOLD = 30

export function BranchBanner() {
  const {
    branchSuggested,
    currentConversation,
    messages,
    branchCurrentConversation,
    setBranchSuggested,
  } = useChatStore()
  const [busy, setBusy] = useState(false)
  const [dismissedForId, setDismissedForId] = useState<number | null>(null)

  const conversationId = currentConversation?.id ?? null

  useEffect(() => {
    if (branchSuggested) setDismissedForId(null)
  }, [branchSuggested, conversationId])

  const overdue = messages.length >= BRANCH_THRESHOLD
  const dismissed = conversationId != null && dismissedForId === conversationId
  const shouldShow =
    Boolean(currentConversation)
    && !dismissed
    && (branchSuggested || overdue)

  if (!shouldShow || !currentConversation) return null

  const title = currentConversation.title || 'этот чат'

  const dismiss = () => {
    setBranchSuggested(false)
    setDismissedForId(currentConversation.id)
  }

  const handleBranch = async () => {
    setBusy(true)
    try {
      await branchCurrentConversation(title)
    } finally {
      setBusy(false)
    }
  }

  const shortTitle = title.length > 28 ? `${title.slice(0, 27).trimEnd()}…` : title

  return (
    <div className="shrink-0 border-b border-amber-500/30 bg-amber-500/10 px-3 py-2.5 text-sm sm:px-4">
      <div className="flex items-start gap-2">
        <GitBranch size={16} className="mt-0.5 shrink-0 text-amber-300" />
        <div className="min-w-0 flex-1">
          <p className="break-words text-foreground">
            В диалоге уже много сообщений. Откройте новую ветку «{title}» —
            я перенесу память о беседе и продолжим без потери контекста.
          </p>
          <div className="mt-2 flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center">
            <button
              type="button"
              onClick={handleBranch}
              disabled={busy}
              className="inline-flex min-h-10 w-full items-center justify-center gap-1.5 rounded-lg bg-primary px-3 py-2 text-xs font-medium text-primary-foreground transition-opacity hover:opacity-90 disabled:opacity-50 sm:w-auto"
            >
              {busy ? <Loader2 size={14} className="animate-spin" /> : <GitBranch size={14} />}
              <span className="truncate">Новая ветка «{shortTitle}»</span>
            </button>
            <button
              type="button"
              onClick={dismiss}
              className="min-h-10 rounded-lg px-3 py-2 text-xs text-muted-foreground hover:bg-muted/50 hover:text-foreground sm:min-h-0"
            >
              Позже
            </button>
          </div>
        </div>
        <button
          type="button"
          onClick={dismiss}
          className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-muted-foreground hover:bg-muted/50 hover:text-foreground"
          aria-label="Скрыть предложение"
        >
          <X size={14} />
        </button>
      </div>
    </div>
  )
}
