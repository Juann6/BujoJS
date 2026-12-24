import { useEffect, useState } from 'react'

/** Segundos que faltan hasta `vence` (ISO), actualizados cada segundo. */
export function useSegundosRestantes(vence: string | null | undefined): number | null {
  const [ahora, setAhora] = useState(() => Date.now())
  useEffect(() => {
    if (!vence) return
    const id = window.setInterval(() => setAhora(Date.now()), 1000)
    return () => window.clearInterval(id)
  }, [vence])
  if (!vence) return null
  const fin = new Date(vence).getTime()
  if (Number.isNaN(fin)) return null
  return Math.max(0, Math.floor((fin - ahora) / 1000))
}

export function formatearMinutos(segundos: number): string {
  const m = Math.floor(segundos / 60)
  const s = segundos % 60
  return `${m}:${String(s).padStart(2, '0')}`
}
