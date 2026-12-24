import { SlidersHorizontal, X } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router'

import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Cargando } from '../../componentes/Cargando'
import { Selector } from '../../componentes/Selector'
import { useCatalogo, useCategorias, useColores, useTallas } from '../../tienda/api'
import { filtrosDesdeUrl, ORDENES, POR_PAGINA } from '../../tienda/filtros'
import { formatearPesos } from '../../utilidades/pesos'
import estilos from './Catalogo.module.css'
import { Rejilla } from './componentes/TarjetaProducto'
import t from './componentes/Tienda.module.css'

/** T2: catálogo con búsqueda, filtros, orden y «Ver más productos». */
export function Catalogo() {
  const [parametros, setParametros] = useSearchParams()
  const filtros = filtrosDesdeUrl(parametros)
  const catalogo = useCatalogo(filtros, POR_PAGINA)
  const categorias = useCategorias()
  const tallas = useTallas()
  const colores = useColores()

  const cambiar = (cambios: Record<string, string | null>) => {
    const nuevos = new URLSearchParams(parametros)
    for (const [clave, valor] of Object.entries(cambios)) {
      if (valor) nuevos.set(clave, valor)
      else nuevos.delete(clave)
    }
    setParametros(nuevos, { replace: true })
  }

  const categoria = categorias.data?.find((c) => c.slug === parametros.get('categoria'))
  const talla = tallas.data?.find((x) => String(x.id) === parametros.get('talla'))
  const color = colores.data?.find((x) => String(x.id) === parametros.get('color'))
  const productos = catalogo.data?.pages.flatMap((p) => p.results) ?? []
  const total = catalogo.data?.pages[0]?.count

  const activos: { clave: string[]; texto: string }[] = []
  if (filtros.search) activos.push({ clave: ['q'], texto: `«${filtros.search}»` })
  if (categoria) activos.push({ clave: ['categoria'], texto: categoria.nombre })
  if (talla) activos.push({ clave: ['talla'], texto: `Talla: ${talla.nombre}` })
  if (color) activos.push({ clave: ['color'], texto: `Color: ${color.nombre}` })
  if (filtros.precio_min !== undefined || filtros.precio_max !== undefined) {
    const desde = filtros.precio_min !== undefined ? formatearPesos(filtros.precio_min) : null
    const hasta = filtros.precio_max !== undefined ? formatearPesos(filtros.precio_max) : null
    activos.push({
      clave: ['min', 'max'],
      texto: desde && hasta ? `${desde} a ${hasta}` : desde ? `Desde ${desde}` : `Hasta ${hasta}`,
    })
  }
  if (filtros.disponible) activos.push({ clave: ['disponibles'], texto: 'Solo disponibles' })

  const titulo = filtros.search
    ? `Resultados para «${filtros.search}»`
    : (categoria?.nombre ?? 'Catálogo')

  return (
    <div className={t.pagina}>
      <div className={t.cabeceraSeccion}>
        <h1 className={t.tituloPagina}>{titulo}</h1>
        {total !== undefined && (
          <span className="muted" aria-live="polite">
            {total === 1 ? '1 producto' : `${total} productos`}
          </span>
        )}
      </div>

      <Buscador
        key={parametros.get('q') ?? ''}
        inicial={parametros.get('q') ?? ''}
        alBuscar={(q) => cambiar({ q })}
      />

      {activos.length > 0 && (
        <ul className={estilos.activos} aria-label="Filtros aplicados">
          {activos.map((a) => (
            <li key={a.clave.join()}>
              <button
                type="button"
                className={estilos.chipActivo}
                onClick={() => cambiar(Object.fromEntries(a.clave.map((k) => [k, null])))}
              >
                {a.texto}
                <X size={14} aria-hidden="true" />
                <span className="solo-lectores">(quitar)</span>
              </button>
            </li>
          ))}
        </ul>
      )}

      <details className={estilos.filtros}>
        <summary>
          <SlidersHorizontal size={18} aria-hidden="true" />
          Filtros y orden
        </summary>
        <div className={estilos.panel}>
          <Selector
            etiqueta="Categoría"
            vacia="Todas"
            value={parametros.get('categoria') ?? ''}
            opciones={(categorias.data ?? []).map((c) => ({ valor: c.slug, texto: c.nombre }))}
            onChange={(e) => cambiar({ categoria: e.target.value || null })}
          />
          <Selector
            etiqueta="Talla"
            vacia="Todas"
            value={parametros.get('talla') ?? ''}
            opciones={(tallas.data ?? []).map((x) => ({ valor: String(x.id), texto: x.nombre }))}
            onChange={(e) => cambiar({ talla: e.target.value || null })}
          />
          <Selector
            etiqueta="Color"
            vacia="Todos"
            value={parametros.get('color') ?? ''}
            opciones={(colores.data ?? []).map((x) => ({ valor: String(x.id), texto: x.nombre }))}
            onChange={(e) => cambiar({ color: e.target.value || null })}
          />
          <Selector
            etiqueta="Ordenar por"
            value={parametros.get('orden') ?? ''}
            opciones={Object.entries(ORDENES).map(([valor, o]) => ({ valor, texto: o.texto }))}
            onChange={(e) => cambiar({ orden: e.target.value || null })}
          />
          <RangoPrecio
            key={`${parametros.get('min')}-${parametros.get('max')}`}
            min={parametros.get('min') ?? ''}
            max={parametros.get('max') ?? ''}
            alAplicar={(min, max) => cambiar({ min, max })}
          />
          <label className={estilos.casilla}>
            <input
              type="checkbox"
              checked={parametros.get('disponibles') === '1'}
              onChange={(e) => cambiar({ disponibles: e.target.checked ? '1' : null })}
            />
            Solo disponibles
          </label>
        </div>
      </details>

      {catalogo.isPending ? (
        <Cargando texto="Cargando productos…" />
      ) : catalogo.isError ? (
        <AvisoError error={catalogo.error} reintentar={() => void catalogo.refetch()} />
      ) : productos.length === 0 ? (
        <div className={t.vacio}>
          <p>No encontramos productos con estos filtros.</p>
          {activos.length > 0 && (
            <Boton variante="secundario" onClick={() => setParametros({}, { replace: true })}>
              Quitar los filtros
            </Boton>
          )}
        </div>
      ) : (
        <>
          <Rejilla productos={productos} />
          {catalogo.hasNextPage && (
            <Boton
              variante="secundario"
              anchoCompleto
              cargando={catalogo.isFetchingNextPage}
              onClick={() => void catalogo.fetchNextPage()}
            >
              Ver más productos
            </Boton>
          )}
        </>
      )}
    </div>
  )
}

