import estilos from './Cargando.module.css'

/** Indicador de carga accesible. */
export function Cargando({ texto = 'Cargando…' }: { texto?: string }) {
  return (
    <div className={estilos.cargando} role="status">
      <span className={estilos.girando} aria-hidden="true" />
      <span>{texto}</span>
    </div>
  )
}
