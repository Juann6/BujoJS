import { Suspense } from 'react'
import { NavLink, Outlet } from 'react-router'

import { Cargando } from '../../componentes/Cargando'

import { MenuUsuario } from '../../sesion/MenuUsuario'
import { enlace, PANTALLAS_ADMIN, type Pantalla } from '../pantallas'
import estilos from './EstructuraAdmin.module.css'

/** Agrupa el menú lateral respetando el orden de PANTALLAS_ADMIN. */
function grupos(): { nombre: string | null; pantallas: Pantalla[] }[] {
  const resultado: { nombre: string | null; pantallas: Pantalla[] }[] = []
  for (const p of PANTALLAS_ADMIN.filter((x) => x.menu)) {
    const nombre = p.grupo ?? null
    const ultimo = resultado.at(-1)
    if (ultimo && ultimo.nombre === nombre) ultimo.pantallas.push(p)
    else resultado.push({ nombre, pantallas: [p] })
  }
  return resultado
}

const GRUPOS = grupos()

/** Administración: computador, con menú lateral. */
export function EstructuraAdmin() {
  return (
    <div className={estilos.admin}>
      <a href="#contenido" className="saltar-contenido">
        Saltar al contenido
      </a>
      <aside className={estilos.lateral}>
        <p className={estilos.marca}>Tienda Búho</p>
        <nav aria-label="Administración">
          {GRUPOS.map((g) => (
            <div key={g.nombre ?? 'principal'} className={estilos.grupo}>
              {g.nombre && <p className={estilos.tituloGrupo}>{g.nombre}</p>}
              <ul>
                {g.pantallas.map((p) => (
                  <li key={p.ruta}>
                    <NavLink
                      to={enlace('/admin', p.ruta)}
                      end={p.ruta === ''}
                      className={estilos.enlace}
                    >
                      {p.menu}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>
        <div className={estilos.usuario}>
          <MenuUsuario
            enlaces={[
              { a: '/caja', texto: 'Caja' },
              { a: '/', texto: 'Tienda' },
            ]}
          />
        </div>
      </aside>
      <main id="contenido" className={estilos.contenido} tabIndex={-1}>
        <Suspense fallback={<Cargando />}>
          <Outlet />
        </Suspense>
      </main>
    </div>
  )
}
