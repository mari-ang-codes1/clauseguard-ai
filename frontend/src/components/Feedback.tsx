import { CircleAlert, LoaderCircle } from 'lucide-react'

export function Loading({ label = 'Cargando…' }: { label?: string }) {
  return <div className="feedback" role="status"><LoaderCircle className="spin" size={18} />{label}</div>
}

export function ErrorMessage({ message, retry }: { message: string; retry?: () => void }) {
  return <div className="feedback error" role="alert"><CircleAlert size={18} />
    <span>{message}</span>
    {retry && <button type="button" className="inline-link" onClick={retry}>Reintentar</button>}
  </div>
}
