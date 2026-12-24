import { Link } from 'react-router'

import type { ProductoLista } from '../../../tienda/api'
import { Foto } from './Foto'
import { Precio } from './Precio'
import estilos from './Tienda.module.css'

export function TarjetaProducto({ producto }: { producto: ProductoLista }) {
  const agotado = !producto.disponible
  return (
    <Link
      to={`/producto/${producto.id}`}
      className={`${estilos.tarjeta} ${agotado ? estilos.agotado : ''}`}
    >
      <div className={estilos.marcoFoto}>
        <Foto src={producto.imagen_principal} alt={producto.nombre} />
        {agotado ? (
          <span className={`${estilos.chip} ${estilos.chipCerrado}`}>Agotado</span>
        ) : (
          producto.es_nuevo && <span className={`${estilos.chip} ${estilos.chipNuevo}`}>Nuevo</span>
        )}
      </div>
      <span className={estilos.nombreProducto}>{producto.nombre}</span>
      {agotado ? (
        <span className="muted">Sin unidades disponibles</span>
      ) : (
        <Precio final={producto.precio_desde} desde={producto.tiene_opciones} />
      )}
    </Link>
  )
}

export function Rejilla({ productos }: { productos: ProductoLista[] }) {
  return (
    <ul className={estilos.rejilla}>
      {productos.map((p) => (
        <li key={p.id}>
          <TarjetaProducto producto={p} />
        </li>
      ))}
    </ul>
  )
}
