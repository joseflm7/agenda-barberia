import { useState } from 'react'
import { DIAS_SEMANA, ROLES, fechaCorta, hora, post, put } from '../api.js'
import { Error, Iniciales, Modal, useCarga } from './comunes.jsx'

const COLORES = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647']

export default function Equipo({ usuario, demo }) {
  const barberos = useCarga('/api/panel/barberos')
  const servicios = useCarga('/api/panel/servicios')
  const usuarios = useCarga('/api/panel/usuarios')
  const [edita, setEdita] = useState(null)
  const [horario, setHorario] = useState(null)
  const [user, setUser] = useState(null)

  return (
    <div>
      <div className="encabezado-seccion">
        <h2>Barberos</h2>
        <button type="button" className="btn chico" onClick={() => setEdita({ nombre: '', bio: '', color: COLORES[(barberos.datos?.length || 0) % 8], activo: true, servicios: [] })}>+ Nuevo barbero</button>
      </div>
      <Error texto={barberos.error} />
      <div className="tarjetas">
        {barberos.datos?.map(b => (
          <article key={b.id} className={`tarjeta barbero ${b.activo ? '' : 'apagado'}`}>
            <header><Iniciales nombre={b.nombre} color={b.color} /><div><h3>{b.nombre}</h3><small>{b.activo ? b.bio : 'Inactivo'}</small></div></header>
            <p className="etq">Servicios</p>
            <p>{servicios.datos?.filter(s => b.servicios.includes(s.id)).map(s => s.nombre).join(', ') || '—'}</p>
            <p className="etq">Horario</p>
            <ul className="horario-resumen">{DIAS_SEMANA.map((d, i) => {
              const t = b.horario.filter(h => h.dia_semana === i)
              return <li key={d}><span>{d.slice(0, 3)}</span>{t.length ? t.map(h => `${h.inicio}–${h.fin}`).join(', ') : <em>descansa</em>}</li>
            })}</ul>
            <div className="acciones">
              <button type="button" className="btn sec chico" onClick={() => setEdita({ ...b })}>Editar</button>
              <button type="button" className="btn sec chico" onClick={() => setHorario(b)}>Horario</button>
            </div>
          </article>
        ))}
      </div>

      <div className="encabezado-seccion"><h2>Usuarios del panel</h2>
        <button type="button" className="btn chico" onClick={() => setUser({ nombre: '', correo: '', rol: 'recepcion', barbero_id: null, activo: true, clave: '' })}>+ Nuevo usuario</button></div>
      <Error texto={usuarios.error} />
      {usuarios.datos && <div className="tabla-envoltura"><table className="tabla">
        <thead><tr><th>Nombre</th><th>Correo</th><th>Rol</th><th>Barbero</th><th>Estado</th><th /></tr></thead>
        <tbody>{usuarios.datos.map(u => (
          <tr key={u.id} className={u.activo ? '' : 'apagado'}><td><b>{u.nombre}</b>{u.id === usuario.id && <small> (tú)</small>}</td><td>{u.correo}</td><td>{ROLES[u.rol]}</td>
            <td>{u.barbero || '—'}</td><td>{u.activo ? 'Activo' : 'Sin acceso'}</td>
            <td><button type="button" className="btn sec chico" onClick={() => setUser({ ...u, clave: '' })}>Editar</button></td></tr>))}</tbody>
      </table></div>}
      <p className="nota">Dueño: todo. Recepción: agenda y clientes de todos, sin reportes de ingresos ni configuración. Barbero: solo su agenda y sus números.
        {demo && ' En la demo los tres usuarios de prueba no se pueden modificar; crea uno nuevo para probar.'}</p>

      {edita && <EditaBarbero b={edita} servicios={servicios.datos || []} onCerrar={() => setEdita(null)} onGuardado={() => { setEdita(null); barberos.recarga() }} />}
      {horario && <EditaHorario b={horario} onCerrar={() => setHorario(null)} onGuardado={() => barberos.recarga()} />}
      {user && <EditaUsuario u={user} barberos={barberos.datos || []} onCerrar={() => setUser(null)} onGuardado={() => { setUser(null); usuarios.recarga() }} />}
    </div>
  )
}

