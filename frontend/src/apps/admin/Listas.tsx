import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { claveLista, useCategoriasAdmin, useColoresAdmin, useTallasAdmin } from '../../admin/api'
import { api, datos } from '../../api/cliente'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { DialogoConfirmacion } from '../../componentes/DialogoConfirmacion'
import estilos from '../../estilos/pantallas.module.css'
import { slug } from '../../utilidades/texto'

type Tipo = 'categorias' | 'colores' | 'tallas'
type Fila = { id: number; nombre: string; codigo_hex?: string; activa?: boolean }

/** A6. Categorías, colores y tallas que usa el catálogo. */
export function Listas() {
  const categorias = useCategoriasAdmin()
  const colores = useColoresAdmin()
  const tallas = useTallasAdmin()
  return (
    <div className={estilos.pagina}>
      <h1 className={estilos.titulo}>Categorías, colores y tallas</h1>
      <div className={estilos.indicadores}>
        <Lista tipo="categorias" titulo="Categorías" singular="categoría" consulta={categorias} />
        <Lista tipo="colores" titulo="Colores" singular="color" consulta={colores} />
        <Lista tipo="tallas" titulo="Tallas" singular="talla" consulta={tallas} />
      </div>
    </div>
  )
}

type Consulta = { data?: Fila[]; isPending: boolean; error: unknown }

function guardarEn(tipo: Tipo, fila: { id?: number; nombre: string; codigo_hex?: string }) {
  const nombre = fila.nombre.trim()
  if (tipo === 'categorias') {
    const cuerpo = { nombre, slug: slug(nombre) }
    return fila.id
      ? datos(
          api.PATCH('/api/v1/categorias/{id}/', {
            params: { path: { id: fila.id } },
            body: cuerpo,
          }),
        )
      : datos(api.POST('/api/v1/categorias/', { body: cuerpo }))
  }
  if (tipo === 'colores') {
    const cuerpo = { nombre, ...(fila.codigo_hex ? { codigo_hex: fila.codigo_hex } : {}) }
    return fila.id
      ? datos(
          api.PATCH('/api/v1/colores/{id}/', { params: { path: { id: fila.id } }, body: cuerpo }),
        )
      : datos(api.POST('/api/v1/colores/', { body: cuerpo }))
  }
  return fila.id
    ? datos(
        api.PATCH('/api/v1/tallas/{id}/', { params: { path: { id: fila.id } }, body: { nombre } }),
      )
    : datos(api.POST('/api/v1/tallas/', { body: { nombre } }))
}

function borrarDe(tipo: Tipo, id: number) {
  const params = { params: { path: { id } } }
  if (tipo === 'categorias') return datos(api.DELETE('/api/v1/categorias/{id}/', params))
  if (tipo === 'colores') return datos(api.DELETE('/api/v1/colores/{id}/', params))
  return datos(api.DELETE('/api/v1/tallas/{id}/', params))
}

function Lista({
  tipo,
  titulo,
  singular,
  consulta,
}: {
  tipo: Tipo
  titulo: string
  singular: string
  consulta: Consulta
}) {
  const consultas = useQueryClient()
  const [nombre, setNombre] = useState('')
  const [hex, setHex] = useState('#000000')
  const [editando, setEditando] = useState<Fila | null>(null)
  const [borrando, setBorrando] = useState<Fila | null>(null)
  const refrescar = () => consultas.invalidateQueries({ queryKey: claveLista(tipo) })
  const guardar = useMutation({
    mutationFn: (fila: { id?: number; nombre: string; codigo_hex?: string }) =>
      guardarEn(tipo, fila),
    onSuccess: () => {
      void refrescar()
      setNombre('')
      setEditando(null)
    },
  })

  function agregar(e: FormEvent) {
    e.preventDefault()
    if (nombre.trim())
      guardar.mutate({ nombre, ...(tipo === 'colores' ? { codigo_hex: hex.toUpperCase() } : {}) })
  }

  return (
    <section className={estilos.tarjeta} aria-label={titulo}>
      <h2 className={estilos.subtitulo}>{titulo}</h2>
      <form className={estilos.enLinea} onSubmit={agregar}>
        <Campo
          etiqueta={`Nueva ${singular}`.replace('Nueva color', 'Nuevo color')}
          value={nombre}
          onChange={(e) => setNombre(e.target.value)}
        />
        {tipo === 'colores' && (
          <Campo
            etiqueta="Color"
            type="color"
            value={hex}
            onChange={(e) => setHex(e.target.value)}
            style={{ width: 64, padding: 4 }}
          />
        )}
        <Boton type="submit" variante="secundario" cargando={guardar.isPending && !editando}>
          Agregar
        </Boton>
      </form>
      <AvisoError error={consulta.error ?? guardar.error} />
      {consulta.isPending ? (
        <Cargando />
      ) : (
        <ul className={estilos.lineas}>
          {(consulta.data ?? []).map((f) => (
            <li key={f.id} className={estilos.resultado}>
              {editando?.id === f.id ? (
                <form
                  className={estilos.enLinea}
                  style={{ flex: 1 }}
                  onSubmit={(e) => {
                    e.preventDefault()
                    guardar.mutate({
                      id: f.id,
                      nombre: editando.nombre,
                      codigo_hex: editando.codigo_hex,
                    })
                  }}
                >
                  <Campo
                    etiqueta={`Nombre de ${f.nombre}`}
                    value={editando.nombre}
                    onChange={(e) => setEditando({ ...editando, nombre: e.target.value })}
                  />
                  <Boton type="submit" cargando={guardar.isPending}>
                    Guardar
                  </Boton>
                  <Boton variante="secundario" onClick={() => setEditando(null)}>
                    Cancelar
                  </Boton>
                </form>
              ) : (
                <>
                  <div>
                    <span className={estilos.nombre}>
                      {f.codigo_hex && (
                        <span
                          className={estilos.muestra}
                          style={{
                            background: f.codigo_hex,
                            display: 'inline-block',
                            marginRight: 8,
                          }}
                        />
                      )}
                      {f.nombre}
                    </span>
                    {f.activa === false && <span className={estilos.detalle}>Inactiva</span>}
                  </div>
                  <Boton
                    variante="secundario"
                    aria-label={`Editar ${f.nombre}`}
                    onClick={() => setEditando(f)}
                  >
                    Editar
                  </Boton>
                  <Boton
                    variante="secundario"
                    aria-label={`Borrar ${f.nombre}`}
                    onClick={() => setBorrando(f)}
                  >
                    Borrar
                  </Boton>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
      <DialogoConfirmacion
        abierto={borrando !== null}
        titulo={`¿Borrar ${borrando?.nombre ?? ''}?`}
        textoConfirmar="Borrar"
        peligro
        alCancelar={() => setBorrando(null)}
        alConfirmar={async () => {
          if (!borrando) return
          await borrarDe(tipo, borrando.id)
          setBorrando(null)
          await refrescar()
        }}
      >
        <p>Si algún producto la usa, la API no deja borrarla.</p>
      </DialogoConfirmacion>
    </section>
  )
}
