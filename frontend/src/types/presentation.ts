import type { ContractStatus, RiskLevel } from './api'

export const riskLabel: Record<RiskLevel, string> = {
  LOW: 'Bajo', MEDIUM: 'Medio', HIGH: 'Alto', CRITICAL: 'Crítico',
}

export const statusLabel: Record<ContractStatus, string> = {
  PENDING: 'En cola', PROCESSING: 'Procesando', COMPLETED: 'Completado', FAILED: 'Fallido',
}

export function isActive(status: ContractStatus) {
  return status === 'PENDING' || status === 'PROCESSING'
}

export function formatDate(date: string | null) {
  if (!date) return '—'
  return new Intl.DateTimeFormat('es', {
    day: 'numeric', month: 'short', year: 'numeric',
    ...(date.length === 10 ? { timeZone: 'UTC' } : {}),
  }).format(new Date(date))
}

export function formatNumber(value: number) {
  return new Intl.NumberFormat('es', { maximumFractionDigits: 1 }).format(value)
}
