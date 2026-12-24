// Llamadas a la API. Las que cambian datos llevan la cabecera X-Agenda (protección contra CSRF).
export async function api(ruta, { metodo = 'GET', datos } = {}) {
  const r = await fetch(ruta, {
    method: metodo,
    credentials: 'same-origin',
    headers: {
      ...(datos !== undefined ? { 'Content-Type': 'application/json' } : {}),
      ...(metodo !== 'GET' ? { 'X-Agenda': '1' } : {}),
    },
    body: datos !== undefined ? JSON.stringify(datos) : undefined,
  })
  if (!r.ok) {
    let mensaje = `Error ${r.status}`
    try {
      const j = await r.json()
      if (typeof j.detail === 'string') mensaje = j.detail
      else if (Array.isArray(j.detail)) mensaje = j.detail.map(d => d.msg).join('. ')
    } catch { /* sin cuerpo */ }
    const e = new Error(mensaje)
    e.status = r.status
    throw e
  }
  const tipo = r.headers.get('content-type') || ''
  return tipo.includes('json') ? r.json() : r.text()
}

export const get = ruta => api(ruta)
export const post = (ruta, datos = {}) => api(ruta, { metodo: 'POST', datos })
export const put = (ruta, datos) => api(ruta, { metodo: 'PUT', datos })
export const patch = (ruta, datos) => api(ruta, { metodo: 'PATCH', datos })
export const del = ruta => api(ruta, { metodo: 'DELETE' })

// ------------------------------------------------------------------ formatos
const DIAS = ['domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado']
const DIAS_CORTOS = ['dom', 'lun', 'mar', 'mié', 'jue', 'vie', 'sáb']
const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']
const MESES_CORTOS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']

export const DIAS_SEMANA = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']   // 0 = lunes, como la API

export const cap = s => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s)

export const pesos = c => (c / 100).toLocaleString('es-MX', { style: 'currency', currency: 'MXN', maximumFractionDigits: c % 100 ? 2 : 0 })

// "2026-12-24" → Date local sin desfase de zona
export const aFecha = iso => { const [a, m, d] = iso.slice(0, 10).split('-').map(Number); return new Date(a, m - 1, d) }
export const isoFecha = f => `${f.getFullYear()}-${String(f.getMonth() + 1).padStart(2, '0')}-${String(f.getDate()).padStart(2, '0')}`
export const sumaDias = (iso, n) => { const f = aFecha(iso); f.setDate(f.getDate() + n); return isoFecha(f) }
export const hora = iso => iso.slice(11, 16)
export const fechaLarga = iso => { const f = aFecha(iso); return `${DIAS[f.getDay()]} ${f.getDate()} de ${MESES[f.getMonth()]}` }
export const fechaCorta = iso => { const f = aFecha(iso); return `${DIAS_CORTOS[f.getDay()]} ${f.getDate()} ${MESES_CORTOS[f.getMonth()]}` }
export const diaSemanaCorto = iso => DIAS_CORTOS[aFecha(iso).getDay()]
export const diaMes = iso => aFecha(iso).getDate()
export const mesCorto = iso => MESES_CORTOS[aFecha(iso).getMonth()]
export const minutos = hhmm => { const [h, m] = hhmm.split(':').map(Number); return h * 60 + m }
export const hhmm = min => `${String(Math.floor(min / 60)).padStart(2, '0')}:${String(min % 60).padStart(2, '0')}`
export const lunesDe = iso => { const f = aFecha(iso); const d = (f.getDay() + 6) % 7; f.setDate(f.getDate() - d); return isoFecha(f) }

export const ESTADOS = {
  confirmada: { texto: 'Confirmada', clase: 'e-conf' },
  completada: { texto: 'Atendida', clase: 'e-ok' },
  no_asistio: { texto: 'No asistió', clase: 'e-falta' },
  cancelada: { texto: 'Cancelada', clase: 'e-canc' },
}
export const ORIGENES = { en_linea: 'En línea', recepcion: 'Recepción', telefono: 'Teléfono' }
export const ROLES = { dueno: 'Dueño', recepcion: 'Recepción', barbero: 'Barbero' }

export const telLindo = t => (t && t.length === 10 ? `${t.slice(0, 3)} ${t.slice(3, 6)} ${t.slice(6)}` : t || '')
export const whatsapp = t => (t ? `https://wa.me/52${t}` : null)
