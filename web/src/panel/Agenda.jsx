import { useEffect, useMemo, useRef, useState } from 'react'
import { ESTADOS, ORIGENES, aFecha, cap, fechaCorta, fechaLarga, get, hhmm, hora, isoFecha, lunesDe, minutos, patch, pesos, post,
  sumaDias, telLindo, whatsapp } from '../api.js'
import { Error, Iniciales, Modal, useCarga } from './comunes.jsx'

const PX = 1.15            // píxeles por minuto en la vista de día
const hoyIso = () => isoFecha(new Date())

export default function Agenda({ usuario }) {
  const [fecha, setFecha] = useState(hoyIso())
  const [vista, setVista] = useState('dia')
  const [canceladas, setCanceladas] = useState(false)
  const [detalle, setDetalle] = useState(null)
  const [nueva, setNueva] = useState(null)
  const desde = vista === 'dia' ? fecha : lunesDe(fecha)
  const hasta = vista === 'dia' ? fecha : sumaDias(desde, 6)
  const { datos, error, recarga } = useCarga(`/api/panel/agenda?desde=${desde}&hasta=${hasta}`)

  // Se refresca sola cada minuto (por si alguien reserva en línea mientras está abierta)
  useEffect(() => { const t = setInterval(recarga, 60_000); return () => clearInterval(t) }, [recarga])

  const citas = useMemo(() => (datos?.citas || []).filter(c => canceladas || c.estado !== 'cancelada'), [datos, canceladas])
  const delDia = datos?.citas.filter(c => c.inicio.startsWith(fecha) && c.estado !== 'cancelada') || []
  const resumen = {
    total: delDia.length,
    atendidas: delDia.filter(c => c.estado === 'completada').length,
    pendientes: delDia.filter(c => c.estado === 'confirmada').length,
    faltas: delDia.filter(c => c.estado === 'no_asistio').length,
    ingreso: delDia.filter(c => c.estado !== 'no_asistio').reduce((s, c) => s + c.precio_centavos, 0),
  }

  return (
    <div className="agenda">
      <div className="agenda-barra">
        <div className="grupo">
          <button type="button" className="btn sec chico" onClick={() => setFecha(sumaDias(fecha, vista === 'dia' ? -1 : -7))} aria-label="Anterior">‹</button>
          <button type="button" className="btn sec chico" onClick={() => setFecha(hoyIso())}>Hoy</button>
          <button type="button" className="btn sec chico" onClick={() => setFecha(sumaDias(fecha, vista === 'dia' ? 1 : 7))} aria-label="Siguiente">›</button>
          <input type="date" value={fecha} onChange={e => e.target.value && setFecha(e.target.value)} aria-label="Ir a la fecha" />
        </div>
        <h2>{vista === 'dia' ? cap(fechaLarga(fecha)) : `Semana del ${fechaCorta(desde)} al ${fechaCorta(hasta)}`}</h2>
        <div className="grupo">
          <div className="segmentado" role="group" aria-label="Vista">
            <button type="button" className={vista === 'dia' ? 'activo' : ''} onClick={() => setVista('dia')}>Día</button>
            <button type="button" className={vista === 'semana' ? 'activo' : ''} onClick={() => setVista('semana')}>Semana</button>
          </div>
          <label className="check"><input type="checkbox" checked={canceladas} onChange={e => setCanceladas(e.target.checked)} /> Canceladas</label>
          <button type="button" className="btn chico" onClick={() => setNueva({ barbero_id: usuario.rol === 'barbero' ? usuario.barbero_id : '', inicio: `${fecha}T10:00` })}>+ Nueva cita</button>
        </div>
      </div>
      <Error texto={error} />
      {vista === 'dia' && datos && <div className="resumen-dia">
        <span><b>{resumen.total}</b> citas</span><span><b>{resumen.atendidas}</b> atendidas</span>
        <span><b>{resumen.pendientes}</b> por atender</span><span><b>{resumen.faltas}</b> faltas</span>
        <span><b>{pesos(resumen.ingreso)}</b> estimado</span>
      </div>}
      {!datos ? <p className="cargando">Cargando agenda…</p> : vista === 'dia'
        ? <VistaDia datos={datos} fecha={fecha} citas={citas} onCita={setDetalle}
                    onHueco={(barbero_id, inicio) => setNueva({ barbero_id, inicio })} />
        : <VistaSemana datos={datos} desde={desde} citas={citas} onCita={setDetalle} onDia={f => { setFecha(f); setVista('dia') }} />}
      {detalle && <DetalleCita cita={detalle} datos={datos} usuario={usuario} onCerrar={() => setDetalle(null)}
                               onGuardado={() => { setDetalle(null); recarga() }} />}
      {nueva && <NuevaCita inicial={nueva} datos={datos} usuario={usuario} onCerrar={() => setNueva(null)}
                           onGuardado={c => { setNueva(null); setFecha(c.inicio.slice(0, 10)); recarga() }} />}
    </div>
  )
}