function EditaBarbero({ b, servicios, onCerrar, onGuardado }) {
  const [f, setF] = useState(b)
  const [err, setErr] = useState('')
  async function guardar(e) {
    e.preventDefault()
    const cuerpo = { nombre: f.nombre, bio: f.bio, color: f.color, activo: f.activo, servicios: f.servicios }
    try { f.id ? await put(`/api/panel/barberos/${f.id}`, cuerpo) : await post('/api/panel/barberos', cuerpo); onGuardado() } catch (x) { setErr(x.message) }
  }
  const alterna = id => setF({ ...f, servicios: f.servicios.includes(id) ? f.servicios.filter(x => x !== id) : [...f.servicios, id] })
  return (
    <Modal titulo={f.id ? `Editar a ${b.nombre}` : 'Nuevo barbero'} onCerrar={onCerrar}>
      <form className="form" onSubmit={guardar}>
        <Error texto={err} />
        <label>Nombre<input required minLength={2} value={f.nombre} onChange={e => setF({ ...f, nombre: e.target.value })} /></label>
        <label>Presentación (se ve al reservar)<input maxLength={200} value={f.bio} onChange={e => setF({ ...f, bio: e.target.value })} /></label>
        <span className="etq">Color en la agenda</span>
        <div className="colores">{COLORES.map(c => <button key={c} type="button" className={f.color === c ? 'activo' : ''} style={{ background: c }} aria-label={`Color ${c}`} onClick={() => setF({ ...f, color: c })} />)}</div>
        <span className="etq">Servicios que hace</span>
        <div className="checks">{servicios.map(s => <label key={s.id} className="check"><input type="checkbox" checked={f.servicios.includes(s.id)} onChange={() => alterna(s.id)} /> {s.nombre}</label>)}</div>
        <label className="check"><input type="checkbox" checked={f.activo} onChange={e => setF({ ...f, activo: e.target.checked })} /> Activo (aparece en la reserva en línea)</label>
        <div className="acciones"><button className="btn">Guardar</button><button type="button" className="btn sec" onClick={onCerrar}>Cancelar</button></div>
      </form>
    </Modal>
  )
}

