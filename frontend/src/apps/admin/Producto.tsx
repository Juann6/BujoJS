import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Layers, Plus } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'

import {
  CLAVE_ADMIN,
  claveProducto,
  claveVariacionesDe,
  useCategoriasAdmin,
  useColoresAdmin,
  useTallasAdmin,
  useVariacionesDe,
  type Imagen,
  type ProductoDetalleAdmin,
  type VariacionAdmin,
} from '../../admin/api'
import { enviarFormulario } from '../../api/archivos'
import { api, datos } from '../../api/cliente'
import { ErrorApi } from '../../api/errores'
import { AreaTexto } from '../../componentes/AreaTexto'
import { Aviso } from '../../componentes/Aviso'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { Casilla } from '../../componentes/Casilla'
import { Selector } from '../../componentes/Selector'
import { Tabla, type Columna } from '../../componentes/Tabla'
import estilos from '../../estilos/pantallas.module.css'
import { urlImagen } from '../../tienda/api'
import { formatearPesos } from '../../utilidades/pesos'

/**
 * A3. Crear o editar un producto, sus fotos y sus variaciones.
 * `?codigo=` llega desde «Recibir compra» cuando se escanea un código desconocido:
 * abre el formulario de variación con ese código de barras.
 */
export function Producto() {
  const { id } = useParams()
  const nuevo = id === 'nuevo'
  const productoId = nuevo ? null : Number(id)
  const producto = useQuery({
    queryKey: claveProducto(productoId ?? 0),
    queryFn: () =>
      datos(api.GET('/api/v1/productos/{id}/', { params: { path: { id: productoId ?? 0 } } })),
    enabled: productoId !== null,
  })

  if (!nuevo && (productoId === null || !Number.isInteger(productoId))) {
    return <AvisoError error="Producto no válido." />
  }
  if (!nuevo && producto.isPending) return <Cargando />
  if (!nuevo && producto.isError) {
    return <AvisoError error={producto.error} reintentar={() => void producto.refetch()} />
  }

  return (
    <div className={estilos.pagina}>
      <Link to="/admin/productos">← Productos</Link>
      <FormularioProducto key={producto.data?.id ?? 'nuevo'} inicial={producto.data ?? null} />
      {productoId !== null && (
        <>
          <Fotos productoId={productoId} />
          <Variaciones productoId={productoId} />
        </>
      )}
    </div>
  )
}

