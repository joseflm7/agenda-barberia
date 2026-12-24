import { useState } from 'react'
import { del, fechaCorta, hora, isoFecha, post } from '../api.js'
import { Error, useCarga } from './comunes.jsx'

// Vacaciones, permisos y días cerrados: quitan esas horas de la reserva en línea.
export default function Ausencias({ usuario }) {
  const { datos, error, recarga } = useCarga('/api/panel/bloqueos')
  const agenda = useCarga(`/api/panel/agenda?desde=${isoFecha(new Date())}`)
  const soloYo = usuario.rol === 'barbero'
  const hoy = isoFecha(new Date())
  const [f, setF] = useState({ barbero_id: soloYo ? usuario.barbero_id : '', desde: hoy, hora_desde: '00:00', hasta: hoy, hora_hasta: '23:59', motivo: '' })
  const [err, setErr] = useState('')
  const [afectadas, setAfectadas] = useState(null)

  async function guardar(e) {
    e.preventDefault()
    setErr(''); setAfectadas(null)
    try {
      const r = await post('/api/panel/bloqueos', { barbero_id: f.barbero_id || null, inicio: `${f.desde}T${f.hora_desde}`, fin: `${f.hasta}T${f.hora_hasta}`, motivo: f.motivo })
      setAfectadas(r.citas_afectadas); setF({ ...f, motivo: '' }); recarga()
    } catch (x) { setErr(x.message) }
  }
  async function borrar(id) {
    try { await del(`/api/panel/bloqueos/${id}`); recarga() } catch (x) { setErr(x.message) }
  }
  const barberos = (agenda.datos?.barberos || []).filter(b => !soloYo || b.id === usuario.barbero_id)

  return (
    <div className="dos-columnas">
      <section className="tarjeta">
        <h2>Nueva ausencia o día cerrado</h2>
        <p className="nota">En esas horas no se podrá reservar en línea. Las citas que ya estaban se listan para que las reacomodes.</p>
        <form className="form" onSubmit={guardar}>
          <Error texto={err} />
          <label>¿Quién?<select value={f.barbero_id} onChange={e => setF({ ...f, barbero_id: e.target.value })} disabled={soloYo}>
            {!soloYo && <option value="">Todo el negocio (cerrado)</option>}
            {barberos.map(b => <option key={b.id} value={b.id}>{b.nombre}</option>)}</select></label>
          <div className="fila">
            <label>Desde<input type="date" required value={f.desde} onChange={e => setF({ ...f, desde: e.target.value, hasta: e.target.value > f.hasta ? e.target.value : f.hasta })} /></label>
            <label>Hora<input type="time" required value={f.hora_desde} onChange={e => setF({ ...f, hora_desde: e.target.value })} /></label>
          </div>
          <div className="fila">
            <label>Hasta<input type="date" required value={f.hasta} onChange={e => setF({ ...f, hasta: e.target.value })} /></label>
            <label>Hora<input type="time" required value={f.hora_hasta} onChange={e => setF({ ...f, hora_hasta: e.target.value })} /></label>
          </div>
          <label>Motivo<input maxLength={120} placeholder="Vacaciones, cita médica, día festivo…" value={f.motivo} onChange={e => setF({ ...f, motivo: e.target.value })} /></label>
          <button className="btn">Guardar</button>
        </form>
        {afectadas && (afectadas.length ? <div className="aviso">
          <b>Ojo: {afectadas.length} cita{afectadas.length > 1 ? 's' : ''} ya estaba{afectadas.length > 1 ? 'n' : ''} en ese horario.</b> Muévelas o cancélalas desde la agenda:
          <ul>{afectadas.map(c => <li key={c.id}>{fechaCorta(c.inicio)} {hora(c.inicio)} · {c.cliente} ({c.barbero})</li>)}</ul>
        </div> : <p className="aviso ok">Guardado. No había citas en ese horario.</p>)}
      </section>
      <section className="tarjeta">
        <h2>Próximas ausencias</h2>
        <Error texto={error} />
        {!datos ? <p className="cargando">Cargando…</p> : !datos.length ? <p className="vacio">No hay ausencias programadas.</p> : (
          <ul className="lista">
            {datos.map(b => (
              <li key={b.id}>
                <span><b>{b.barbero || 'Todo el negocio'}</b> · {b.motivo || 'Sin motivo'}
                  <small className="bloque">{fechaCorta(b.inicio)} {hora(b.inicio)} → {fechaCorta(b.fin)} {hora(b.fin)}</small></span>
                {(!soloYo || b.barbero_id === usuario.barbero_id) && <button type="button" className="btn sec chico" onClick={() => borrar(b.id)}>Quitar</button>}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}
