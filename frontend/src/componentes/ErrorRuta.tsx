import { isRouteErrorResponse, Link, useRouteError } from 'react-router'

import { Boton } from './Boton'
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

/** La parte de la aplicación que se descarga aparte (caja, administración) no llegó. */
function esFalloDeDescarga(error: unknown): boolean {
  return (
    error instanceof Error &&
    /dynamically imported module|Importing a module script failed|error loading dynamically|Unable to preload/i.test(
      error.message,
    )
  )
}

/** Si una pantalla falla al dibujarse, se muestra esto en vez de una pantalla en blanco. */
export function ErrorRuta() {
  const error = useRouteError()
  const noExiste = isRouteErrorResponse(error) && error.status === 404
  if (esFalloDeDescarga(error)) {
    return (
      <main className={estilos.pendiente} style={{ margin: 24 }}>
        <h1>No pudimos cargar esta pantalla</h1>
        <p className="muted">
          {navigator.onLine
            ? 'Puede que la tienda se haya actualizado. Recarga la página para traer la versión nueva.'
            : 'No hay conexión a internet. Cuando vuelva, recarga la página.'}
        </p>
        <Boton onClick={() => window.location.reload()}>Recargar la página</Boton>
        <Link to="/">Ir al inicio</Link>
      </main>
    )
  }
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
