import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router'

import {
  CLAVE_ADMIN,
  claveLista,
  claveProducto,
  nombreVariacion,
  useColoresAdmin,
  useTallasAdmin,
  useVariacionesDe,
  type VariacionAdmin,
} from '../../admin/api'
import { descargarPdf } from '../../api/archivos'
import { api, datos } from '../../api/cliente'
import { ErrorApi } from '../../api/errores'
import { Aviso } from '../../componentes/Aviso'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { Casilla } from '../../componentes/Casilla'
import estilos from '../../estilos/pantallas.module.css'
import { deCentavos, leerPesos } from '../../utilidades/dinero'
import { formatearPesos } from '../../utilidades/pesos'

type Resultado = { simulado: false; creadas: VariacionAdmin[]; omitidas: unknown[] }
const conStock = (r: Resultado) => r.creadas.filter((v) => (v.stock ?? 0) > 0)
const clave = (color: number, talla: number) => `${color}-${talla}`

/**
 * A20. Elegir colores y tallas y crear de una vez las combinaciones que faltan, con costo,
 * ganancia y stock inicial. Las que ya existen no se tocan; los SKU los asigna la API.
 */
export function VariacionesBloque() {
  const productoId = Number(useParams().id)
  const consultas = useQueryClient()
  const producto = useQuery({
    queryKey: claveProducto(productoId),
    queryFn: () =>
      datos(api.GET('/api/v1/productos/{id}/', { params: { path: { id: productoId } } })),
  })
  const colores = useColoresAdmin()
  const tallas = useTallasAdmin()
  const existentes = useVariacionesDe(productoId)
  const [elegidosColor, setElegidosColor] = useState<number[]>([])
  const [elegidasTalla, setElegidasTalla] = useState<number[]>([])
  const [stock, setStock] = useState<Record<string, string>>({})
  const [costo, setCosto] = useState('')
  const [ganancia, setGanancia] = useState('')
  const [imprimir, setImprimir] = useState(true)
  const [aviso, setAviso] = useState<string>()
  const [resultado, setResultado] = useState<Resultado | null>(null)

  const yaExiste = new Set((existentes.data ?? []).map((v) => clave(v.color, v.talla)))
  const combinaciones = elegidosColor.flatMap((c) =>
    elegidasTalla.map((t) => ({ color: c, talla: t })),
  )
  const nuevas = combinaciones.filter((x) => !yaExiste.has(clave(x.color, x.talla)))
  const unidades = nuevas.reduce((s, x) => s + (Number(stock[clave(x.color, x.talla)]) || 0), 0)
  const centavosCosto = leerPesos(costo)
  const margen = Number(ganancia.replace(',', '.'))
  const precioAprox =
    centavosCosto && ganancia && margen > 0 && margen < 100
      ? Math.round(centavosCosto / (1 - margen / 100))
      : null

  const nuevoColor = useMutation({
    mutationFn: (nombre: string) => datos(api.POST('/api/v1/colores/', { body: { nombre } })),
    onSuccess: (color) => {
      void consultas.invalidateQueries({ queryKey: claveLista('colores') })
      setElegidosColor((l) => [...l, color.id])
    },
  })
  const nuevaTalla = useMutation({
    mutationFn: (nombre: string) => datos(api.POST('/api/v1/tallas/', { body: { nombre } })),
    onSuccess: (talla) => {
      void consultas.invalidateQueries({ queryKey: claveLista('tallas') })
      setElegidasTalla((l) => [...l, talla.id])
    },
  })

  const crear = useMutation({
    mutationFn: async () => {
      const respuesta = (await datos(
        api.POST('/api/v1/productos/{id}/variaciones/generar/', {
          params: { path: { id: productoId } },
          body: {
            colores: elegidosColor,
            tallas: elegidasTalla,
            costo: deCentavos(centavosCosto ?? 0),
            ...(ganancia ? { porcentaje_ganancia: ganancia.replace(',', '.') } : {}),
            stock_inicial: nuevas.map((x) => ({
              ...x,
              stock: Number(stock[clave(x.color, x.talla)]) || 0,
            })),
          } as never,
        }),
      )) as unknown as Resultado
      return respuesta
    },
    onSuccess: (respuesta) => {
      void consultas.invalidateQueries({ queryKey: CLAVE_ADMIN })
      setResultado(respuesta)
      if (imprimir && conStock(respuesta).length > 0) etiquetas.mutate(conStock(respuesta))
    },
  })
  const etiquetas = useMutation({
    mutationFn: (variaciones: VariacionAdmin[]) =>
      descargarPdf(
        '/variaciones/etiquetas/',
        `etiquetas-${productoId}.pdf`,
        variaciones.map((v) => ({ variacion: v.id, copias: v.stock })),
      ),
  })

  function enviar(e: FormEvent) {
    e.preventDefault()
    if (nuevas.length === 0)
      return setAviso('Elige al menos un color y una talla que no existan todavía.')
    if (centavosCosto === null) return setAviso('Escribe el costo unitario.')
    setAviso(undefined)
    crear.mutate()
  }

  if (producto.isPending || colores.isPending || tallas.isPending || existentes.isPending)
    return <Cargando />
  const errorCarga = producto.error ?? colores.error ?? tallas.error ?? existentes.error
  if (errorCarga) return <AvisoError error={errorCarga} />
  const nombreColor = new Map((colores.data ?? []).map((c) => [c.id, c.nombre]))
  const nombreTalla = new Map((tallas.data ?? []).map((t) => [t.id, t.nombre]))

  if (resultado) {
    return (
      <div className={`${estilos.pagina} ${estilos.angosta}`}>
        <h1 className={estilos.titulo}>{resultado.creadas.length} variaciones creadas</h1>
        <Aviso tono="ok">
          {resultado.creadas.length} variaciones nuevas de {producto.data?.nombre}.
        </Aviso>
        {etiquetas.isPending && <Cargando texto="Preparando las etiquetas…" />}
        {etiquetas.isSuccess && <Aviso tono="ok">Las etiquetas se descargaron.</Aviso>}
        <AvisoError error={etiquetas.error} />
        {conStock(resultado).length > 0 && !etiquetas.isPending && (
          <Boton variante="secundario" onClick={() => etiquetas.mutate(conStock(resultado))}>
            {etiquetas.isSuccess ? 'Descargar otra vez' : 'Descargar etiquetas'}
          </Boton>
        )}
        <ul className={estilos.lineas}>
          {resultado.creadas.map((v) => (
            <li key={v.id} className={estilos.resultado}>
              <div>
                <span className={estilos.nombre}>{nombreVariacion(v)}</span>
                <span className={estilos.detalle}>
                  {v.sku} · stock {v.stock ?? 0} · {formatearPesos(v.precio_final)}
                </span>
              </div>
            </li>
          ))}
        </ul>
        <Link to={`/admin/productos/${productoId}`} className={estilos.enlaceBoton}>
          Volver al producto
        </Link>
      </div>
    )
  }

  const alternar = (lista: number[], id: number) =>
    lista.includes(id) ? lista.filter((x) => x !== id) : [...lista, id]

  return (
    <form className={estilos.pagina} onSubmit={enviar} noValidate>
      <Link to={`/admin/productos/${productoId}`}>← {producto.data?.nombre}</Link>
      <h1 className={estilos.titulo}>Crear variaciones en bloque</h1>
      <section className={estilos.tarjeta}>
        <fieldset className={estilos.chips}>
          <legend>1. Colores</legend>
          {(colores.data ?? []).map((c) => (
            <label key={c.id} className={estilos.chip}>
              <input
                type="checkbox"
                className="solo-lectores"
                checked={elegidosColor.includes(c.id)}
                onChange={() => setElegidosColor(alternar(elegidosColor, c.id))}
              />
              {c.codigo_hex && (
                <span className={estilos.muestra} style={{ background: c.codigo_hex }} />
              )}
              {c.nombre}
            </label>
          ))}
        </fieldset>
        <AgregarOpcion
          etiqueta="Nuevo color"
          cargando={nuevoColor.isPending}
          error={nuevoColor.error}
          alAgregar={(n) => nuevoColor.mutate(n)}
        />
      </section>
      <section className={estilos.tarjeta}>
        <fieldset className={estilos.chips}>
          <legend>2. Tallas</legend>
          {(tallas.data ?? []).map((t) => (
            <label key={t.id} className={estilos.chip}>
              <input
                type="checkbox"
                className="solo-lectores"
                checked={elegidasTalla.includes(t.id)}
                onChange={() => setElegidasTalla(alternar(elegidasTalla, t.id))}
              />
              {t.nombre}
            </label>
          ))}
        </fieldset>
        <AgregarOpcion
          etiqueta="Nueva talla"
          cargando={nuevaTalla.isPending}
          error={nuevaTalla.error}
          alAgregar={(n) => nuevaTalla.mutate(n)}
        />
      </section>
      {combinaciones.length > 0 && (
        <section className={estilos.tarjeta} aria-label="Stock inicial">
          <h2 className={estilos.subtitulo}>3. Stock inicial de cada combinación</h2>
          <div style={{ overflowX: 'auto' }}>
            <table className={estilos.rejilla}>
              <caption className="solo-lectores">Stock inicial por color y talla</caption>
              <thead>
                <tr>
                  <th scope="col">Color</th>
                  {elegidasTalla.map((t) => (
                    <th key={t} scope="col">
                      {nombreTalla.get(t)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {elegidosColor.map((c) => (
                  <tr key={c}>
                    <th scope="row">{nombreColor.get(c)}</th>
                    {elegidasTalla.map((t) =>
                      yaExiste.has(clave(c, t)) ? (
                        <td key={t} className={estilos.existe}>
                          Ya existe
                        </td>
                      ) : (
                        <td key={t}>
                          <input
                            aria-label={`Stock de ${nombreColor.get(c)} talla ${nombreTalla.get(t)}`}
                            inputMode="numeric"
                            placeholder="0"
                            value={stock[clave(c, t)] ?? ''}
                            onChange={(e) =>
                              setStock({
                                ...stock,
                                [clave(c, t)]: e.target.value.replace(/\D/g, ''),
                              })
                            }
                          />
                        </td>
                      ),
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className={estilos.ayuda}>
            Deja 0 si todavía no tienes unidades; luego entran con una compra.
          </p>
        </section>
      )}
      <section className={estilos.tarjeta}>
        <h2 className={estilos.subtitulo}>4. Costo y ganancia para todas</h2>
        <div className={estilos.filtros}>
          <Campo
            etiqueta="Costo unitario (sin IVA)"
            inputMode="numeric"
            value={costo}
            onChange={(e) => setCosto(e.target.value)}
            error={crear.error instanceof ErrorApi ? crear.error.errorDe('costo') : undefined}
          />
          <Campo
            etiqueta="Porcentaje de ganancia"
            inputMode="decimal"
            value={ganancia}
            onChange={(e) => setGanancia(e.target.value)}
            ayuda="Vacío = el de la configuración."
          />
        </div>
        {precioAprox !== null && (
          <p className={estilos.ayuda}>
            Precio aproximado: {formatearPesos(deCentavos(precioAprox))} sin IVA, antes del
            redondeo.
          </p>
        )}
        <p role="status">
          Se crearán <strong>{nuevas.length} variaciones</strong> con {unidades} unidades en total.
          {combinaciones.length > nuevas.length &&
            ` Las ${combinaciones.length - nuevas.length} que ya existen no se tocan.`}{' '}
          Los SKU se asignan solos.
        </p>
        <Casilla
          etiqueta="Descargar las etiquetas al terminar"
          checked={imprimir}
          onChange={(e) => setImprimir(e.target.checked)}
        />
        {aviso && <AvisoError error={aviso} />}
        <AvisoError error={crear.error} />
        <Boton
          type="submit"
          tamano="grande"
          cargando={crear.isPending}
          disabled={nuevas.length === 0}
        >
          Crear {nuevas.length} variaciones
        </Boton>
      </section>
    </form>
  )
}

function AgregarOpcion({
  etiqueta,
  cargando,
  error,
  alAgregar,
}: {
  etiqueta: string
  cargando: boolean
  error: unknown
  alAgregar: (nombre: string) => void
}) {
  const [nombre, setNombre] = useState('')
  return (
    <div className={estilos.enLinea}>
      <Campo
        etiqueta={etiqueta}
        value={nombre}
        onChange={(e) => setNombre(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter') {
            e.preventDefault()
            if (nombre.trim()) {
              alAgregar(nombre.trim())
              setNombre('')
            }
          }
        }}
        error={error instanceof ErrorApi ? error.detail : undefined}
      />
      <Boton
        variante="secundario"
        cargando={cargando}
        disabled={!nombre.trim()}
        onClick={() => {
          alAgregar(nombre.trim())
          setNombre('')
        }}
      >
        Agregar
      </Boton>
    </div>
  )
}
