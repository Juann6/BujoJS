import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useForm, useWatch } from 'react-hook-form'
import { Link, Navigate, useNavigate } from 'react-router'
import { z } from 'zod'

import { api, datos } from '../../api/cliente'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { useSesion } from '../../sesion/contexto'
import { conVolver } from '../../sesion/roles'
import { useConfiguracion, useCotizacion, type Venta } from '../../tienda/api'
import { productosParaApi, useCarrito } from '../../tienda/carrito'
import {
  datosGuardados,
  guardarDatos,
  guardarPedido,
  marcarPedidoActual,
  type DatosComprador,
} from '../../tienda/pedidosGuardados'
import { erroresDeApi } from '../../utilidades/formularios'
import { formatearPesos } from '../../utilidades/pesos'
import t from './componentes/Tienda.module.css'
import estilos from './Compra.module.css'

const esquema = z
  .object({
    nombre: z.string().trim().min(1, 'Escribe tu nombre.').max(150),
    correo: z.email('Escribe un correo válido.'),
    celular: z
      .string()
      .trim()
      .regex(/^\+?[\d\s-]{7,20}$/, 'Escribe un número de celular válido.'),
    tipoEnvio: z.enum(['LOCAL', 'ENVIO']),
    direccion: z.string().trim().max(255),
    ciudad: z.string().trim().max(100),
    notas: z.string().trim().max(500),
  })
  .superRefine((d, ctx) => {
    if (d.tipoEnvio !== 'ENVIO') return
    if (!d.direccion)
      ctx.addIssue({ code: 'custom', path: ['direccion'], message: 'Escribe la dirección.' })
    if (!d.ciudad) ctx.addIssue({ code: 'custom', path: ['ciudad'], message: 'Escribe la ciudad.' })
  })
type Datos = z.infer<typeof esquema>