function turnosDe(datos, barberoId, fecha) {
  const dia = (aFecha(fecha).getDay() + 6) % 7
  return datos.horarios.filter(h => h.barbero_id === barberoId && h.dia_semana === dia).map(h => [minutos(h.inicio), minutos(h.fin)])
}

function VistaDia({ datos, fecha, citas, onCita, onHueco }) {
  const barberos = datos.barberos.filter(b => b.activo || citas.some(c => c.barbero_id === b.id))
  const deHoy = citas.filter(c => c.inicio.startsWith(fecha))
  const todos = barberos.flatMap(b => turnosDe(datos, b.id, fecha))
  const inicioMin = Math.min(9 * 60, ...todos.map(t => t[0]), ...deHoy.map(c => minutos(hora(c.inicio))))
  const finMin = Math.max(19 * 60, ...todos.map(t => t[1]), ...deHoy.map(c => minutos(hora(c.fin))))
  const alto = (finMin - inicioMin) * PX
  const ahora = datos.ahora.startsWith(fecha) ? minutos(hora(datos.ahora)) : null
  const contenedor = useRef(null)

  useEffect(() => {   // al abrir hoy, desplaza a la hora actual
    if (ahora !== null && contenedor.current) contenedor.current.scrollTop = Math.max(0, (ahora - inicioMin - 60) * PX)
  }, [fecha])  // eslint-disable-line react-hooks/exhaustive-deps

  const bloqueosDe = b => datos.bloqueos.filter(x => (x.barbero_id === null || x.barbero_id === b) && x.inicio < `${fecha}T23:59` && x.fin > `${fecha}T00:00`)
  const horas = []
  for (let m = Math.ceil(inicioMin / 60) * 60; m < finMin; m += 60) horas.push(m)

  if (!barberos.length) return <p className="aviso">No hay barberos activos.</p>
  return (
    <div className="dia-scroll" ref={contenedor}>
      <div className="dia-grid" style={{ gridTemplateColumns: `56px repeat(${barberos.length}, minmax(150px, 1fr))` }}>
        <div className="cab-vacia" />
        {barberos.map(b => <div key={b.id} className="cab-barbero"><Iniciales nombre={b.nombre} color={b.color} chico />{b.nombre}</div>)}
        <div className="regla" style={{ height: alto }}>
          {horas.map(m => <span key={m} style={{ top: (m - inicioMin) * PX }}>{hhmm(m)}</span>)}
        </div>
        {barberos.map(b => {
          const turnos = turnosDe(datos, b.id, fecha)
          return (
            <div key={b.id} className="columna" style={{ height: alto }}
                 onClick={e => {
                   if (e.target !== e.currentTarget && !e.target.classList.contains('turno')) return
                   const y = e.clientY - e.currentTarget.getBoundingClientRect().top
                   const m = inicioMin + Math.floor(y / PX / 15) * 15
                   if (turnos.some(([a, z]) => m >= a && m < z)) onHueco(b.id, `${fecha}T${hhmm(m)}`)
                 }}>
              {horas.map(m => <div key={m} className="linea-hora" style={{ top: (m - inicioMin) * PX }} />)}
              {turnos.map(([a, z]) => <div key={a} className="turno" style={{ top: (a - inicioMin) * PX, height: (z - a) * PX }} title="Clic para agendar" />)}
              {bloqueosDe(b.id).map(x => {
                const a = x.inicio.startsWith(fecha) ? minutos(hora(x.inicio)) : inicioMin
                const z = x.fin.startsWith(fecha) ? minutos(hora(x.fin)) : finMin
                return <div key={x.id} className="bloqueo" style={{ top: (Math.max(a, inicioMin) - inicioMin) * PX, height: (Math.min(z, finMin) - Math.max(a, inicioMin)) * PX }}>
                  <span>{x.motivo || 'Bloqueado'}</span></div>
              })}
              {deHoy.filter(c => c.barbero_id === b.id).map(c => {
                const a = minutos(hora(c.inicio)), z = minutos(hora(c.fin))
                return (
                  <button key={c.id} type="button" className={`cita ${ESTADOS[c.estado].clase}`} onClick={() => onCita(c)}
                          style={{ top: (a - inicioMin) * PX + 1, height: (z - a) * PX - 2, '--color': c.color }}
                          title={`${hora(c.inicio)}–${hora(c.fin)} · ${c.cliente} · ${c.servicio} · ${ESTADOS[c.estado].texto}`}>
                    <span className="c-hora">{hora(c.inicio)}{c.estado !== 'confirmada' && <em> · {ESTADOS[c.estado].texto}</em>}</span>
                    <span className="c-cliente">{c.cliente}</span>
                    {(z - a) >= 45 && <span className="c-serv">{c.servicio}</span>}
                  </button>
                )
              })}
              {ahora !== null && ahora >= inicioMin && ahora <= finMin && <div className="ahora" style={{ top: (ahora - inicioMin) * PX }} />}
            </div>
          )
        })}
      </div>
    </div>
  )
}

