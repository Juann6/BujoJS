/** Sale del front hacia otro sitio (la pasarela de pago). Aparte para poder simularlo en pruebas. */
export function irAFuera(url: string): void {
  window.location.assign(url)
}
