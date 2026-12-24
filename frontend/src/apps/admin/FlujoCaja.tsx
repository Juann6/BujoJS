import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'

import { descargarCsv, limitesMes, mesDe, type ReporteFlujo } from '../../admin/finanzas'
import { api, datos } from '../../api/cliente'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { Casilla } from '../../componentes/Casilla'
import { Tabla } from '../../componentes/Tabla'
import estilos from '../../estilos/pantallas.module.css'
import { NOMBRE_METODO } from '../../caja/api'
import { formatearFecha } from '../../utilidades/fechas'
import { formatearPesos } from '../../utilidades/pesos'

/**
 * A15. Dinero que entra y sale día por día. La API acredita la tarjeta y la pasarela el día
 * hábil siguiente; los retiros de efectivo de la caja no son salidas.
 */
export function FlujoCaja() {
  const inicial = limitesMes(mesDe())
  const [desde, setDesde] = useState(inicial.desde)
  const [hasta, setHasta] = useState(inicial.hasta)
  const [soloConMovimiento, setSoloConMovimiento] = useState(true)
  const flujo = useQuery({
    queryKey: ['admin', 'reporte', 'flujo', desde, hasta],
    queryFn: async () =>
      (await datos(
        api.GET('/api/v1/reportes/flujo-caja/', { params: { query: { desde, hasta } } }),
      )) as unknown as ReporteFlujo,
    enabled: Boolean(desde && hasta),
  })
  const f = flujo.data
  const dias = (f?.dias ?? []).filter(
    (d) => !soloConMovimiento || Number(d.entradas) !== 0 || Number(d.salidas) !== 0,
  )

  return (
    <div className={estilos.pagina}>
      <div className={estilos.encabezado}>
        <h1 className={estilos.titulo}>Flujo de caja</h1>
        <Boton
          variante="secundario"
          disabled={!f}
          onClick={() =>
            f &&
            descargarCsv(`flujo-caja-${desde}-a-${hasta}.csv`, [
              ['Fecha', 'Entradas', 'Salidas', 'Neto', 'Saldo acumulado'],
              ...f.dias.map((d) => [d.fecha, d.entradas, d.salidas, d.neto, d.saldo_acumulado]),
            ])
          }
        >
          Descargar
        </Boton>
      </div>
      <div className={estilos.filtros}>
        <Campo
          etiqueta="Desde"
          type="date"
          value={desde}
          onChange={(e) => setDesde(e.target.value)}
        />
        <Campo
          etiqueta="Hasta"
          type="date"
          value={hasta}
          onChange={(e) => setHasta(e.target.value)}
        />
      </div>
      <AvisoError error={flujo.error} />
      {flujo.isPending && <Cargando />}
      {f && (
        <>
          <div className={estilos.indicadores}>
            <div className={estilos.indicador}>
              <span>Entradas</span>
              <strong>{formatearPesos(f.totales.entradas)}</strong>
            </div>
            <div className={estilos.indicador}>
              <span>Salidas</span>
              <strong>{formatearPesos(f.totales.salidas)}</strong>
            </div>
            <div className={estilos.indicador}>
              <span>Neto</span>
              <strong>{formatearPesos(f.totales.neto)}</strong>
            </div>
            <div className={estilos.indicador}>
              <span>Compras por pagar</span>
              <strong>{formatearPesos(f.cuentas_por_pagar.total)}</strong>
              <span>
                {f.cuentas_por_pagar.compras} compras
                {f.cuentas_por_pagar.vencidas > 0 &&
                  ` · ${f.cuentas_por_pagar.vencidas} vencidas (${formatearPesos(f.cuentas_por_pagar.total_vencido)})`}
              </span>
            </div>
          </div>
          <div className={estilos.dosColumnas}>
            <section className={estilos.tarjeta} aria-label="Entradas por medio">
              <h2 className={estilos.subtitulo}>Entradas por medio</h2>
              <Resumen valores={f.entradas_por_metodo} nombre={(m) => NOMBRE_METODO[m] ?? m} />
            </section>
            <section className={estilos.tarjeta} aria-label="Salidas por categoría">
              <h2 className={estilos.subtitulo}>Salidas por categoría</h2>
              <Resumen valores={f.salidas_por_categoria} nombre={(c) => c} />
            </section>
          </div>
          <section className={estilos.tarjeta} aria-label="Día por día">
            <div className={estilos.encabezado}>
              <h2 className={estilos.subtitulo}>Día por día</h2>
              <Casilla
                etiqueta="Solo días con movimiento"
                checked={soloConMovimiento}
                onChange={(e) => setSoloConMovimiento(e.target.checked)}
              />
            </div>
            <Tabla
              titulo="Flujo de caja por día"
              filas={dias}
              claveFila={(d) => d.fecha}
              vacio="No hubo movimientos en estas fechas."
              columnas={[
                { clave: 'fecha', titulo: 'Fecha', celda: (d) => formatearFecha(d.fecha) },
                {
                  clave: 'entradas',
                  titulo: 'Entradas',
                  alinear: 'num',
                  celda: (d) => formatearPesos(d.entradas),
                },
                {
                  clave: 'salidas',
                  titulo: 'Salidas',
                  alinear: 'num',
                  celda: (d) => formatearPesos(d.salidas),
                },
                {
                  clave: 'neto',
                  titulo: 'Neto',
                  alinear: 'num',
                  celda: (d) => formatearPesos(d.neto),
                },
                {
                  clave: 'saldo',
                  titulo: 'Saldo acumulado',
                  alinear: 'num',
                  celda: (d) => formatearPesos(d.saldo_acumulado),
                },
              ]}
            />
            <p className={estilos.ayuda}>
              Tarjeta y pasarela se acreditan el día hábil siguiente (sin festivos). Las compras
              cuentan en su fecha de pago; las que faltan por pagar están en{' '}
              <Link to="/admin/compras">Compras</Link>. Los retiros de efectivo de la caja no son
              salidas.
            </p>
          </section>
        </>
      )}
    </div>
  )
}

function Resumen({
  valores,
  nombre,
}: {
  valores: Record<string, string>
  nombre: (clave: string) => string
}) {
  const filas = Object.entries(valores)
  if (filas.length === 0) return <p className={estilos.ayuda}>Sin movimientos.</p>
  return (
    <dl className={estilos.totales}>
      {filas.map(([clave, valor]) => (
        <div key={clave} style={{ display: 'contents' }}>
          <dt>{nombre(clave)}</dt>
          <dd>{formatearPesos(valor)}</dd>
        </div>
      ))}
    </dl>
  )
}