function VistaSemana({ datos, desde, citas, onCita, onDia }) {
  const dias = Array.from({ length: 7 }, (_, i) => sumaDias(desde, i))
  return (
    <div className="semana">
      {dias.map(d => {
        const suyas = citas.filter(c => c.inicio.startsWith(d))
        const activas = suyas.filter(c => c.estado !== 'cancelada')
        return (
          <section key={d} className={`sem-dia ${d === hoyIso() ? 'hoy' : ''}`}>
            <button type="button" className="sem-cab" onClick={() => onDia(d)}>
              <b>{cap(fechaCorta(d))}</b><span>{activas.length} citas · {pesos(activas.filter(c => c.estado !== 'no_asistio').reduce((s, c) => s + c.precio_centavos, 0))}</span>
            </button>
            {!suyas.length && <p className="vacio">Sin citas</p>}
            {suyas.map(c => (
              <button key={c.id} type="button" className={`sem-cita ${ESTADOS[c.estado].clase}`} style={{ '--color': c.color }} onClick={() => onCita(c)}>
                <span className="punto" /> <b>{hora(c.inicio)}</b> {c.cliente}<small>{c.servicio} · {c.barbero.split(' ')[0]}</small>
              </button>
            ))}
          </section>
        )
      })}
    </div>
  )
}

