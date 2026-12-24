/** Sale del front hacia otro sitio (la pasarela de pago). Aparte para poder simularlo en pruebas. */
export function irAFuera(url: string): void {
  window.location.assign(url)
}

/** Entrega un archivo (por ejemplo, el PDF de etiquetas) como descarga del navegador. */
export function guardarArchivo(archivo: Blob, nombre: string): void {
  const url = URL.createObjectURL(archivo)
  const enlace = document.createElement('a')
  enlace.href = url
  enlace.download = nombre
  document.body.append(enlace)
  enlace.click()
  enlace.remove()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}
