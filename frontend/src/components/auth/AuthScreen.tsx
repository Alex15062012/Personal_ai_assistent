import { useEffect, useState } from 'react'
import { Loader2, LogIn, UserPlus } from 'lucide-react'
import { useAuthStore } from '@/stores/authStore'
import { RegistrationErrorHints } from './RegistrationResult'

export function AuthScreen() {
  const { registered, login, register, error, clearError, sessionNotice, clearSessionNotice } =
    useAuthStore()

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
  const firstRun = registered === false

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setLocalError(null)
    clearError()

    if (!username.trim() || !password) return

    if (isRegister) {
      if (username.trim().length < 3) {
        setLocalError('Логин должен быть не короче 3 символов')
        return
      }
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
      // Clear idle notice only after a successful login/register.
      clearSessionNotice()
    } catch {
      // store.error is already populated; keep sessionNotice visible on failure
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
    <div className="flex h-dvh w-full max-w-[100vw] items-center justify-center overflow-x-hidden overflow-y-auto overscroll-contain bg-background px-4 pt-[max(1rem,env(safe-area-inset-top))] pb-[max(1rem,env(safe-area-inset-bottom))]">
      <div className="box-border mx-auto w-full max-w-sm py-6">
        <div className="mb-6 text-center sm:mb-8">
          <h1 className="text-2xl font-semibold text-foreground">AI-ассистент</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {isRegister
              ? 'Создайте учётную запись администратора'
              : 'Войдите, чтобы продолжить'}
          </p>
        </div>

        {isRegister && (
          <div className="mb-4 rounded-xl border border-border bg-secondary/50 px-3 py-2.5 text-xs text-muted-foreground">
            {firstRun ? (
              <>
                Это <span className="text-foreground">первый и единственный</span> вход в
                систему. После успешной регистрации откроется ассистент — сохраните логин и
                пароль.
              </>
            ) : (
              <>
                Повторная регистрация недоступна: администратор уже создан. Если аккаунт ваш —
                перейдите ко входу.
              </>
            )}
          </div>
        )}

        {/* Mode tabs — hide when no admin exists yet (only registration makes sense). */}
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

          {sessionNotice && (
            <p className="rounded-lg bg-primary/10 px-3 py-2 text-xs text-primary">
              {sessionNotice}
            </p>
          )}

          {shownError && isRegister && (
            <RegistrationErrorHints
              detail={shownError}
              canSwitchToLogin={registered !== false}
              onSwitchToLogin={() => switchMode('login')}
            />
          )}

          {shownError && !isRegister && (
            <div className="space-y-2 rounded-lg bg-red-500/10 px-3 py-2 text-xs text-red-400">
              <p className="font-medium text-red-300">Вход не выполнен</p>
              <p>{shownError}</p>
              <div className="border-t border-red-500/20 pt-2 text-muted-foreground">
                <p className="mb-1 font-medium text-foreground/80">Что сделать</p>
                <ul className="list-disc space-y-1 pl-4">
                  <li>Проверьте логин и пароль.</li>
                  <li>Если админ ещё не создан — откройте вкладку «Регистрация».</li>
                  <li>Убедитесь, что сервер ассистента запущен.</li>
                </ul>
              </div>
            </div>
          )}

          <button
            type="submit"
            disabled={submitting || !username.trim() || !password || (isRegister && !confirm)}
            className="flex min-h-11 w-full items-center justify-center gap-2 rounded-lg bg-primary py-2.5 text-sm font-medium text-primary-foreground transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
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
