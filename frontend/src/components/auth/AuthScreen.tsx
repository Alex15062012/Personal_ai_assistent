import { useEffect, useState } from 'react'
import { Loader2, LogIn, UserPlus } from 'lucide-react'
import { useAuthStore } from '@/stores/authStore'

export function AuthScreen() {
  const { registered, login, register, error, clearError } = useAuthStore()

  // On first run (no admin yet) default to the registration form.
  const [mode, setMode] = useState<'login' | 'register'>(
    registered === false ? 'register' : 'login',
  )
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [localError, setLocalError] = useState<string | null>(null)

  useEffect(() => {
    setMode(registered === false ? 'register' : 'login')
  }, [registered])

  const isRegister = mode === 'register'

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setLocalError(null)
    clearError()

    if (!username.trim() || !password) return

    if (isRegister) {
      if (password.length < 8) {
        setLocalError('Пароль должен быть не короче 8 символов')
        return
      }
      if (password !== confirm) {
        setLocalError('Пароли не совпадают')
        return
      }
    }

    setSubmitting(true)
    try {
      if (isRegister) await register(username.trim(), password)
      else await login(username.trim(), password)
    } catch {
      // store.error is already populated
    } finally {
      setSubmitting(false)
    }
  }

  const switchMode = (next: 'login' | 'register') => {
    setMode(next)
    setLocalError(null)
    clearError()
    setPassword('')
    setConfirm('')
  }

  const shownError = localError || error

  return (
    <div className="flex h-dvh items-center justify-center overflow-y-auto bg-background px-4 pt-[max(1rem,env(safe-area-inset-top))] pb-[max(1rem,env(safe-area-inset-bottom))]">
      <div className="w-full max-w-sm">
        <div className="mb-8 text-center">
          <h1 className="text-2xl font-semibold text-foreground">AI-ассистент</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {isRegister
              ? 'Создайте учётную запись администратора'
              : 'Войдите, чтобы продолжить'}
          </p>
        </div>

        {/* Mode tabs — hide the Login tab when no admin exists yet. */}
        {registered !== false && (
          <div className="mb-6 flex rounded-lg border border-border bg-secondary p-1 text-sm">
            <button
              type="button"
              onClick={() => switchMode('login')}
              className={`flex-1 rounded-md py-1.5 transition-colors ${
                !isRegister ? 'bg-primary text-primary-foreground' : 'text-muted-foreground'
              }`}
            >
              Вход
            </button>
            <button
              type="button"
              onClick={() => switchMode('register')}
              className={`flex-1 rounded-md py-1.5 transition-colors ${
                isRegister ? 'bg-primary text-primary-foreground' : 'text-muted-foreground'
              }`}
            >
              Регистрация
            </button>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="mb-1 block text-xs text-muted-foreground">Логин</label>
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              autoComplete="username"
              className="w-full rounded-lg border border-border bg-muted/30 px-3 py-2 text-base text-foreground placeholder:text-muted-foreground focus:border-primary focus:outline-none md:text-sm"
              placeholder="admin"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs text-muted-foreground">Пароль</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete={isRegister ? 'new-password' : 'current-password'}
              className="w-full rounded-lg border border-border bg-muted/30 px-3 py-2 text-base text-foreground placeholder:text-muted-foreground focus:border-primary focus:outline-none md:text-sm"
              placeholder="••••••••"
            />
          </div>

          {isRegister && (
            <div>
              <label className="mb-1 block text-xs text-muted-foreground">
                Повторите пароль
              </label>
              <input
                type="password"
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                autoComplete="new-password"
                className="w-full rounded-lg border border-border bg-muted/30 px-3 py-2 text-base text-foreground placeholder:text-muted-foreground focus:border-primary focus:outline-none md:text-sm"
                placeholder="••••••••"
              />
            </div>
          )}

          {shownError && (
            <p className="rounded-lg bg-red-500/10 px-3 py-2 text-xs text-red-400">
              {shownError}
            </p>
          )}

          <button
            type="submit"
            disabled={submitting || !username.trim() || !password}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-primary py-2.5 text-sm font-medium text-primary-foreground transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {submitting ? (
              <Loader2 size={16} className="animate-spin" />
            ) : isRegister ? (
              <UserPlus size={16} />
            ) : (
              <LogIn size={16} />
            )}
            {isRegister ? 'Зарегистрироваться' : 'Войти'}
          </button>
        </form>
      </div>
    </div>
  )
}