function Buscador({
  inicial,
  alBuscar,
}: {
  inicial: string
  alBuscar: (q: string | null) => void
}) {
  const [texto, setTexto] = useState(inicial)
  return (
    <form
      role="search"
      className={estilos.buscador}
      onSubmit={(e) => {
        e.preventDefault()
        alBuscar(texto.trim() || null)
      }}
    >
      <label htmlFor="buscar-catalogo" className="solo-lectores">
        Buscar productos
      </label>
      <input
        id="buscar-catalogo"
        type="search"
        placeholder="Buscar en la tienda"
        value={texto}
        onChange={(e) => setTexto(e.target.value)}
        enterKeyHint="search"
      />
      <Boton type="submit" variante="secundario">
        Buscar
      </Boton>
    </form>
  )
}

function RangoPrecio({
  min,
  max,
  alAplicar,
}: {
  min: string
  max: string
  alAplicar: (min: string | null, max: string | null) => void
}) {
  const [desde, setDesde] = useState(min)
  const [hasta, setHasta] = useState(max)
  const aplicar = (e: FormEvent) => {
    e.preventDefault()
    const limpio = (v: string) => (v.replace(/\D/g, '') ? v.replace(/\D/g, '') : null)
    alAplicar(limpio(desde), limpio(hasta))
  }
  return (
    <form className={estilos.rango} onSubmit={aplicar} aria-label="Precio">
      <fieldset>
        <legend>Precio (pesos)</legend>
        <div className={estilos.rangoCampos}>
          <label>
            <span className="solo-lectores">Precio mínimo</span>
            <input
              inputMode="numeric"
              placeholder="Mínimo"
              value={desde}
              onChange={(e) => setDesde(e.target.value)}
            />
          </label>
          <span aria-hidden="true">–</span>
          <label>
            <span className="solo-lectores">Precio máximo</span>
            <input
              inputMode="numeric"
              placeholder="Máximo"
              value={hasta}
              onChange={(e) => setHasta(e.target.value)}
            />
          </label>
          <Boton type="submit" variante="secundario">
            Aplicar
          </Boton>
        </div>
      </fieldset>
    </form>
  )
}
