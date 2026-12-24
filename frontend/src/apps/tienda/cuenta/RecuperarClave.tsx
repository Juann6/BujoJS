import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { Link, useSearchParams } from 'react-router'
import { z } from 'zod'

import { api, datos } from '../../../api/cliente'
import { Aviso } from '../../../componentes/Aviso'
import { AvisoError } from '../../../componentes/AvisoError'
import { Boton } from '../../../componentes/Boton'
import { Campo } from '../../../componentes/Campo'
import { AYUDA_CLAVE, claveNueva, erroresDeApi } from '../../../utilidades/formularios'
import estilos from './Cuenta.module.css'

/**
 * T8: recuperar la contraseña.
 * - Sin parámetros: pide el correo y la API envía un enlace.
 * - Con ?uid=&token= (el enlace del correo): pide la contraseña nueva.
 */
export function RecuperarClave() {
  const [parametros] = useSearchParams()
  const uid = parametros.get('uid')
  const token = parametros.get('token')
  return (
    <div className={estilos.pagina}>
      <section className={estilos.tarjeta} aria-labelledby="titulo-recuperar">
        {uid && token ? <NuevaClave uid={uid} token={token} /> : <PedirEnlace />}
      </section>
    </div>
  )
}

const esquemaCorreo = z.object({ correo: z.email('Escribe un correo válido.') })
type DatosCorreo = z.infer<typeof esquemaCorreo>

function PedirEnlace() {
  const formulario = useForm<DatosCorreo>({
    resolver: zodResolver(esquemaCorreo),
    defaultValues: { correo: '' },
  })
  const envio = useMutation({
    mutationFn: (d: DatosCorreo) =>
      datos(api.POST('/api/v1/auth/recuperar/', { body: { correo: d.correo } })),
    onError: (error) => erroresDeApi(error, formulario.setError, { correo: 'correo' }),
  })
  return (
    <>
      <div className={estilos.encabezado}>
        <h1 id="titulo-recuperar">Recuperar contraseña</h1>
        <p className="muted">Te enviamos un enlace para que elijas una contraseña nueva.</p>
      </div>
      {envio.data ? (
        <Aviso tono="ok">
          <p>{envio.data.detail}</p>
          <p>Revisa también la carpeta de correo no deseado.</p>
        </Aviso>
      ) : (
        <>
          <AvisoError error={envio.error} />
          <form
            className={estilos.formulario}
            onSubmit={formulario.handleSubmit((d) => envio.mutate(d))}
            noValidate
          >
            <Campo
              etiqueta="Correo de tu cuenta"
              type="email"
              autoComplete="email"
              error={formulario.formState.errors.correo?.message}
              {...formulario.register('correo')}
            />
            <Boton type="submit" tamano="grande" anchoCompleto cargando={envio.isPending}>
              Enviar enlace
            </Boton>
          </form>
        </>
      )}
      <div className={estilos.enlaces}>
        <Link to="/ingresar">Volver a ingresar</Link>
      </div>
    </>
  )
}

const esquemaNueva = z
  .object({ clave: claveNueva, confirmar: z.string() })
  .refine((d) => d.clave === d.confirmar, {
    message: 'Las contraseñas no coinciden.',
    path: ['confirmar'],
  })
type DatosNueva = z.infer<typeof esquemaNueva>

function NuevaClave({ uid, token }: { uid: string; token: string }) {
  const formulario = useForm<DatosNueva>({
    resolver: zodResolver(esquemaNueva),
    defaultValues: { clave: '', confirmar: '' },
  })
  const { errors } = formulario.formState
  const cambio = useMutation({
    mutationFn: (d: DatosNueva) =>
      datos(
        api.POST('/api/v1/auth/recuperar/confirmar/', {
          body: { uid, token, nueva: d.clave },
        }),
      ),
    onError: (error) => erroresDeApi(error, formulario.setError, { nueva: 'clave' }),
  })
  return (
    <>
      <div className={estilos.encabezado}>
        <h1 id="titulo-recuperar">Elige una contraseña nueva</h1>
      </div>
      {cambio.data ? (
        <>
          <Aviso tono="ok">{cambio.data.detail}</Aviso>
          <div className={estilos.enlaces}>
            <Link to="/ingresar">Ingresar</Link>
          </div>
        </>
      ) : (
        <>
          <AvisoError error={cambio.error} />
          <form
            className={estilos.formulario}
            onSubmit={formulario.handleSubmit((d) => cambio.mutate(d))}
            noValidate
          >
            <Campo
              etiqueta="Contraseña nueva"
              type="password"
              autoComplete="new-password"
              ayuda={AYUDA_CLAVE}
              error={errors.clave?.message}
              {...formulario.register('clave')}
            />
            <Campo
              etiqueta="Repite la contraseña"
              type="password"
              autoComplete="new-password"
              error={errors.confirmar?.message}
              {...formulario.register('confirmar')}
            />
            <Boton type="submit" tamano="grande" anchoCompleto cargando={cambio.isPending}>
              Guardar contraseña
            </Boton>
          </form>
          <div className={estilos.enlaces}>
            <Link to="/recuperar-clave">Pedir un enlace nuevo</Link>
          </div>
        </>
      )}
    </>
  )
}
