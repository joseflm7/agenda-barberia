import { useState } from 'react'
import { pesos, post, put } from '../api.js'
import { Error, Modal, useCarga } from './comunes.jsx'

export default function Servicios() {
  const { datos, error, recarga } = useCarga('/api/panel/servicios')
  const [edita, setEdita] = useState(null)
  const [err, setErr] = useState('')
  async function guardar(e) {
    e.preventDefault()
    const cuerpo = { nombre: edita.nombre, descripcion: edita.descripcion, duracion_min: Number(edita.duracion_min),
      precio_centavos: Math.round(Number(edita.precio) * 100), activo: edita.activo }
    try { edita.id ? await put(`/api/panel/servicios/${edita.id}`, cuerpo) : await post('/api/panel/servicios', cuerpo); setEdita(null); recarga() }
    catch (x) { setErr(x.message) }
  }
  return (
    <div>
      <div className="encabezado-seccion">
        <h2>Servicios</h2>
        <button type="button" className="btn chico" onClick={() => { setErr(''); setEdita({ nombre: '', descripcion: '', duracion_min: 30, precio: 150, activo: true }) }}>+ Nuevo servicio</button>
      </div>
      <Error texto={error} />
      {datos && <div className="tabla-envoltura"><table className="tabla">
        <thead><tr><th>Servicio</th><th className="num">Duración</th><th className="num">Precio</th><th>Estado</th><th /></tr></thead>
        <tbody>{datos.map(s => (
          <tr key={s.id} className={s.activo ? '' : 'apagado'}>
            <td><b>{s.nombre}</b><small className="bloque">{s.descripcion}</small></td>
            <td className="num">{s.duracion_min} min</td><td className="num">{pesos(s.precio_centavos)}</td>
            <td>{s.activo ? 'Se ofrece' : 'Oculto'}</td>
            <td><button type="button" className="btn sec chico" onClick={() => { setErr(''); setEdita({ ...s, precio: s.precio_centavos / 100 }) }}>Editar</button></td>
          </tr>))}</tbody>
      </table></div>}
      <p className="nota">Qué barbero hace cada servicio se elige en Equipo. Un servicio oculto deja de aparecer en la reserva en línea, pero sus citas se conservan.</p>
      {edita && <Modal titulo={edita.id ? 'Editar servicio' : 'Nuevo servicio'} onCerrar={() => setEdita(null)}>
        <form className="form" onSubmit={guardar}>
          <Error texto={err} />
          <label>Nombre<input required minLength={2} maxLength={60} value={edita.nombre} onChange={e => setEdita({ ...edita, nombre: e.target.value })} /></label>
          <label>Descripción<input maxLength={200} value={edita.descripcion} onChange={e => setEdita({ ...edita, descripcion: e.target.value })} /></label>
          <div className="fila">
            <label>Duración (min)<input type="number" min={5} max={480} step={5} required value={edita.duracion_min} onChange={e => setEdita({ ...edita, duracion_min: e.target.value })} /></label>
            <label>Precio (MXN)<input type="number" min={0} step="0.01" required value={edita.precio} onChange={e => setEdita({ ...edita, precio: e.target.value })} /></label>
          </div>
          <label className="check"><input type="checkbox" checked={edita.activo} onChange={e => setEdita({ ...edita, activo: e.target.checked })} /> Se ofrece en la reserva en línea</label>
          <div className="acciones"><button className="btn">Guardar</button><button type="button" className="btn sec" onClick={() => setEdita(null)}>Cancelar</button></div>
        </form>
      </Modal>}
    </div>
  )
}
