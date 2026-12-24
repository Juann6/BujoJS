import { isRouteErrorResponse, Link, useRouteError } from 'react-router'

import estilos from './PantallaPendiente.module.css'

/** Página no encontrada dentro de una aplicación. */
export function NoEncontrada() {
  return (
    <section className={estilos.pendiente}>
      <h1>No encontramos esta página</h1>
      <p className="muted">Revisa la dirección o vuelve al inicio.</p>
      <Link to="/">Ir al inicio</Link>
    </section>
  )
}

/** Si una pantalla falla al dibujarse, se muestra esto en vez de una pantalla en blanco. */
export function ErrorRuta() {
  const error = useRouteError()
  const noExiste = isRouteErrorResponse(error) && error.status === 404
  return (
    <main className={estilos.pendiente} style={{ margin: 24 }}>
      <h1>{noExiste ? 'No encontramos esta página' : 'Algo salió mal'}</h1>
      <p className="muted">
        {noExiste
          ? 'Revisa la dirección o vuelve al inicio.'
          : 'Recarga la página o vuelve al inicio.'}
      </p>
      <Link to="/">Ir al inicio</Link>
    </main>
  )
}
