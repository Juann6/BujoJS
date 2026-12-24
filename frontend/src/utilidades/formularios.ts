import type { FieldValues, Path, UseFormSetError } from 'react-hook-form'
import { z } from 'zod'

import { ErrorApi } from '../api/errores'

/** Pone junto a cada campo el error que devolvió la API (campos del cuerpo de error). */
export function erroresDeApi<T extends FieldValues>(
  error: unknown,
  setError: UseFormSetError<T>,
  campos: Partial<Record<string, Path<T>>>,
): void {
  if (!(error instanceof ErrorApi)) return
  for (const [campoApi, campoFormulario] of Object.entries(campos)) {
    const mensaje = error.errorDe(campoApi)
    if (mensaje && campoFormulario) setError(campoFormulario, { type: 'api', message: mensaje })
  }
}

/** Reglas mínimas de la API (Django): 8 caracteres y no solo números. El resto lo valida la API. */
export const claveNueva = z
  .string()
  .min(8, 'Debe tener al menos 8 caracteres.')
  .refine((v) => !/^\d+$/.test(v), 'No puede tener solo números.')

export const AYUDA_CLAVE =
  'Mínimo 8 caracteres. No puede ser solo números, muy común ni parecida a tu usuario.'
