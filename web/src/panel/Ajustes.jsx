import { useEffect, useState } from 'react'
import { post, put } from '../api.js'
import { Error, useCarga } from './comunes.jsx'

export default function Ajustes({ usuario, demo }) {
  const esDueno = usuario.rol === 'dueno'
  const { datos } = useCarga(esDueno ? '/api/panel/negocio' : null)
  const [f, setF] = useState(null)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const [clave, setClave] = useState({ actual: '', nueva: '' })
  const [msgClave, setMsgClave] = useState('')
  const [errClave, setErrClave] = useState('')
  const [restableciendo, setRestableciendo] = useState(false)
  useEffect(() => { if (datos) setF(datos) }, [datos])

  async function guardar(e) {
    e.preventDefault(); setMsg(''); setErr('')
    try {
      const n = k => Number(f[k])
      await put('/api/panel/negocio', { ...f, anticipacion_min: n('anticipacion_min'), dias_max: n('dias_max'), intervalo_min: n('intervalo_min'),
        horas_recordatorio: n('horas_recordatorio'), cancelar_hasta_h: n('cancelar_hasta_h') })
      setMsg('Guardado.')
    } catch (x) { setErr(x.message) }
  }
  async function cambiaClave(e) {
    e.preventDefault(); setMsgClave(''); setErrClave('')
    try { await post('/api/auth/clave', clave); setMsgClave('Contraseña cambiada.'); setClave({ actual: '', nueva: '' }) } catch (x) { setErrClave(x.message) }
  }
  async function restablecer() {
    setRestableciendo(true)
    try { await post('/api/panel/demo/restablecer'); setMsg('Datos de la demo restablecidos.') } catch (x) { setErr(x.message) } finally { setRestableciendo(false) }
  }
  const campo = (k, etiqueta, props = {}) => <label>{etiqueta}<input value={f[k]} onChange={e => setF({ ...f, [k]: e.target.value })} {...props} /></label>

  return (
    <div className="dos-columnas">
      {esDueno && <section className="tarjeta">
        <h2>Negocio</h2>
        {!f ? <p className="cargando">Cargando…</p> : <form className="form" onSubmit={guardar}>
          <Error texto={err} />{msg && <p className="aviso ok">{msg}</p>}
          {campo('nombre', 'Nombre', { required: true, minLength: 2 })}
          {campo('lema', 'Frase de la página de reservas')}
          <div className="fila">{campo('telefono', 'Teléfono')}{campo('direccion', 'Dirección')}</div>
          <h3 className="subt">Reglas de la reserva en línea</h3>
          <div className="fila">
            {campo('anticipacion_min', 'Anticipación mínima (minutos)', { type: 'number', min: 0 })}
            {campo('dias_max', 'Reservar hasta (días adelante)', { type: 'number', min: 1, max: 120 })}
          </div>
          <div className="fila">
            {campo('intervalo_min', 'Ofrecer horarios cada (min)', { type: 'number', min: 5, max: 120, step: 5 })}
            {campo('cancelar_hasta_h', 'Cancelar o cambiar hasta (horas antes)', { type: 'number', min: 0, max: 72 })}
          </div>
          {campo('horas_recordatorio', 'Mandar recordatorio (horas antes)', { type: 'number', min: 1, max: 72 })}
          <button className="btn">Guardar</button>
        </form>}
      </section>}
      <section className="tarjeta">
        <h2>Mi contraseña</h2>
        <form className="form" onSubmit={cambiaClave}>
          <Error texto={errClave} />{msgClave && <p className="aviso ok">{msgClave}</p>}
          <label>Contraseña actual<input type="password" autoComplete="current-password" required value={clave.actual} onChange={e => setClave({ ...clave, actual: e.target.value })} /></label>
          <label>Nueva (8 o más, con letras y números)<input type="password" autoComplete="new-password" required minLength={8} value={clave.nueva} onChange={e => setClave({ ...clave, nueva: e.target.value })} /></label>
          <button className="btn">Cambiar contraseña</button>
        </form>
        {demo && esDueno && <>
          <h2 className="separado">Demo</h2>
          <p className="nota">Vuelve a cargar los datos ficticios (borra lo que se haya agregado o movido).</p>
          <button type="button" className="btn sec" disabled={restableciendo} onClick={restablecer}>{restableciendo ? 'Restableciendo…' : 'Restablecer datos de la demo'}</button>
        </>}
      </section>
    </div>
  )
}