function SelectorHora({ servicio, barbero, fecha, valor, excluir, onCambio }) {
  const [horas, setHoras] = useState(null)
  useEffect(() => {
    if (!servicio || !fecha) return
    setHoras(null)
    get(`/api/panel/disponibilidad?servicio=${servicio}&fecha=${fecha}${barbero ? `&barbero=${barbero}` : ''}${excluir ? `&excluir=${excluir}` : ''}`)
      .then(r => setHoras(r.horas)).catch(() => setHoras([]))
  }, [servicio, barbero, fecha, excluir])
  if (!servicio) return <p className="nota">Elige primero el servicio.</p>
  if (!horas) return <p className="cargando">Buscando horas…</p>
  if (!horas.length) return <p className="aviso">Sin horas libres ese día{barbero ? ' para ese barbero' : ''}.</p>
  return (
    <div className="horas compactas">
      {horas.map(h => <button key={h.hora} type="button" className={`hora ${valor === h.hora ? 'activo' : ''}`} onClick={() => onCambio(h.hora, h.barberos)}>{h.hora}</button>)}
    </div>
  )
}

function DetalleCita({ cita, datos, usuario, onCerrar, onGuardado }) {
  const [modo, setModo] = useState('ver')
  const [avisar, setAvisar] = useState(true)
  const [notas, setNotas] = useState(cita.notas)
  const [mov, setMov] = useState({ fecha: cita.inicio.slice(0, 10), barbero_id: cita.barbero_id, servicio_id: cita.servicio_id, hora: null })
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const barberos = datos.barberos.filter(b => b.activo && (usuario.rol !== 'barbero' || b.id === usuario.barbero_id))
  const servicios = datos.servicios.filter(s => s.activo && datos.barberos.find(b => b.id === mov.barbero_id)?.servicios.includes(s.id))

  async function guarda(cambio) {
    setOcupado(true); setError('')
    try { await patch(`/api/panel/citas/${cita.id}`, { avisar_cliente: avisar, ...cambio }); onGuardado() } catch (e) { setError(e.message) } finally { setOcupado(false) }
  }
  const pasada = cita.inicio <= datos.ahora
  return (
    <Modal titulo={`${cita.cliente}`} onCerrar={onCerrar}>
      <Error texto={error} />
      <dl className="resumen">
        <dt>Estado</dt><dd><span className={`estado ${ESTADOS[cita.estado].clase}`}>{ESTADOS[cita.estado].texto}</span></dd>
        <dt>Servicio</dt><dd>{cita.servicio} · {pesos(cita.precio_centavos)}</dd>
        <dt>Cuándo</dt><dd>{cap(fechaLarga(cita.inicio))}, {hora(cita.inicio)}–{hora(cita.fin)}</dd>
        <dt>Barbero</dt><dd>{cita.barbero}</dd>
        <dt>Teléfono</dt><dd>{cita.telefono ? <><a href={`tel:${cita.telefono}`}>{telLindo(cita.telefono)}</a> · <a href={whatsapp(cita.telefono)} target="_blank" rel="noopener">WhatsApp</a></> : '—'}</dd>
        <dt>Correo</dt><dd>{cita.correo || '—'}</dd>
        <dt>Reservó por</dt><dd>{ORIGENES[cita.origen]}</dd>
      </dl>
      {modo === 'ver' && <>
        <label className="bloque">Notas<textarea rows={2} maxLength={300} value={notas} onChange={e => setNotas(e.target.value)} /></label>
        {notas !== cita.notas && <button type="button" className="btn chico" disabled={ocupado} onClick={() => guarda({ notas, avisar_cliente: false })}>Guardar notas</button>}
        <div className="acciones">
          {cita.estado === 'confirmada' && <>
            <button type="button" className="btn ok" disabled={ocupado} onClick={() => guarda({ estado: 'completada', avisar_cliente: false })}>✓ Atendida</button>
            <button type="button" className="btn sec" disabled={ocupado || !pasada} title={pasada ? '' : 'Disponible cuando pase la hora de la cita'}
                    onClick={() => guarda({ estado: 'no_asistio', avisar_cliente: false })}>No asistió</button>
            <button type="button" className="btn sec" onClick={() => setModo('mover')}>Mover</button>
            <button type="button" className="btn peligro" onClick={() => setModo('cancelar')}>Cancelar</button>
          </>}
          {cita.estado !== 'confirmada' && <button type="button" className="btn sec" disabled={ocupado} onClick={() => guarda({ estado: 'confirmada', avisar_cliente: false })}>Regresar a confirmada</button>}
        </div>
      </>}
      {modo === 'cancelar' && <div className="confirmar">
        <p>¿Cancelar la cita de {cita.cliente}? El horario quedará libre.</p>
        {cita.correo && <label className="check"><input type="checkbox" checked={avisar} onChange={e => setAvisar(e.target.checked)} /> Avisar al cliente por correo</label>}
        <div className="acciones">
          <button type="button" className="btn peligro" disabled={ocupado} onClick={() => guarda({ estado: 'cancelada' })}>Sí, cancelar</button>
          <button type="button" className="btn sec" onClick={() => setModo('ver')}>Volver</button>
        </div>
      </div>}
      {modo === 'mover' && <div className="form">
        <div className="fila">
          <label>Fecha<input type="date" value={mov.fecha} onChange={e => setMov({ ...mov, fecha: e.target.value, hora: null })} /></label>
          <label>Barbero<select value={mov.barbero_id} onChange={e => setMov({ ...mov, barbero_id: e.target.value, hora: null })}>
            {barberos.map(b => <option key={b.id} value={b.id}>{b.nombre}</option>)}</select></label>
          <label>Servicio<select value={mov.servicio_id} onChange={e => setMov({ ...mov, servicio_id: e.target.value, hora: null })}>
            {servicios.map(s => <option key={s.id} value={s.id}>{s.nombre} ({s.duracion_min} min)</option>)}</select></label>
        </div>
        <SelectorHora servicio={mov.servicio_id} barbero={mov.barbero_id} fecha={mov.fecha} valor={mov.hora} excluir={cita.id} onCambio={h => setMov({ ...mov, hora: h })} />
        {cita.correo && <label className="check"><input type="checkbox" checked={avisar} onChange={e => setAvisar(e.target.checked)} /> Avisar al cliente del cambio</label>}
        <div className="acciones">
          <button type="button" className="btn" disabled={!mov.hora || ocupado}
                  onClick={() => guarda({ inicio: `${mov.fecha}T${mov.hora}`, barbero_id: mov.barbero_id, servicio_id: mov.servicio_id })}>Guardar cambio</button>
          <button type="button" className="btn sec" onClick={() => setModo('ver')}>Volver</button>
        </div>
      </div>}
      <p className="nota"><a href={`#/panel/clientes/${cita.cliente_id}`} onClick={onCerrar}>Ver historial del cliente</a></p>
    </Modal>
  )
}

