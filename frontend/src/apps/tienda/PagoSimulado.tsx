import { Link, useSearchParams } from 'react-router'

import { API_URL } from '../../api/config'
import { Aviso } from '../../componentes/Aviso'
import { formatearPesos } from '../../utilidades/pesos'
import estilos from './Compra.module.css'
import t from './componentes/Tienda.module.css'

/**
 * Pasarela simulada (solo desarrollo, PASARELA=simulada en la API). La aprobación se simula
 * llamando al webhook con la clave PASARELA_WEBHOOK_SECRET; el front nunca conoce esa clave.
 */
export function PagoSimulado() {
  const [parametros] = useSearchParams()
  const referencia = parametros.get('referencia') ?? ''
  const pedido = parametros.get('pedido') ?? ''
  const monto = parametros.get('monto') ?? ''
  const comando = (estado: 'APROBADO' | 'RECHAZADO') =>
    [
      `curl -X POST ${API_URL}/pagos/webhook/ \\`,
      `  -H "Content-Type: application/json" \\`,
      `  -H "X-Webhook-Secret: <PASARELA_WEBHOOK_SECRET del .env>" \\`,
      `  -d '${JSON.stringify({ referencia, estado, monto })}'`,
    ].join('\n')

  return (
    <div className={t.pagina}>
      <div>
        <h1 className={t.tituloPagina}>Pago simulado (desarrollo)</h1>
        <p className="muted">
          La API usa la pasarela simulada. En producción aquí estaría la página de Wompi.
        </p>
      </div>
      <section className={t.tarjetaBlanca} aria-labelledby="titulo-cobro">
        <h2 id="titulo-cobro" className={estilos.subtitulo}>
          Cobro
        </h2>
        <dl className={t.resumen}>
          <div>
            <dt>Pedido</dt>
            <dd>{pedido || '—'}</dd>
          </div>
          <div>
            <dt>Referencia</dt>
            <dd className={estilos.referencia}>{referencia || '—'}</dd>
          </div>
          <div className={t.total}>
            <dt>Monto</dt>
            <dd>{formatearPesos(monto)}</dd>
          </div>
        </dl>
      </section>
      <Aviso>
        Para aprobar o rechazar el pago, ejecuta uno de estos comandos en una terminal con la clave
        del webhook (está en el <code>.env</code> de la API, nunca en el front). Luego vuelve al
        pedido.
      </Aviso>
      <section className={t.seccion} aria-labelledby="titulo-aprobar">
        <h2 id="titulo-aprobar" className={estilos.subtitulo}>
          Aprobar
        </h2>
        <pre className={estilos.comando}>{comando('APROBADO')}</pre>
        <h2 className={estilos.subtitulo}>Rechazar</h2>
        <pre className={estilos.comando}>{comando('RECHAZADO')}</pre>
      </section>
      {pedido && (
        <Link
          to={`/pedido/${encodeURIComponent(pedido)}`}
          className={`${t.enlaceBoton} ${t.enlacePrincipal}`}
        >
          Volver al pedido
        </Link>
      )}
    </div>
  )
}
