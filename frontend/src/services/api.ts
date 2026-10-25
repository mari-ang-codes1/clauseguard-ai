import type {
  ContractAccepted, ContractDetail, ContractFilters, ContractPage, DashboardMetrics,
  ReportFormat, User,
} from '../types/api'

const baseUrl = (import.meta.env.VITE_API_URL || 'http://localhost:8000/api').replace(/\/+$/, '')

export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message)
  }
}

const errors: Record<number, string> = {
  401: 'El correo o la contraseña son incorrectos, o la sesión ha vencido.',
  404: 'No encontramos el recurso solicitado.',
  409: 'La operación no está disponible en este momento.',
  413: 'El PDF supera el límite de 20 MiB.',
  415: 'Selecciona un archivo PDF válido.',
  422: 'Revisa los datos introducidos e inténtalo de nuevo.',
  503: 'La cola de auditoría no está disponible. Inténtalo más tarde.',
}

export function errorMessage(error: unknown) {
  return error instanceof ApiError
    ? error.message
    : 'No pudimos completar la solicitud. Comprueba tu conexión e inténtalo de nuevo.'
}

export function createApi(token?: string, onUnauthorized?: () => void) {
  async function request(path: string, init: RequestInit = {}) {
    const headers = new Headers(init.headers)
    if (token) headers.set('Authorization', `Bearer ${token}`)
    const response = await fetch(baseUrl + path, { ...init, headers })
    if (!response.ok) {
      if (response.status === 401 && token) onUnauthorized?.()
      const message = path === '/auth/register' && response.status === 409
        ? 'Ya existe una cuenta con este correo.'
        : errors[response.status]
      throw new ApiError(response.status, message ?? 'Ocurrió un error en el servidor.')
    }
    return response
  }

  async function json<T>(path: string, init?: RequestInit): Promise<T> {
    return (await request(path, init)).json() as Promise<T>
  }

  function list(filters: ContractFilters, signal?: AbortSignal) {
    const params = new URLSearchParams()
    for (const [name, value] of Object.entries(filters)) {
      if (value !== undefined && value !== '') params.set(name, String(value))
    }
    return json<ContractPage>(`/contracts?${params}`, { signal })
  }

  return {
    register: (email: string, password: string) => json<User>('/auth/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    }),
    login: (email: string, password: string) => json<{ access_token: string }>('/auth/login', {
      method: 'POST',
      body: new URLSearchParams({ username: email, password }),
    }),
    me: (signal?: AbortSignal) => json<User>('/auth/me', { signal }),
    metrics: (signal?: AbortSignal) => json<DashboardMetrics>('/dashboard/metrics', { signal }),
    list,
    activeCount: async (signal?: AbortSignal) => {
      // Query the queue first so transitions to PROCESSING cannot hide a job.
      const queued = await list({ status: 'PENDING', page_size: 1 }, signal)
      const processing = await list({ status: 'PROCESSING', page_size: 1 }, signal)
      return queued.total + processing.total
    },
    detail: (id: number, signal?: AbortSignal) => json<ContractDetail>(`/contracts/${id}`, { signal }),
    demo: () => json<ContractAccepted>('/contracts/demo', { method: 'POST' }),
    upload: (file: File) => {
      const body = new FormData()
      body.set('file', file)
      return json<ContractAccepted>('/contracts/upload', { method: 'POST', body })
    },
    report: async (id: number, format: ReportFormat) => {
      const response = await request(`/contracts/${id}/report?format=${format}`)
      return response.blob()
    },
  }
}

export type Api = ReturnType<typeof createApi>