function FormularioProducto({ inicial }: { inicial: ProductoDetalleAdmin | null }) {
  const consultas = useQueryClient()
  const navegar = useNavigate()
  const [busqueda] = useSearchParams()
  const categorias = useCategoriasAdmin()
  const [nombre, setNombre] = useState(inicial?.nombre ?? '')
  const [categoria, setCategoria] = useState(inicial?.categoria ? String(inicial.categoria.id) : '')
  const [descripcion, setDescripcion] = useState(inicial?.descripcion ?? '')
  const [activo, setActivo] = useState(inicial?.activo ?? true)
  const [destacado, setDestacado] = useState(inicial?.es_destacado ?? false)
  const [aplicaIva, setAplicaIva] = useState(inicial?.aplica_iva ?? true)
  const [guardado, setGuardado] = useState(false)

  const guardar = useMutation({
    mutationFn: () => {
      const cuerpo = {
        nombre: nombre.trim(),
        descripcion,
        categoria: categoria ? Number(categoria) : null,
        activo,
        es_destacado: destacado,
        aplica_iva: aplicaIva,
      }
      return inicial
        ? datos(
            api.PATCH('/api/v1/productos/{id}/', {
              params: { path: { id: inicial.id } },
              body: cuerpo,
            }),
          )
        : datos(api.POST('/api/v1/productos/', { body: cuerpo }))
    },
    onSuccess: (producto) => {
      void consultas.invalidateQueries({ queryKey: CLAVE_ADMIN })
      setGuardado(true)
      if (!inicial) {
        const resto = busqueda.toString()
        void navegar(`/admin/productos/${producto.id}${resto ? `?${resto}` : ''}`, {
          replace: true,
        })
      }
    },
  })

  function enviar(evento: FormEvent) {
    evento.preventDefault()
    setGuardado(false)
    guardar.mutate()
  }

  const errorCampo = (campo: string) =>
    guardar.error instanceof ErrorApi ? guardar.error.errorDe(campo) : undefined

  return (
    <form className={estilos.formulario} onSubmit={enviar} noValidate>
      <div className={estilos.encabezado}>
        <h1 className={estilos.titulo}>{inicial ? inicial.nombre : 'Nuevo producto'}</h1>
        <div className={estilos.acciones}>
          {inicial?.activo && (
            <Link to={`/producto/${inicial.id}`} target="_blank" rel="noreferrer">
              Ver en la tienda
            </Link>
          )}
          <Boton type="submit" cargando={guardar.isPending}>
            {inicial ? 'Guardar cambios' : 'Crear producto'}
          </Boton>
        </div>
      </div>
      <AvisoError error={guardar.error} />
      {guardado && <Aviso tono="ok">Cambios guardados.</Aviso>}
      <div className={`${estilos.tarjeta} ${estilos.formulario}`}>
        <Campo
          etiqueta="Nombre"
          value={nombre}
          onChange={(e) => setNombre(e.target.value)}
          error={errorCampo('nombre')}
          required
        />
        <Selector
          etiqueta="Categoría"
          vacia="Sin categoría"
          opciones={(categorias.data ?? []).map((c) => ({ valor: String(c.id), texto: c.nombre }))}
          value={categoria}
          onChange={(e) => setCategoria(e.target.value)}
        />
        <AreaTexto
          etiqueta="Descripción"
          value={descripcion}
          onChange={(e) => setDescripcion(e.target.value)}
        />
        <Casilla
          etiqueta="Activo en la tienda"
          checked={activo}
          onChange={(e) => setActivo(e.target.checked)}
          ayuda="Un producto inactivo no se ve en la tienda ni se puede vender."
        />
        <Casilla
          etiqueta="Destacado en el inicio"
          checked={destacado}
          onChange={(e) => setDestacado(e.target.checked)}
        />
        <Casilla
          etiqueta="Lleva IVA"
          checked={aplicaIva}
          onChange={(e) => setAplicaIva(e.target.checked)}
          ayuda="Solo el administrador decide si el producto lleva IVA. La tarifa de cada variación se cambia en su precio."
        />
      </div>
    </form>
  )
}

function Fotos({ productoId }: { productoId: number }) {
  const consultas = useQueryClient()
  const clave = ['admin', 'imagenes', productoId] as const
  const imagenes = useQuery({
    queryKey: clave,
    queryFn: () =>
      datos(
        api.GET('/api/v1/imagenes/', { params: { query: { producto: productoId, tamano: 50 } } }),
      ),
    select: (p) => p.results,
  })
  const refrescar = () => {
    void consultas.invalidateQueries({ queryKey: clave })
    void consultas.invalidateQueries({ queryKey: claveProducto(productoId) })
  }
  const subir = useMutation({
    mutationFn: (archivo: File) => {
      const formulario = new FormData()
      formulario.append('producto', String(productoId))
      formulario.append('imagen', archivo)
      formulario.append('principal', String((imagenes.data ?? []).length === 0))
      return enviarFormulario<Imagen>('/imagenes/', formulario)
    },
    onSuccess: refrescar,
  })
  const cambiar = useMutation({
    mutationFn: ({ imagen, accion }: { imagen: Imagen; accion: 'principal' | 'quitar' }) =>
      accion === 'quitar'
        ? datos(api.DELETE('/api/v1/imagenes/{id}/', { params: { path: { id: imagen.id } } }))
        : datos(
            api.PATCH('/api/v1/imagenes/{id}/', {
              params: { path: { id: imagen.id } },
              body: { principal: true },
            }),
          ),
    onSuccess: refrescar,
  })
  const lista = [...(imagenes.data ?? [])].sort((a, b) => Number(b.principal) - Number(a.principal))

  return (
    <section className={estilos.tarjeta} aria-label="Fotos">
      <h2 className={estilos.subtitulo}>Fotos (la principal se ve primero)</h2>
      <AvisoError error={imagenes.error ?? subir.error ?? cambiar.error} />
      <div className={estilos.fotos}>
        {lista.map((imagen, i) => (
          <figure key={imagen.id} className={estilos.foto}>
            <img src={urlImagen(imagen.imagen) ?? ''} alt={`Foto ${i + 1}`} />
            <figcaption className={estilos.acciones}>
              {imagen.principal ? (
                <span className={estilos.ayuda}>Principal</span>
              ) : (
                <Boton
                  variante="secundario"
                  onClick={() => cambiar.mutate({ imagen, accion: 'principal' })}
                >
                  Principal
                </Boton>
              )}
              <Boton
                variante="secundario"
                aria-label={`Quitar foto ${i + 1}`}
                onClick={() => cambiar.mutate({ imagen, accion: 'quitar' })}
              >
                Quitar
              </Boton>
            </figcaption>
          </figure>
        ))}
      </div>
      <label className={estilos.enlaceSecundario}>
        <Plus size={18} aria-hidden /> {subir.isPending ? 'Subiendo…' : 'Subir foto'}
        <input
          type="file"
          accept="image/*"
          className="solo-lectores"
          disabled={subir.isPending}
          onChange={(e) => {
            const archivo = e.target.files?.[0]
            if (archivo) subir.mutate(archivo)
            e.target.value = ''
          }}
        />
      </label>
    </section>
  )
}