function NuevaCita({ inicial, datos, usuario, onCerrar, onGuardado }) {
  const soloYo = usuario.rol === 'barbero'
  const barberos = datos.barberos.filter(b => b.activo && (!soloYo || b.id === usuario.barbero_id))
  const [f, setF] = useState({
    barbero_id: inicial.barbero_id || barberos[0]?.id || '', servicio_id: '', fecha: inicial.inicio.slice(0, 10),
    hora: null, cliente: null, nombre: '', telefono: '', correo: '', notas: '', origen: 'recepcion',
  })
  const [q, setQ] = useState('')
  const [encontrados, setEncontrados] = useState([])
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const servicios = datos.servicios.filter(s => s.activo && datos.barberos.find(b => b.id === f.barbero_id)?.servicios.includes(s.id))
  const horaSugerida = hora(inicial.inicio + ':00')

  useEffect(() => {
    if (q.trim().length < 2) { setEncontrados([]); return }
    const t = setTimeout(() => get(`/api/panel/clientes?q=${encodeURIComponent(q)}`).then(r => setEncontrados(r.slice(0, 6))).catch(() => {}), 250)
    return () => clearTimeout(t)
  }, [q])

  async function guardar(e) {
    e.preventDefault()
    setOcupado(true); setError('')
    try {
      const datosCliente = f.cliente ? { cliente_id: f.cliente.id } : { nombre: f.nombre, telefono: f.telefono, correo: f.correo }
      const c = await post('/api/panel/citas', { ...datosCliente, barbero_id: f.barbero_id, servicio_id: f.servicio_id,
        inicio: `${f.fecha}T${f.hora}`, notas: f.notas, origen: f.origen })
      onGuardado(c)
    } catch (err) { setError(err.message) } finally { setOcupado(false) }
  }

  return (
    <Modal titulo="Nueva cita" onCerrar={onCerrar}>
      <form className="form" onSubmit={guardar}>
        <Error texto={error} />
        <fieldset>
          <legend>Cliente</legend>
          {f.cliente ? <p className="elegido">{f.cliente.nombre} · {telLindo(f.cliente.telefono)} <button type="button" className="enlace" onClick={() => setF({ ...f, cliente: null })}>cambiar</button></p> : <>
            <label>Buscar cliente existente<input value={q} onChange={e => setQ(e.target.value)} placeholder="Nombre, teléfono o correo" /></label>
            {encontrados.length > 0 && <ul className="sugerencias">{encontrados.map(c => (
              <li key={c.id}><button type="button" onClick={() => { setF({ ...f, cliente: c }); setQ('') }}>{c.nombre} <small>{telLindo(c.telefono)} · {c.visitas} visitas</small></button></li>))}</ul>}
            <p className="nota">…o escribe los datos de un cliente nuevo:</p>
            <div className="fila">
              <label>Nombre<input required minLength={2} value={f.nombre} onChange={e => setF({ ...f, nombre: e.target.value })} /></label>
              <label>Teléfono<input inputMode="tel" value={f.telefono} onChange={e => setF({ ...f, telefono: e.target.value })} /></label>
              <label>Correo<input type="email" value={f.correo} onChange={e => setF({ ...f, correo: e.target.value })} /></label>
            </div>
          </>}
        </fieldset>
        <div className="fila">
          <label>Barbero<select value={f.barbero_id} onChange={e => setF({ ...f, barbero_id: e.target.value, servicio_id: '', hora: null })}>
            {barberos.map(b => <option key={b.id} value={b.id}>{b.nombre}</option>)}</select></label>
          <label>Servicio<select required value={f.servicio_id} onChange={e => setF({ ...f, servicio_id: e.target.value, hora: null })}>
            <option value="">Elige…</option>
            {servicios.map(s => <option key={s.id} value={s.id}>{s.nombre} · {s.duracion_min} min · {pesos(s.precio_centavos)}</option>)}</select></label>
          <label>Fecha<input type="date" required value={f.fecha} onChange={e => setF({ ...f, fecha: e.target.value, hora: null })} /></label>
        </div>
        <span className="etq">Hora {horaSugerida && !f.hora && <small>(tocaste las {horaSugerida})</small>}</span>
        <SelectorHora servicio={f.servicio_id} barbero={f.barbero_id} fecha={f.fecha} valor={f.hora} onCambio={h => setF({ ...f, hora: h })} />
        <div className="fila">
          <label>¿Cómo llegó?<select value={f.origen} onChange={e => setF({ ...f, origen: e.target.value })}>
            <option value="recepcion">En persona</option><option value="telefono">Por teléfono</option></select></label>
          <label>Notas<input maxLength={300} value={f.notas} onChange={e => setF({ ...f, notas: e.target.value })} /></label>
        </div>
        <div className="acciones">
          <button className="btn" disabled={ocupado || !f.hora || !f.servicio_id}>{ocupado ? 'Guardando…' : f.hora ? `Agendar a las ${f.hora}` : 'Elige la hora'}</button>
          <button type="button" className="btn sec" onClick={onCerrar}>Cancelar</button>
        </div>
      </form>
    </Modal>
  )
}