function EditaHorario({ b, onCerrar, onGuardado }) {
  const inicial = DIAS_SEMANA.map((_, i) => {
    const t = b.horario.filter(h => h.dia_semana === i)
    return { trabaja: t.length > 0, turnos: t.length ? t.map(h => ({ inicio: h.inicio, fin: h.fin })) : [{ inicio: '10:00', fin: '19:00' }] }
  })
  const [dias, setDias] = useState(inicial)
  const [err, setErr] = useState('')
  const [fuera, setFuera] = useState(null)
  const cambia = (i, cambio) => setDias(dias.map((d, j) => (j === i ? { ...d, ...cambio } : d)))
  async function guardar(e) {
    e.preventDefault()
    const turnos = dias.flatMap((d, i) => (d.trabaja ? d.turnos.map(t => ({ dia_semana: i, ...t })) : []))
    try { const r = await put(`/api/panel/barberos/${b.id}/horario`, turnos); setFuera(r.citas_fuera_de_horario); onGuardado(); if (!r.citas_fuera_de_horario.length) onCerrar() }
    catch (x) { setErr(x.message) }
  }
  return (
    <Modal titulo={`Horario de ${b.nombre}`} onCerrar={onCerrar} ancho="640px">
      <form className="form" onSubmit={guardar}>
        <Error texto={err} />
        <p className="nota">Para un descanso a mediodía, usa dos turnos (por ejemplo 10:00–14:00 y 15:00–20:00).</p>
        {dias.map((d, i) => (
          <div key={i} className="dia-horario">
            <label className="check dia-nombre"><input type="checkbox" checked={d.trabaja} onChange={e => cambia(i, { trabaja: e.target.checked })} /> {DIAS_SEMANA[i]}</label>
            {d.trabaja ? <div className="turnos">
              {d.turnos.map((t, k) => (
                <span key={k} className="turno-edit">
                  <input type="time" value={t.inicio} aria-label="Entrada" onChange={e => cambia(i, { turnos: d.turnos.map((x, z) => (z === k ? { ...x, inicio: e.target.value } : x)) })} />–
                  <input type="time" value={t.fin} aria-label="Salida" onChange={e => cambia(i, { turnos: d.turnos.map((x, z) => (z === k ? { ...x, fin: e.target.value } : x)) })} />
                  {d.turnos.length > 1 && <button type="button" className="x" aria-label="Quitar turno" onClick={() => cambia(i, { turnos: d.turnos.filter((_, z) => z !== k) })}>×</button>}
                </span>
              ))}
              {d.turnos.length < 3 && <button type="button" className="enlace" onClick={() => cambia(i, { turnos: [...d.turnos, { inicio: '16:00', fin: '20:00' }] })}>+ turno</button>}
            </div> : <em className="descansa">Descansa</em>}
          </div>
        ))}
        {fuera?.length > 0 && <div className="aviso"><b>Guardado, pero {fuera.length} cita{fuera.length > 1 ? 's quedaron' : ' quedó'} fuera del nuevo horario:</b>
          <ul>{fuera.map(c => <li key={c.id}>{fechaCorta(c.inicio)} {hora(c.inicio)} · {c.cliente}</li>)}</ul>Muévelas desde la agenda.</div>}
        <div className="acciones"><button className="btn">Guardar horario</button><button type="button" className="btn sec" onClick={onCerrar}>Cerrar</button></div>
      </form>
    </Modal>
  )
}

function EditaUsuario({ u, barberos, onCerrar, onGuardado }) {
  const [f, setF] = useState(u)
  const [err, setErr] = useState('')
  async function guardar(e) {
    e.preventDefault()
    const cuerpo = { nombre: f.nombre, correo: f.correo, rol: f.rol, barbero_id: f.rol === 'barbero' ? f.barbero_id : null, activo: f.activo, clave: f.clave || null }
    try { f.id ? await put(`/api/panel/usuarios/${f.id}`, cuerpo) : await post('/api/panel/usuarios', cuerpo); onGuardado() } catch (x) { setErr(x.message) }
  }
  return (
    <Modal titulo={f.id ? `Editar a ${u.nombre}` : 'Nuevo usuario'} onCerrar={onCerrar}>
      <form className="form" onSubmit={guardar}>
        <Error texto={err} />
        <div className="fila">
          <label>Nombre<input required minLength={2} value={f.nombre} onChange={e => setF({ ...f, nombre: e.target.value })} /></label>
          <label>Correo<input type="email" required value={f.correo} onChange={e => setF({ ...f, correo: e.target.value })} /></label>
        </div>
        <div className="fila">
          <label>Rol<select value={f.rol} onChange={e => setF({ ...f, rol: e.target.value })}>
            {Object.entries(ROLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          {f.rol === 'barbero' && <label>¿Qué barbero es?<select required value={f.barbero_id || ''} onChange={e => setF({ ...f, barbero_id: e.target.value })}>
            <option value="">Elige…</option>{barberos.map(b => <option key={b.id} value={b.id}>{b.nombre}</option>)}</select></label>}
        </div>
        <label>{f.id ? 'Nueva contraseña (déjala vacía para no cambiarla)' : 'Contraseña inicial'}
          <input type="password" autoComplete="new-password" required={!f.id} minLength={8} value={f.clave} onChange={e => setF({ ...f, clave: e.target.value })} /></label>
        <label className="check"><input type="checkbox" checked={f.activo} onChange={e => setF({ ...f, activo: e.target.checked })} /> Puede entrar al panel</label>
        <div className="acciones"><button className="btn">Guardar</button><button type="button" className="btn sec" onClick={onCerrar}>Cancelar</button></div>
      </form>
    </Modal>
  )
}
