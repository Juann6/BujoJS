import { useEffect, useId, useRef, useState, type ReactNode } from 'react'

import { AvisoError } from './AvisoError'
import { Boton } from './Boton'
import estilos from './DialogoConfirmacion.module.css'

type Props = {
  abierto: boolean
  titulo: string
  children?: ReactNode
  textoConfirmar?: string
  textoCancelar?: string
  peligro?: boolean
  /** Puede ser asíncrona: el botón se desactiva mientras espera y el error se muestra en el diálogo. */
  alConfirmar: () => void | Promise<void>
  alCancelar: () => void
}

/** Diálogo modal nativo (<dialog>): atrapa el foco, se cierra con Escape y devuelve el foco al salir. */
export function DialogoConfirmacion({
  abierto,
  titulo,
  children,
  textoConfirmar = 'Confirmar',
  textoCancelar = 'Cancelar',
  peligro = false,
  alConfirmar,
  alCancelar,
}: Props) {
  const ref = useRef<HTMLDialogElement>(null)
  const idTitulo = useId()
  const [enviando, setEnviando] = useState(false)
  const [error, setError] = useState<unknown>(null)

  useEffect(() => {
    const dialogo = ref.current
    if (!dialogo) return
    if (abierto && !dialogo.open) {
      setError(null)
      if (typeof dialogo.showModal === 'function') dialogo.showModal()
      else dialogo.setAttribute('open', '')
    } else if (!abierto && dialogo.open) {
      if (typeof dialogo.close === 'function') dialogo.close()
      else dialogo.removeAttribute('open')
    }
  }, [abierto])

  async function confirmar() {
    setEnviando(true)
    setError(null)
    try {
      await alConfirmar()
    } catch (e) {
      setError(e)
    } finally {
      setEnviando(false)
    }
  }

  return (
    <dialog
      ref={ref}
      className={estilos.dialogo}
      aria-labelledby={idTitulo}
      onCancel={(e) => {
        e.preventDefault()
        if (!enviando) alCancelar()
      }}
    >
      <h2 id={idTitulo} className={estilos.titulo}>
        {titulo}
      </h2>
      {children && <div className={estilos.cuerpo}>{children}</div>}
      <AvisoError error={error} />
      <div className={estilos.acciones}>
        <Boton variante="secundario" onClick={alCancelar} disabled={enviando}>
          {textoCancelar}
        </Boton>
        <Boton variante={peligro ? 'peligro' : 'principal'} onClick={confirmar} cargando={enviando}>
          {textoConfirmar}
        </Boton>
      </div>
    </dialog>
  )
}
