import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { useNavigate } from 'react-router'
import { z } from 'zod'

import { api, datos } from '../../api/cliente'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { useSesion } from '../../sesion/contexto'
import type { Venta } from '../../tienda/api'
import { guardarPedido } from '../../tienda/pedidosGuardados'
import { erroresDeApi } from '../../utilidades/formularios'
import t from './componentes/Tienda.module.css'

const esquema = z.object({
  codigo: z.string().trim().min(1, 'Escribe el código del pedido.'),
  correo: z.email('Escribe un correo válido.'),
})
type Datos = z.infer<typeof esquema>

/** T7 sin cuenta: consultar un pedido con su código y el correo. */
export function Seguimiento() {
  const navegar = useNavigate()
  return (
    <div className={t.pagina}>
      <div>
        <h1 className={t.tituloPagina}>Seguir mi pedido</h1>
        <p className="muted">Con el código del pedido (por ejemplo BUHO-7MW5A99W) y tu correo.</p>
      </div>
      <ConsultaPedido
        alEncontrar={(venta) => navegar(`/pedido/${encodeURIComponent(venta.codigo)}`)}
      />
    </div>
  )
}

export function ConsultaPedido({
  codigoInicial = '',
  soloCorreo = false,
  alEncontrar,
}: {
  codigoInicial?: string
  /** El código ya se conoce (viene en la dirección): solo se pide el correo. */
  soloCorreo?: boolean
  alEncontrar: (pedido: Venta, correo: string) => void
}) {
  const consultas = useQueryClient()
  const { usuario } = useSesion()
  const formulario = useForm<Datos>({
    resolver: zodResolver(esquema),
    defaultValues: { codigo: codigoInicial, correo: '' },
  })
  const { errors } = formulario.formState
  const consulta = useMutation({
    mutationFn: (d: Datos) =>
      datos(
        api.POST('/api/v1/pedidos/consultar/', {
          body: { referencia: d.codigo, correo: d.correo },
        }),
      ),
    onSuccess: (venta, d) => {
      guardarPedido(venta.codigo, d.correo)
      consultas.setQueryData(
        ['tienda', 'pedido', venta.codigo.toUpperCase(), d.correo, usuario?.id ?? null],
        venta,
      )
      alEncontrar(venta, d.correo)
    },
    onError: (error) =>
      erroresDeApi(error, formulario.setError, { referencia: 'codigo', correo: 'correo' }),
  })
  return (
    <form
      className={t.tarjetaBlanca}
      onSubmit={formulario.handleSubmit((d) => consulta.mutate(d))}
      noValidate
    >
      <AvisoError error={consulta.error} />
      {!soloCorreo && (
        <Campo
          etiqueta="Código del pedido"
          autoCapitalize="characters"
          spellCheck={false}
          error={errors.codigo?.message}
          {...formulario.register('codigo')}
        />
      )}
      <Campo
        etiqueta="Correo"
        type="email"
        autoComplete="email"
        error={errors.correo?.message}
        {...formulario.register('correo')}
      />
      <Boton type="submit" tamano="grande" anchoCompleto cargando={consulta.isPending}>
        Ver el pedido
      </Boton>
    </form>
  )
}
