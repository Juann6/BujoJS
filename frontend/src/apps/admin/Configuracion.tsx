import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import type { Configuracion as Datos } from '../../admin/finanzas'
import { api, datos } from '../../api/cliente'
import { ErrorApi } from '../../api/errores'
import { Aviso } from '../../componentes/Aviso'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { Selector } from '../../componentes/Selector'
import estilos from '../../estilos/pantallas.module.css'
import { formatearFechaHora } from '../../utilidades/fechas'

type Editable = Exclude<keyof Datos, 'actualizado_por' | 'fecha_actualizacion'>
type CampoConfig = { clave: Editable; etiqueta: string; ayuda?: string }

const GRUPOS: { titulo: string; campos: CampoConfig[] }[] = [
  {
    titulo: 'Precios',
    campos: [
      {
        clave: 'margen_default',
        etiqueta: 'Margen de ganancia por defecto (%)',
        ayuda: 'Para variaciones nuevas.',
      },
      {
        clave: 'iva_porcentaje',
        etiqueta: 'IVA por defecto (%)',
        ayuda: 'Para variaciones nuevas; cada variación puede tener otra tarifa.',
      },
      {
        clave: 'unidad_redondeo',
        etiqueta: 'Redondear el precio final a múltiplos de',
        ayuda: '0 = sin redondeo.',
      },
      {
        clave: 'descuento_max_vendedor',
        etiqueta: 'Descuento máximo del vendedor en caja (%)',
      },
    ],
  },
  {
    titulo: 'Pedidos y devoluciones',
    campos: [
      {
        clave: 'minutos_reserva',
        etiqueta: 'Minutos que un pedido en línea aparta las unidades',
      },
      { clave: 'dias_devolucion', etiqueta: 'Días para devolver o cambiar' },
    ],
  },
  {
    titulo: 'Envíos',
    campos: [
      {
        clave: 'costo_envio_fijo',
        etiqueta: 'Costo de envío sugerido (sin IVA)',
        ayuda: 'El costo real depende de la zona: lo confirma el personal.',
      },
      {
        clave: 'envio_gratis_desde',
        etiqueta: 'Envío gratis desde (total con IVA)',
        ayuda: 'Vacío = nunca es gratis.',
      },
      {
        clave: 'whatsapp_tienda',
        etiqueta: 'WhatsApp de la tienda',
        ayuda: 'Con indicativo. El cliente escribe aquí para saber el costo del envío.',
      },
    ],
  },
  {
    titulo: 'Alertas',
    campos: [
      { clave: 'alerta_margen_bajo', etiqueta: 'Alerta cuando el margen es menor a (%)' },
      { clave: 'alerta_margen_alto', etiqueta: 'Destacar cuando el margen es mayor a (%)' },
      { clave: 'alerta_stock_bajo', etiqueta: 'Alerta cuando el stock es menor a' },
    ],
  },
  {
    titulo: 'Etiquetas',
    campos: [
      { clave: 'etiqueta_ancho_mm', etiqueta: 'Ancho de la etiqueta (mm)' },
      { clave: 'etiqueta_alto_mm', etiqueta: 'Alto de la etiqueta (mm)' },
    ],
  },
]

const texto = (v: unknown) => (v === null || v === undefined ? '' : String(v))

/** A19. Margen, IVA, redondeo, reserva, devoluciones, envío, alertas y etiquetas. */
export function Configuracion() {
  const configuracion = useQuery({
    queryKey: ['admin', 'configuracion'],
    queryFn: () => datos(api.GET('/api/v1/tienda/configuracion/completa/')),
  })
  if (configuracion.isPending) return <Cargando />
  if (configuracion.isError)
    return (
      <AvisoError error={configuracion.error} reintentar={() => void configuracion.refetch()} />
    )
  return <Formulario inicial={configuracion.data} />
}

function Formulario({ inicial }: { inicial: Datos }) {
  const consultas = useQueryClient()
  const [valores, setValores] = useState<Record<string, string>>(() =>
    Object.fromEntries(Object.entries(inicial).map(([k, v]) => [k, texto(v)])),
  )
  const [guardado, setGuardado] = useState(false)
  const cambios = Object.fromEntries(
    Object.entries(valores).filter(([k, v]) => v !== texto(inicial[k as keyof Datos])),
  )
  const enteros = ['minutos_reserva', 'dias_devolucion', 'alerta_stock_bajo']
  const guardar = useMutation({
    mutationFn: () =>
      datos(
        api.PATCH('/api/v1/tienda/configuracion/completa/', {
          body: Object.fromEntries(
            Object.entries(cambios).map(([k, v]) => [
              k,
              enteros.includes(k)
                ? Number(v)
                : k === 'envio_gratis_desde' && v.trim() === ''
                  ? null
                  : v.trim().replace(',', '.'),
            ]),
          ) as never,
        }),
      ),
    onSuccess: (nueva) => {
      setValores(Object.fromEntries(Object.entries(nueva).map(([k, v]) => [k, texto(v)])))
      consultas.setQueryData(['admin', 'configuracion'], nueva)
      void consultas.invalidateQueries({ queryKey: ['tienda', 'configuracion'] })
      setGuardado(true)
    },
  })
  const error = (campo: string) =>
    guardar.error instanceof ErrorApi ? guardar.error.errorDe(campo) : undefined
  const poner = (clave: string, v: string) => {
    setGuardado(false)
    setValores({ ...valores, [clave]: v })
  }

  function enviar(e: FormEvent) {
    e.preventDefault()
    guardar.mutate()
  }

  return (
    <form className={estilos.pagina} onSubmit={enviar} noValidate>
      <div className={estilos.encabezado}>
        <div>
          <h1 className={estilos.titulo}>Configuración de la tienda</h1>
          <p className={estilos.ayuda}>
            Último cambio: {formatearFechaHora(inicial.fecha_actualizacion)}
            {inicial.actualizado_por && ` por ${inicial.actualizado_por}`}
          </p>
        </div>
        <Boton
          type="submit"
          cargando={guardar.isPending}
          disabled={Object.keys(cambios).length === 0}
        >
          Guardar cambios
        </Boton>
      </div>
      {guardado && <Aviso tono="ok">Cambios guardados.</Aviso>}
      <AvisoError error={guardar.error} />
      {GRUPOS.map((g) => (
        <fieldset key={g.titulo} className={`${estilos.tarjeta} ${estilos.formulario}`}>
          <legend className={estilos.subtitulo}>{g.titulo}</legend>
          {g.titulo === 'Etiquetas' && (
            <Selector
              etiqueta="Formato de las etiquetas"
              value={valores.etiqueta_formato ?? 'ROLLO'}
              onChange={(e) => poner('etiqueta_formato', e.target.value)}
              opciones={[
                { valor: 'ROLLO', texto: 'Rollo térmico' },
                { valor: 'HOJA', texto: 'Hoja carta adhesiva' },
              ]}
            />
          )}
          <div className={estilos.filtros}>
            {g.campos.map((c) => (
              <Campo
                key={c.clave}
                etiqueta={c.etiqueta}
                ayuda={c.ayuda}
                inputMode={c.clave === 'whatsapp_tienda' ? 'tel' : 'decimal'}
                value={valores[c.clave] ?? ''}
                onChange={(e) => poner(c.clave, e.target.value)}
                error={error(c.clave)}
              />
            ))}
          </div>
        </fieldset>
      ))}
    </form>
  )
}
