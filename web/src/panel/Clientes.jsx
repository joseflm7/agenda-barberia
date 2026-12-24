import { useEffect, useState } from 'react'
import { ESTADOS, fechaCorta, hora, pesos, put, telLindo, whatsapp } from '../api.js'
import { Error, Modal, useCarga } from './comunes.jsx'

const idEnRuta = () => window.location.hash.split('/')[3] || null

export default function Clientes({ usuario }) {
  const [q, setQ] = useState('')
  const [busca, setBusca] = useState('')
  const [abierto, setAbierto] = useState(idEnRuta())
  const { datos, error, recarga } = useCarga(`/api/panel/clientes?q=${encodeURIComponent(busca)}`)

  useEffect(() => { const t = setTimeout(() => setBusca(q), 250); return () => clearTimeout(t) }, [q])
  useEffect(() => {
    const f = () => setAbierto(idEnRuta())
    window.addEventListener('hashchange', f)
    return () => window.removeEventListener('hashchange', f)
  }, [])

  return (
    <div>
      <div className="encabezado-seccion">
        <h2>Clientes</h2>
        <input type="search" placeholder="Buscar por nombre, teléfono o correo" value={q} onChange={e => setQ(e.target.value)} aria-label="Buscar cliente" />
      </div>
      <Error texto={error} />
      {!datos ? <p className="cargando">Cargando…</p> : (
        <div className="tabla-envoltura">
          <table className="tabla">
            <thead><tr><th>Cliente</th><th>Teléfono</th><th className="num">Visitas</th><th className="num">Faltas</th><th className="num">Gastado</th><th>Última visita</th><th>Próxima cita</th></tr></thead>
            <tbody>
              {datos.map(c => (
                <tr key={c.id} className="clic" onClick={() => { window.location.hash = `#/panel/clientes/${c.id}` }}>
                  <td><b>{c.nombre}</b>{c.correo && <small className="bloque">{c.correo}</small>}</td>
                  <td>{telLindo(c.telefono)}</td>
                  <td className="num">{c.visitas}</td>
                  <td className={`num ${c.faltas >= 2 ? 'alerta' : ''}`}>{c.faltas}</td>
                  <td className="num">{pesos(c.gastado)}</td>
                  <td>{c.ultima ? fechaCorta(c.ultima) : '—'}</td>
                  <td>{c.proxima ? `${fechaCorta(c.proxima)} ${hora(c.proxima)}` : '—'}</td>
                </tr>
              ))}
              {!datos.length && <tr><td colSpan={7} className="vacio">No encontramos clientes con esa búsqueda.</td></tr>}
            </tbody>
          </table>
        </div>
      )}
      {abierto && <FichaCliente id={abierto} usuario={usuario} onCerrar={() => { window.location.hash = '#/panel/clientes' }} onGuardado={recarga} />}
    </div>
  )
}

function FichaCliente({ id, usuario, onCerrar, onGuardado }) {
  const { datos, error, recarga } = useCarga(`/api/panel/clientes/${id}`)
  const [edita, setEdita] = useState(null)
  const [err, setErr] = useState('')
  const puedeEditar = usuario.rol !== 'barbero'
  async function guardar(e) {
    e.preventDefault()
    try { await put(`/api/panel/clientes/${id}`, edita); setEdita(null); recarga(); onGuardado() } catch (x) { setErr(x.message) }
  }
  const hechas = datos?.historial.filter(h => h.estado === 'completada') || []
  return (
    <Modal titulo={datos?.nombre || 'Cliente'} onCerrar={onCerrar} ancho="720px">
      <Error texto={error || err} />
      {!datos ? <p className="cargando">Cargando…</p> : edita ? (
        <form className="form" onSubmit={guardar}>
          <div className="fila">
            <label>Nombre<input required minLength={2} value={edita.nombre} onChange={e => setEdita({ ...edita, nombre: e.target.value })} /></label>
            <label>Teléfono<input value={edita.telefono} onChange={e => setEdita({ ...edita, telefono: e.target.value })} /></label>
            <label>Correo<input type="email" value={edita.correo} onChange={e => setEdita({ ...edita, correo: e.target.value })} /></label>
          </div>
          <label>Notas (preferencias, alergias…)<textarea rows={3} maxLength={500} value={edita.notas} onChange={e => setEdita({ ...edita, notas: e.target.value })} /></label>
          <div className="acciones"><button className="btn">Guardar</button><button type="button" className="btn sec" onClick={() => setEdita(null)}>Cancelar</button></div>
        </form>
      ) : <>
        <dl className="resumen">
          <dt>Teléfono</dt><dd>{datos.telefono ? <><a href={`tel:${datos.telefono}`}>{telLindo(datos.telefono)}</a> · <a href={whatsapp(datos.telefono)} target="_blank" rel="noopener">WhatsApp</a></> : '—'}</dd>
          <dt>Correo</dt><dd>{datos.correo || '—'}</dd>
          <dt>Visitas</dt><dd>{hechas.length} · {pesos(hechas.reduce((s, h) => s + h.precio_centavos, 0))} en total</dd>
          <dt>Notas</dt><dd>{datos.notas || '—'}</dd>
        </dl>
        {puedeEditar && <button type="button" className="btn sec chico" onClick={() => setEdita({ nombre: datos.nombre, telefono: datos.telefono, correo: datos.correo, notas: datos.notas })}>Editar datos</button>}
        <h3 className="subt">Historial</h3>
        <div className="tabla-envoltura">
          <table className="tabla compacta">
            <thead><tr><th>Fecha</th><th>Servicio</th><th>Barbero</th><th>Estado</th><th className="num">Precio</th></tr></thead>
            <tbody>{datos.historial.map(h => (
              <tr key={h.id}><td>{fechaCorta(h.inicio)} {hora(h.inicio)}</td><td>{h.servicio}</td><td>{h.barbero}</td>
                <td><span className={`estado ${ESTADOS[h.estado].clase}`}>{ESTADOS[h.estado].texto}</span></td><td className="num">{pesos(h.precio_centavos)}</td></tr>))}
              {!datos.historial.length && <tr><td colSpan={5} className="vacio">Sin citas.</td></tr>}
            </tbody>
          </table>
        </div>
      </>}
    </Modal>
  )
}
