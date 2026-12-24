import { LogOut } from 'lucide-react'
import { Link } from 'react-router'

import { useSesion } from './contexto'
import estilos from './MenuUsuario.module.css'
import { nombreVisible } from './roles'
import { useSalir } from './useSalir'

type Props = {
  /** 'oscuro' sobre la barra de la caja; 'claro' en el menú de la administración. */
  tema?: 'claro' | 'oscuro'
  /** Enlaces a las otras aplicaciones que puede abrir este usuario. */
  enlaces?: { a: string; texto: string }[]
}

/** Nombre del usuario, enlaces a otras aplicaciones y el botón Salir (caja y administración). */
export function MenuUsuario({ tema = 'claro', enlaces = [] }: Props) {
  const { usuario } = useSesion()
  const salirA = useSalir()
  if (!usuario) return null
  return (
    <div className={`${estilos.menu} ${estilos[tema]}`}>
      {enlaces.map((e) => (
        <Link key={e.a} to={e.a} className={estilos.enlace}>
          {e.texto}
        </Link>
      ))}
      <span className={estilos.nombre}>{nombreVisible(usuario)}</span>
      <button type="button" className={estilos.salir} onClick={() => void salirA('/ingresar')}>
        <LogOut size={16} aria-hidden="true" />
        Salir
      </button>
    </div>
  )
}
