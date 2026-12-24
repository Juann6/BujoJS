import { Search } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'

import { AvisoError } from '../../componentes/AvisoError'
import { Cargando } from '../../componentes/Cargando'
import { useCategorias, useProductos } from '../../tienda/api'
import { Rejilla } from './componentes/TarjetaProducto'
import t from './componentes/Tienda.module.css'
import estilos from './Inicio.module.css'

/** T1: buscador, categorías, destacados y lo más nuevo. */
export function Inicio() {
  const navegar = useNavigate()
  const [busqueda, setBusqueda] = useState('')
  const categorias = useCategorias()
  const destacados = useProductos({ destacado: true }, 8)
  const nuevos = useProductos({ ordering: '-fecha_creacion' }, 8)

  return (
    <div className={t.pagina}>
      <h1 className="solo-lectores">Inicio</h1>
      <form
        role="search"
        className={estilos.buscador}
        onSubmit={(e) => {
          e.preventDefault()
          const texto = busqueda.trim()
          navegar(texto ? `/catalogo?${new URLSearchParams({ q: texto }).toString()}` : '/catalogo')
        }}
      >
        <label htmlFor="buscar-inicio" className="solo-lectores">
          Buscar productos
        </label>
        <input
          id="buscar-inicio"
          type="search"
          placeholder="Buscar en la tienda"
          value={busqueda}
          onChange={(e) => setBusqueda(e.target.value)}
          enterKeyHint="search"
        />
        <button type="submit" aria-label="Buscar">
          <Search size={20} aria-hidden="true" />
        </button>
      </form>

      <section className={estilos.portada} aria-labelledby="titulo-portada">
        <p className={estilos.antetitulo}>Lo nuevo</p>
        <h2 id="titulo-portada">Prendas recién llegadas a Tienda Búho</h2>
        <Link to="/catalogo?orden=nuevos" className={estilos.enlacePortada}>
          Ver lo nuevo →
        </Link>
      </section>

      {categorias.data && categorias.data.length > 0 && (
        <section className={t.seccion} aria-labelledby="titulo-categorias">
          <h2 id="titulo-categorias" className={estilos.subtitulo}>
            Categorías
          </h2>
          <ul className={estilos.categorias}>
            {categorias.data.map((c) => (
              <li key={c.id}>
                <Link to={`/catalogo?${new URLSearchParams({ categoria: c.slug }).toString()}`}>
                  {c.nombre}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      <Vitrina
        titulo="Destacados"
        id="destacados"
        consulta={destacados}
        verTodo="/catalogo"
        vacio="Pronto tendremos productos destacados."
      />
      <Vitrina
        titulo="Lo más nuevo"
        id="nuevos"
        consulta={nuevos}
        verTodo="/catalogo?orden=nuevos"
        vacio="Todavía no hay productos en la tienda."
      />
    </div>
  )
}

function Vitrina({
  titulo,
  id,
  consulta,
  verTodo,
  vacio,
}: {
  titulo: string
  id: string
  consulta: ReturnType<typeof useProductos>
  verTodo: string
  vacio: string
}) {
  return (
    <section className={t.seccion} aria-labelledby={`titulo-${id}`}>
      <div className={t.cabeceraSeccion}>
        <h2 id={`titulo-${id}`}>{titulo}</h2>
        <Link to={verTodo}>Ver todo</Link>
      </div>
      {consulta.isPending ? (
        <Cargando />
      ) : consulta.isError ? (
        <AvisoError error={consulta.error} reintentar={() => void consulta.refetch()} />
      ) : consulta.data.results.length === 0 ? (
        <p className="muted">{vacio}</p>
      ) : (
        <Rejilla productos={consulta.data.results} />
      )}
    </section>
  )
}