/** T5: datos del comprador y forma de entrega. Al confirmar crea el pedido (aparta las prendas). */
export function DatosEnvio() {
  const { lineas } = useCarrito()
  const { usuario } = useSesion()
  const navegar = useNavigate()
  const consultas = useQueryClient()
  const configuracion = useConfiguracion()
  const guardados = datosGuardados()
  const nombreUsuario = usuario
    ? [usuario.first_name, usuario.last_name].filter(Boolean).join(' ')
    : ''
  const formulario = useForm<Datos>({
    resolver: zodResolver(esquema),
    defaultValues: {
      nombre: guardados.nombre || nombreUsuario,
      correo: guardados.correo || (typeof usuario?.email === 'string' ? usuario.email : ''),
      celular: guardados.celular ?? '',
      tipoEnvio: guardados.tipoEnvio ?? 'LOCAL',
      direccion: guardados.direccion ?? '',
      ciudad: guardados.ciudad ?? '',
      notas: '',
    },
  })
  const { errors } = formulario.formState
  const tipoEnvio = useWatch({ control: formulario.control, name: 'tipoEnvio' })
  const productos = productosParaApi(lineas)
  const cotizacion = useCotizacion(productos, tipoEnvio)

  const pedido = useMutation({
    mutationFn: async (d: Datos) => {
      const conEnvio = d.tipoEnvio === 'ENVIO'
      // La API responde con la venta completa (id, código, reserva), aunque el esquema diga otra cosa.
      const venta = (await datos(
        api.POST('/api/v1/pedidos/', {
          body: {
            nombre_cliente: d.nombre,
            email_cliente: d.correo,
            telefono_cliente: d.celular,
            tipo_envio: d.tipoEnvio,
            direccion_envio: conEnvio ? d.direccion : '',
            ciudad_envio: conEnvio ? d.ciudad : '',
            notas: d.notas,
            productos,
            metodo_pago: 'PASARELA',
          },
        }),
      )) as unknown as Venta
      return venta
    },
    onSuccess: (venta, d) => {
      const comprador: DatosComprador = {
        nombre: d.nombre,
        correo: d.correo,
        celular: d.celular,
        tipoEnvio: d.tipoEnvio,
        direccion: d.direccion,
        ciudad: d.ciudad,
      }
      guardarDatos(comprador)
      guardarPedido(venta.codigo, d.correo)
      marcarPedidoActual(venta.codigo)
      consultas.setQueryData(
        ['tienda', 'pedido', venta.codigo.toUpperCase(), d.correo, usuario?.id ?? null],
        venta,
      )
      void consultas.invalidateQueries({ queryKey: ['pedidos', 'mios'] })
      navegar(`/compra/pago?${new URLSearchParams({ pedido: venta.codigo }).toString()}`)
    },
    onError: (error) =>
      erroresDeApi(error, formulario.setError, {
        nombre_cliente: 'nombre',
        email_cliente: 'correo',
        telefono_cliente: 'celular',
        direccion_envio: 'direccion',
        ciudad_envio: 'ciudad',
        notas: 'notas',
      }),
  })

  if (lineas.length === 0 && !pedido.isSuccess) return <Navigate replace to="/carrito" />

  const config = configuracion.data
  const textoEnvio = config?.envio_gratis_desde
    ? `Según tu zona · gratis desde ${formatearPesos(config.envio_gratis_desde)}`
    : 'Según tu zona'

  return (
    <div className={t.pagina}>
      <div>
        <h1 className={t.tituloPagina}>Tus datos</h1>
        <p className="muted">Paso 1 de 2 · luego pagas</p>
      </div>
      {!usuario && (
        <p>
          Puedes comprar sin cuenta. ¿Ya tienes una?{' '}
          <Link to={conVolver('/ingresar', '/compra/datos')}>Ingresar</Link>
        </p>
      )}

      <form
        className={estilos.distribucion}
        onSubmit={formulario.handleSubmit((d) => pedido.mutate(d))}
        noValidate
      >
        <div className={estilos.columna}>
          <AvisoError error={pedido.error} />
          {pedido.isError && (
            <p>
              <Link to="/carrito">Revisar el carrito</Link>
            </p>
          )}
          <section className={t.tarjetaBlanca} aria-labelledby="titulo-contacto">
            <h2 id="titulo-contacto" className={estilos.subtitulo}>
              Contacto
            </h2>
            <Campo
              etiqueta="Nombre completo"
              autoComplete="name"
              error={errors.nombre?.message}
              {...formulario.register('nombre')}
            />
            <Campo
              etiqueta="Correo"
              type="email"
              autoComplete="email"
              ayuda="Te enviamos el resumen del pedido. Con él también puedes consultarlo."
              error={errors.correo?.message}
              {...formulario.register('correo')}
            />
            <Campo
              etiqueta="Celular"
              type="tel"
              autoComplete="tel"
              inputMode="tel"
              error={errors.celular?.message}
              {...formulario.register('celular')}
            />
          </section>

          <fieldset className={`${t.tarjetaBlanca} ${estilos.entrega}`}>
            <legend className={estilos.subtitulo}>¿Cómo lo recibes?</legend>
            <label className={estilos.opcionEntrega}>
              <input type="radio" value="LOCAL" {...formulario.register('tipoEnvio')} />
              <span>
                <strong>Recoger en la tienda</strong>
                <span className="muted">Gratis</span>
              </span>
            </label>
            <label className={estilos.opcionEntrega}>
              <input type="radio" value="ENVIO" {...formulario.register('tipoEnvio')} />
              <span>
                <strong>Envío a domicilio</strong>
                <span className="muted">{textoEnvio}</span>
              </span>
            </label>
            {tipoEnvio === 'ENVIO' && (
              <div className={estilos.direccion}>
                <Campo
                  etiqueta="Dirección"
                  autoComplete="street-address"
                  error={errors.direccion?.message}
                  {...formulario.register('direccion')}
                />
                <Campo
                  etiqueta="Ciudad"
                  autoComplete="address-level2"
                  error={errors.ciudad?.message}
                  {...formulario.register('ciudad')}
                />
              </div>
            )}
            <Campo
              etiqueta="Notas (opcional)"
              ayuda="Por ejemplo: apartamento, horario o a quién entregarlo."
              error={errors.notas?.message}
              {...formulario.register('notas')}
            />
          </fieldset>
        </div>

        <aside className={t.tarjetaBlanca} aria-labelledby="titulo-total">
          <h2 id="titulo-total" className={estilos.subtitulo}>
            Resumen
          </h2>
          {cotizacion.isError ? (
            <AvisoError error={cotizacion.error} reintentar={() => void cotizacion.refetch()} />
          ) : cotizacion.data ? (
            <dl className={t.resumen} aria-busy={cotizacion.isFetching}>
              <div>
                <dt>Productos</dt>
                <dd>{formatearPesos(cotizacion.data.subtotal)}</dd>
              </div>
              <div>
                <dt>Envío</dt>
                <dd>{cotizacion.data.tipo_envio === 'ENVIO' ? 'Por confirmar' : 'Gratis'}</dd>
              </div>
              <div className={t.total}>
                <dt>{cotizacion.data.envio_por_confirmar ? 'Total sin envío' : 'Total'}</dt>
                <dd>
                  {formatearPesos(
                    cotizacion.data.envio_por_confirmar
                      ? cotizacion.data.subtotal
                      : cotizacion.data.total,
                  )}
                </dd>
              </div>
            </dl>
          ) : (
            <p className="muted">Calculando…</p>
          )}
          {cotizacion.data?.envio_por_confirmar && cotizacion.data.mensaje_envio && (
            <p className={estilos.notaEnvio}>{cotizacion.data.mensaje_envio}</p>
          )}
          {cotizacion.data && !cotizacion.data.todo_disponible && (
            <p className={estilos.problema}>
              Algunos productos ya no tienen las unidades que pediste.{' '}
              <Link to="/carrito">Revisa el carrito</Link>.
            </p>
          )}
          <Boton
            type="submit"
            tamano="grande"
            anchoCompleto
            cargando={pedido.isPending}
            disabled={pedido.isSuccess || cotizacion.data?.todo_disponible === false}
          >
            {tipoEnvio === 'ENVIO' ? 'Confirmar pedido' : 'Confirmar pedido e ir a pagar'}
          </Boton>
          <p className="muted">Al confirmar apartamos tus prendas por un tiempo para que pagues.</p>
        </aside>
      </form>
    </div>
  )
}
