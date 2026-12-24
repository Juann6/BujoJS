import { urlImagen } from '../../../tienda/api'
import estilos from './Tienda.module.css'

type Props = { src: string | null | undefined; alt: string; className?: string }

/** Foto del producto, o un recuadro neutro si no tiene. */
export function Foto({ src, alt, className }: Props) {
  const url = urlImagen(src)
  const clases = [estilos.foto, className].filter(Boolean).join(' ')
  if (!url) {
    return (
      <div className={clases} role="img" aria-label={`${alt} (sin foto)`}>
        <span aria-hidden="true">Sin foto</span>
      </div>
    )
  }
  return <img className={clases} src={url} alt={alt} loading="lazy" decoding="async" />
}