function Variaciones({ productoId }: { productoId: number }) {
  const [busqueda] = useSearchParams()
  const codigo = busqueda.get('codigo') ?? ''
  const compra = busqueda.get('compra')
  const variaciones = useVariacionesDe(productoId)
  const [agregando, setAgregando] = useState(Boolean(codigo))
  const [creada, setCreada] = useState<VariacionAdmin | null>(null)

  const columnas: Columna<VariacionAdmin>[] = [
    {
      clave: 'sku',
      titulo: 'SKU',
      celda: (v) => <Link to={`/admin/variaciones/${v.id}`}>{v.sku}</Link>,
    },
    { clave: 'color', titulo: 'Color', celda: (v) => v.color_nombre },
    { clave: 'talla', titulo: 'Talla', celda: (v) => v.talla_nombre },
    { clave: 'stock', titulo: 'Stock', alinear: 'num', celda: (v) => v.stock ?? 0 },
    { clave: 'disponibles', titulo: 'Disponibles', alinear: 'num', celda: (v) => v.disponibles },
    {
      clave: 'costo',
      titulo: 'Costo prom.',
      alinear: 'num',
      celda: (v) => formatearPesos(v.costo_promedio),
    },
    {
      clave: 'ganancia',
      titulo: '% ganancia',
      alinear: 'num',
      celda: (v) => `${Number(v.porcentaje_ganancia ?? 0)} %`,
    },
    {
      clave: 'precio',
      titulo: 'Precio final',
      alinear: 'num',
      celda: (v) => formatearPesos(v.precio_final),
    },
  ]

  return (
    <section className={estilos.tarjeta} aria-label="Variaciones">
      <div className={estilos.encabezado}>
        <h2 className={estilos.subtitulo}>Variaciones</h2>
        <div className={estilos.acciones}>
          <Link
            to={`/admin/productos/${productoId}/variaciones`}
            className={estilos.enlaceSecundario}
          >
            <Layers size={18} aria-hidden /> Variaciones en bloque
          </Link>
          <Boton
            variante="secundario"
            icono={<Plus size={18} aria-hidden />}
            aria-expanded={agregando}
            onClick={() => setAgregando(!agregando)}
          >
            Agregar variación
          </Boton>
        </div>
      </div>
      {creada && (
        <Aviso tono="ok">
          Variación {creada.sku} creada.{' '}
          {compra && (
            <Link to={`/admin/compras/${compra}/recibir`}>Volver a la compra N.º {compra}</Link>
          )}
        </Aviso>
      )}
      {agregando && (
        <NuevaVariacion
          productoId={productoId}
          codigoInicial={codigo}
          alCrear={(v) => {
            setCreada(v)
            setAgregando(false)
          }}
        />
      )}
      <AvisoError error={variaciones.error} />
      {variaciones.isPending ? (
        <Cargando />
      ) : (
        <Tabla
          titulo="Variaciones del producto"
          columnas={columnas}
          filas={variaciones.data ?? []}
          claveFila={(v) => v.id}
          vacio="Este producto todavía no tiene variaciones."
        />
      )}
    </section>
  )
}

