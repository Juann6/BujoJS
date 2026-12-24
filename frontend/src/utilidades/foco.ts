import { useEffect, useRef } from 'react'

/**
 * Pone el foco en un elemento cuando `listo` pasa a verdadero (por defecto, al montar).
 * Reemplaza autoFocus en las pantallas de la caja, donde el teclado y el lector mandan.
 */
export function useFocoInicial<T extends HTMLElement>(listo = true) {
  const ref = useRef<T>(null)
  useEffect(() => {
    if (listo) ref.current?.focus()
  }, [listo])
  return ref
}
