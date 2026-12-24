import { Construction } from 'lucide-react'

import estilos from './PantallaPendiente.module.css'

type Props = { codigo: string; titulo: string; fase: number }

/** Lugar reservado para una pantalla que se programa en una fase posterior. */
export function PantallaPendiente({ codigo, titulo, fase }: Props) {
  return (
    <section className={estilos.pendiente} aria-labelledby={`titulo-${codigo}`}>
      <Construction size={28} aria-hidden="true" />
      <h1 id={`titulo-${codigo}`}>{titulo}</h1>
      <p className="muted">
        Pantalla {codigo}: se programa en la fase {fase}.
      </p>
    </section>
  )
}
