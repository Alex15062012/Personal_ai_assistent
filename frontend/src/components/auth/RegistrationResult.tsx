import { CheckCircle2, ArrowRight, AlertTriangle, LogIn } from 'lucide-react'

interface RegistrationSuccessProps {
  username: string
  onContinue: () => void
}

/** Shown right after first-run admin registration succeeds. */
export function RegistrationSuccess({ username, onContinue }: RegistrationSuccessProps) {
  return (
    <div className="flex h-dvh w-full max-w-[100vw] items-center justify-center overflow-y-auto bg-background px-4 pt-[max(1rem,env(safe-area-inset-top))] pb-[max(1rem,env(safe-area-inset-bottom))]">
      <div className="box-border mx-auto w-full max-w-sm py-6">
        <div className="mb-5 flex justify-center text-green-400">
          <CheckCircle2 size={48} />
        </div>
        <h1 className="text-center text-2xl font-semibold text-foreground">
          Регистрация выполнена
        </h1>
        <p className="mt-2 text-center text-sm text-muted-foreground">
          Администратор <span className="font-medium text-foreground">{username}</span> создан.
          Это единственная учётная запись в ассистенте.
        </p>

        <div className="mt-6 rounded-xl border border-border bg-secondary/60 px-4 py-3 text-sm text-muted-foreground">
          <p className="mb-2 font-medium text-foreground">Что дальше</p>
          <ol className="list-decimal space-y-1.5 pl-4">
            <li>Откройте ассистента и создайте первый диалог.</li>
            <li>Сохраните логин и пароль — повторно зарегистрироваться нельзя.</li>
            <li>После выхода или паузы 5 минут снова войдите через форму «Вход».</li>
          </ol>
        </div>

        <button
          type="button"
          onClick={onContinue}
          className="mt-6 flex min-h-11 w-full items-center justify-center gap-2 rounded-lg bg-primary py-2.5 text-sm font-medium text-primary-foreground transition-opacity hover:opacity-90"
        >
          Открыть ассистента
          <ArrowRight size={16} />
        </button>
      </div>
    </div>
  )
}

interface RegistrationErrorHintsProps {
  detail: string
  onSwitchToLogin: () => void
  canSwitchToLogin: boolean
}

/** Actionable hints under a failed registration attempt. */
export function RegistrationErrorHints({
  detail,
  onSwitchToLogin,
  canSwitchToLogin,
}: RegistrationErrorHintsProps) {
  const alreadyRegistered =
    /уже зарегистрирован/i.test(detail) || /already registered/i.test(detail)

  return (
    <div className="space-y-2 rounded-lg bg-red-500/10 px-3 py-2 text-xs text-red-400">
      <div className="flex items-start gap-2">
        <AlertTriangle size={14} className="mt-0.5 shrink-0" />
        <div className="min-w-0 space-y-1">
          <p className="font-medium text-red-300">Регистрация не выполнена</p>
          <p>{detail}</p>
        </div>
      </div>
      <div className="border-t border-red-500/20 pt-2 text-muted-foreground">
        <p className="mb-1 font-medium text-foreground/80">Что сделать</p>
        {alreadyRegistered ? (
          <ul className="list-disc space-y-1 pl-4">
            <li>Администратор уже создан — войдите своим логином и паролем.</li>
            <li>Новую учётную запись создать нельзя.</li>
          </ul>
        ) : (
          <ul className="list-disc space-y-1 pl-4">
            <li>Проверьте, что сервер ассистента запущен и доступен.</li>
            <li>Логин — от 3 символов, пароль — от 8, пароли должны совпадать.</li>
            <li>Исправьте данные и нажмите «Зарегистрироваться» ещё раз.</li>
          </ul>
        )}
      </div>
      {alreadyRegistered && canSwitchToLogin && (
        <button
          type="button"
          onClick={onSwitchToLogin}
          className="inline-flex items-center gap-1.5 rounded-lg bg-primary/15 px-2.5 py-1.5 text-xs font-medium text-primary hover:bg-primary/25"
        >
          <LogIn size={12} />
          Перейти ко входу
        </button>
      )}
    </div>
  )
}
