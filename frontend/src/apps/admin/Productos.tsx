import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'

import { useCategoriasAdmin, type ProductoAdmin } from '../../admin/api'
import { api, datos } from '../../api/cliente'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { Selector } from '../../componentes/Selector'
import { Tabla, type Columna } from '../../componentes/Tabla'
import estilos from '../../estilos/pantallas.module.css'
import { formatearPesos } from '../../utilidades/pesos'

const POR_PAGINA = 50
type Estado = '' | 'activos' | 'inactivos'

/** A2. Productos activos e inactivos, con búsqueda y filtros. */
export function Productos() {
  const [buscar, setBuscar] = useState('')
  const [categoria, setCategoria] = useState('')
  const [estado, setEstado] = useState<Estado>('')
  const [pagina, setPagina] = useState(1)
  const categorias = useCategoriasAdmin()
  const productos = useQuery({
    queryKey: ['admin', 'productos', buscar, categoria, pagina],
    queryFn: () =>
      datos(
        api.GET('/api/v1/productos/', {
          params: {
            query: {
              search: buscar || undefined,
              categoria: categoria ? Number(categoria) : undefined,
              pagina,
              tamano: POR_PAGINA,
            },
          },
        }),
      ),
    placeholderData: keepPreviousData,
  })
  // La API no filtra por estado: se filtra la página que llegó.
  const filas = (productos.data?.results ?? []).filter(
    (p) => estado === '' || p.activo === (estado === 'activos'),
  )
  const total = productos.data?.count ?? 0

  const columnas: Columna<ProductoAdmin>[] = [
    {
      clave: 'nombre',
      titulo: 'Producto',
      celda: (p) => <Link to={`/admin/productos/${p.id}`}>{p.nombre}</Link>,
    },
    { clave: 'categoria', titulo: 'Categoría', celda: (p) => p.categoria?.nombre ?? '—' },
    {
      clave: 'precio',
      titulo: 'Precio desde',
      alinear: 'num',
      celda: (p) => formatearPesos(p.precio_desde),
    },
    { clave: 'disponible', titulo: 'Disponible', celda: (p) => (p.disponible ? 'Sí' : 'Agotado') },
    { clave: 'iva', titulo: 'IVA', celda: (p) => (p.aplica_iva ? 'Lleva IVA' : 'Sin IVA') },
    { clave: 'estado', titulo: 'Estado', celda: (p) => (p.activo ? 'Activo' : 'Inactivo') },
  ]

  return (
    <div className={estilos.pagina}>
      <div className={estilos.encabezado}>
        <h1 className={estilos.titulo}>Productos</h1>
        <Link to="/admin/productos/nuevo" className={estilos.enlaceBoton}>
          <Plus size={18} aria-hidden /> Nuevo producto
        </Link>
      </div>
      <div className={estilos.filtros}>
        <Campo
          etiqueta="Buscar"
          type="search"
          value={buscar}
          onChange={(e) => {
            setBuscar(e.target.value)
            setPagina(1)
          }}
        />
        <Selector
          etiqueta="Categoría"
          vacia="Todas las categorías"
          opciones={(categorias.data ?? []).map((c) => ({ valor: String(c.id), texto: c.nombre }))}
          value={categoria}
          onChange={(e) => {
            setCategoria(e.target.value)
            setPagina(1)
          }}
        />
        <Selector
          etiqueta="Estado"
          opciones={[
            { valor: '', texto: 'Todos' },
            { valor: 'activos', texto: 'Activos' },
            { valor: 'inactivos', texto: 'Inactivos' },
          ]}
          value={estado}
          onChange={(e) => setEstado(e.target.value as Estado)}
        />
      </div>
      <AvisoError error={productos.error} reintentar={() => void productos.refetch()} />
      {productos.isPending ? (
        <Cargando />
      ) : (
        <Tabla
          titulo="Productos"
          columnas={columnas}
          filas={filas}
          claveFila={(p) => p.id}
          vacio="No hay productos con estos filtros."
        />
      )}
      {total > POR_PAGINA && (
        <div className={estilos.acciones}>
          <Boton
            variante="secundario"
            disabled={pagina === 1}
            onClick={() => setPagina(pagina - 1)}
          >
            Anterior
          </Boton>
          <span className={estilos.ayuda}>
            Página {pagina} de {Math.ceil(total / POR_PAGINA)}
          </span>
          <Boton
            variante="secundario"
            disabled={!productos.data?.next}
            onClick={() => setPagina(pagina + 1)}
          >
            Siguiente
          </Boton>
        </div>
      )}
    </div>
  )
}
