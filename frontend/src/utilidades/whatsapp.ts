/**
 * Enlace a WhatsApp con un mensaje. Acepta el número como lo escriba el administrador
 * ("300 123 4567", "+57 300…"); un celular colombiano de 10 dígitos recibe el indicativo 57.
 */
export function enlaceWhatsApp(numero: string, mensaje: string): string | null {
  let digitos = numero.replace(/\D/g, '')
  if (!digitos) return null
  if (digitos.length === 10 && digitos.startsWith('3')) digitos = `57${digitos}`
  return `https://wa.me/${digitos}?text=${encodeURIComponent(mensaje)}`
}
