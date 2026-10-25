import { ArrowRight, Eye, EyeOff, FileCheck2, LoaderCircle, ShieldCheck } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Brand } from '../components/Brand'
import { ErrorMessage } from '../components/Feedback'
import { createApi, errorMessage } from '../services/api'

const api = createApi()

interface AuthPageProps {
  registering: boolean
  expired: boolean
  onSession: (token: string) => void
}

export function AuthPage({ registering, expired, onSession }: AuthPageProps) {
  const [showPassword, setShowPassword] = useState(false)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const location = useLocation()
  const navigate = useNavigate()

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const email = String(fields.get('email')).trim()
    const password = String(fields.get('password'))
    const bytes = new TextEncoder().encode(password).length
    if (registering && (bytes < 8 || bytes > 72)) {
      setError('La contraseña debe tener entre 8 y 72 bytes.')
      return
    }
    setPending(true)
    setError('')
    try {
      if (registering) await api.register(email, password)
      const { access_token } = await api.login(email, password)
      onSession(access_token)
      const next = location.state?.next
      navigate(typeof next === 'string' && /^\/(?:contratos(?:\/\d+)?)?$/.test(next) ? next : '/', { replace: true })
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setPending(false)
    }
  }

  return <main className="auth-layout">
    <section className="auth-intro">
      <Brand />
      <div className="auth-intro-content">
        <div className="auth-symbol" aria-hidden="true"><FileCheck2 size={47} strokeWidth={1.45} /></div>
        <h2>Auditoría de contratos y gestión de riesgos</h2>
        <p>Revisa las cláusulas de riesgo, sigue los vencimientos y descarga reportes ejecutivos.</p>
        <div className="intro-rule" />
        <span className="auth-note"><ShieldCheck size={17} /> Acceso privado a tus contratos</span>
      </div>
    </section>
    <section className="auth-panel">
      <div className="auth-form-wrap">
        <div className="mobile-brand"><Brand /></div>
        <h1>{registering ? 'Crea tu cuenta' : 'Inicia sesión'}</h1>
        <p>{registering ? 'Regístrate para empezar a auditar contratos.' : 'Accede a tu espacio de trabajo.'}</p>
        {expired && <div className="feedback" role="status">Tu sesión venció. Vuelve a iniciar sesión.</div>}
        <form onSubmit={submit}>
          <label htmlFor="email">Correo electrónico</label>
          <input id="email" name="email" type="email" autoComplete="username" placeholder="nombre@empresa.com" required />
          <label htmlFor="password">Contraseña</label>
          <div className="password-field">
            <input id="password" name="password" type={showPassword ? 'text' : 'password'}
              autoComplete={registering ? 'new-password' : 'current-password'} required
              aria-describedby={registering ? 'password-help' : undefined}
              minLength={registering ? undefined : 1} />
            <button className="icon-button" type="button" onClick={() => setShowPassword(!showPassword)}
              aria-label={showPassword ? 'Ocultar contraseña' : 'Mostrar contraseña'}>
              {showPassword ? <EyeOff size={19} /> : <Eye size={19} />}
            </button>
          </div>
          {registering && <small className="muted" id="password-help">Usa entre 8 y 72 bytes.</small>}
          {error && <ErrorMessage message={error} />}
          <button type="submit" className="button primary auth-submit" disabled={pending}>
            {pending ? <LoaderCircle className="spin" size={17} /> : null}
            {registering ? 'Crear cuenta' : 'Iniciar sesión'} <ArrowRight size={17} />
          </button>
        </form>
        <div className="auth-switch">{registering ? '¿Ya tienes una cuenta?' : '¿Primera vez en ClauseGuard?'}{' '}
          <Link to={registering ? '/login' : '/registro'} state={location.state}>
            {registering ? 'Inicia sesión' : 'Crea una cuenta'}
          </Link>
        </div>
      </div>
    </section>
  </main>
}