function NuevaVariacion({
  productoId,
  codigoInicial,
  alCrear,
}: {
  productoId: number
  codigoInicial: string
  alCrear: (v: VariacionAdmin) => void
}) {
  const consultas = useQueryClient()
  const colores = useColoresAdmin()
  const tallas = useTallasAdmin()
  const [color, setColor] = useState('')
  const [talla, setTalla] = useState('')
  const [costo, setCosto] = useState('')
  const [ganancia, setGanancia] = useState('')
  const [iva, setIva] = useState('19')
  const [stock, setStock] = useState('0')
  const [codigoBarras, setCodigoBarras] = useState(codigoInicial)
  const crear = useMutation({
    mutationFn: async () => {
      const cuerpo = {
        producto: productoId,
        color: Number(color),
        talla: Number(talla),
        precio_compra: costo.replace(/\./g, '').replace(',', '.') || '0',
        iva_porcentaje: iva || '0',
        stock: Number(stock) || 0,
        ...(ganancia ? { porcentaje_ganancia: ganancia.replace(',', '.') } : {}),
        ...(codigoBarras.trim() ? { codigo_barras: codigoBarras.trim() } : {}),
      }
      // El esquema declara el cuerpo de vendedor; un administrador envía los campos de VariacionAdmin.
      const creada = await datos(api.POST('/api/v1/variaciones/', { body: cuerpo as never }))
      return creada as unknown as VariacionAdmin
    },
    onSuccess: (v) => {
      void consultas.invalidateQueries({ queryKey: claveVariacionesDe(productoId) })
      void consultas.invalidateQueries({ queryKey: claveProducto(productoId) })
      alCrear(v)
    },
  })
  const error = (campo: string) =>
    crear.error instanceof ErrorApi ? crear.error.errorDe(campo) : undefined

  return (
    <form
      className={estilos.formDescuento}
      onSubmit={(e) => {
        e.preventDefault()
        crear.mutate()
      }}
      noValidate
      aria-label="Nueva variación"
    >
      <Selector
        etiqueta="Color"
        vacia="Elige"
        value={color}
        onChange={(e) => setColor(e.target.value)}
        opciones={(colores.data ?? []).map((c) => ({ valor: String(c.id), texto: c.nombre }))}
        error={error('color')}
      />
      <Selector
        etiqueta="Talla"
        vacia="Elige"
        value={talla}
        onChange={(e) => setTalla(e.target.value)}
        opciones={(tallas.data ?? []).map((t) => ({ valor: String(t.id), texto: t.nombre }))}
        error={error('talla')}
      />
      <Campo
        etiqueta="Costo unitario (sin IVA)"
        inputMode="numeric"
        value={costo}
        onChange={(e) => setCosto(e.target.value)}
        error={error('precio_compra')}
      />
      <Campo
        etiqueta="% de ganancia"
        inputMode="decimal"
        value={ganancia}
        onChange={(e) => setGanancia(e.target.value)}
        ayuda="Vacío = el de la configuración."
        error={error('porcentaje_ganancia')}
      />
      <Campo
        etiqueta="% de IVA"
        inputMode="decimal"
        value={iva}
        onChange={(e) => setIva(e.target.value)}
        error={error('iva_porcentaje')}
      />
      <Campo
        etiqueta="Stock inicial"
        inputMode="numeric"
        value={stock}
        onChange={(e) => setStock(e.target.value.replace(/\D/g, ''))}
        error={error('stock')}
      />
      <Campo
        etiqueta="Código de barras (opcional)"
        value={codigoBarras}
        onChange={(e) => setCodigoBarras(e.target.value)}
        ayuda="Vacío = se usa el SKU."
        error={error('codigo_barras')}
      />
      <AvisoError error={crear.error} />
      <div className={estilos.acciones}>
        <Boton type="submit" cargando={crear.isPending}>
          Crear variación
        </Boton>
      </div>
    </form>
  )
}
