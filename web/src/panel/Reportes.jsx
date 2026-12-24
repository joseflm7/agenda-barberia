import { useMemo, useState } from 'react'
import { BarElement, CategoryScale, Chart as ChartJS, LinearScale, Tooltip } from 'chart.js'
import { Bar } from 'react-chartjs-2'
import { DIAS_SEMANA, ORIGENES, fechaCorta, isoFecha, pesos, sumaDias } from '../api.js'
import { Error, Iniciales, useCarga } from './comunes.jsx'

ChartJS.register(CategoryScale, LinearScale, BarElement, Tooltip)

const AZUL = '#257de0'
const RAMPA = ['#cce3fd', '#b6d5f8', '#9dc8f7', '#84b9f3', '#6aabf1', '#519ced', '#338ced', '#257de0', '#2370cd', '#1b64be', '#1757ac', '#0f4a96', '#0e3d7e']
const TEXTO_2 = '#666666'
const REJILLA = '#ececec'

function periodos(hoy) {
  const d = new Date(hoy + 'T00:00')
  const inicioMes = isoFecha(new Date(d.getFullYear(), d.getMonth(), 1))
  const finMesPasado = sumaDias(inicioMes, -1)
  const inicioMesPasado = isoFecha(new Date(d.getFullYear(), d.getMonth() - 1, 1))
  return {
    '7': ['Últimos 7 días', sumaDias(hoy, -6), hoy],
    '30': ['Últimos 30 días', sumaDias(hoy, -29), hoy],
    mes: ['Este mes', inicioMes, hoy],
    pasado: ['Mes pasado', inicioMesPasado, finMesPasado],
    '90': ['Últimos 90 días', sumaDias(hoy, -89), hoy],
  }
}

function Kpi({ titulo, valor, detalle, tono }) {
  return <div className="kpi"><span className="kpi-t">{titulo}</span><b className="kpi-v">{valor}</b>{detalle && <span className={`kpi-d ${tono || ''}`}>{detalle}</span>}</div>
}

export default function Reportes({ usuario }) {
  const hoy = isoFecha(new Date())
  const opciones = periodos(hoy)
  const [periodo, setPeriodo] = useState('30')
  const [barbero, setBarbero] = useState('')
  const [tabla, setTabla] = useState(false)
  const [, desde, hasta] = opciones[periodo]
  const q = `desde=${desde}&hasta=${hasta}${barbero ? `&barbero=${barbero}` : ''}`
  const { datos: r, error } = useCarga(`/api/panel/reportes?${q}`)
  const barberos = useCarga(usuario.rol === 'dueno' ? '/api/panel/barberos' : null)

  const t = r?.totales
  const cambio = t && t.ingresos_previos ? Math.round(100 * (t.ingresos - t.ingresos_previos) / t.ingresos_previos) : null

  const grafica = useMemo(() => r && ({
    data: {
      labels: r.por_dia.map(d => fechaCorta(d.fecha)),
      datasets: [{ data: r.por_dia.map(d => d.ingresos / 100), backgroundColor: AZUL, hoverBackgroundColor: '#1b64be',
        borderRadius: { topLeft: 4, topRight: 4 }, borderSkipped: 'bottom', maxBarThickness: 28, categoryPercentage: 0.8, barPercentage: 0.9 }],
    },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: c => ` ${pesos(r.por_dia[c.dataIndex].ingresos)} · ${r.por_dia[c.dataIndex].citas} citas` } },
      },
      scales: {
        x: { grid: { display: false }, ticks: { color: TEXTO_2, maxRotation: 0, autoSkipPadding: 12 }, border: { color: '#d0d0d0' } },
        y: { beginAtZero: true, grid: { color: REJILLA }, border: { display: false },
          ticks: { color: TEXTO_2, maxTicksLimit: 5, callback: v => pesos(v * 100) } },
      },
    },
  }), [r])

  const maxPico = r ? Math.max(1, ...r.horas_pico.dias.flat()) : 1
  const maxServ = r ? Math.max(1, ...r.servicios.map(s => s.ingresos)) : 1
  const totalOrigen = r ? Object.values(r.origen).reduce((a, b) => a + b, 0) : 0

  return (
    <div className="reportes">
      <div className="encabezado-seccion">
        <h2>Reportes</h2>
        <div className="grupo">
          <select value={periodo} onChange={e => setPeriodo(e.target.value)} aria-label="Periodo">
            {Object.entries(opciones).map(([k, [txt]]) => <option key={k} value={k}>{txt}</option>)}</select>
          {usuario.rol === 'dueno' && <select value={barbero} onChange={e => setBarbero(e.target.value)} aria-label="Barbero">
            <option value="">Todo el equipo</option>{barberos.datos?.map(b => <option key={b.id} value={b.id}>{b.nombre}</option>)}</select>}
          <a className="btn sec chico" href={`/api/panel/reportes/excel?${q}`}>Descargar Excel</a>
        </div>
      </div>
      <p className="nota">{fechaCorta(desde)} – {fechaCorta(hasta)}{usuario.rol === 'barbero' ? ' · solo tus citas' : ''}. Los ingresos cuentan las citas atendidas.</p>
      <Error texto={error} />
      {!r ? <p className="cargando">Calculando…</p> : <>
        <div className="kpis">
          <Kpi titulo="Ingresos" valor={pesos(t.ingresos)}
               detalle={cambio === null ? 'sin datos del periodo anterior' : `${cambio >= 0 ? '▲' : '▼'} ${Math.abs(cambio)}% vs. periodo anterior`}
               tono={cambio === null ? '' : cambio >= 0 ? 'sube' : 'baja'} />
          <Kpi titulo="Citas atendidas" valor={t.citas_completadas} detalle={`${t.por_venir} por venir en el periodo`} />
          <Kpi titulo="Ticket promedio" valor={pesos(t.ticket_promedio)} />
          <Kpi titulo="Faltas" valor={`${t.tasa_faltas}%`} detalle={`${t.faltas} citas sin presentarse · ${t.canceladas} canceladas`} tono={t.tasa_faltas > 10 ? 'baja' : ''} />
          <Kpi titulo="Clientes" valor={t.clientes_atendidos} detalle={`${t.clientes_nuevos} nuevos`} />
        </div>

        <section className="tarjeta">
          <div className="tarjeta-cab"><h3>Ingresos por día</h3>
            <button type="button" className="enlace" onClick={() => setTabla(!tabla)}>{tabla ? 'Ver gráfica' : 'Ver como tabla'}</button></div>
          {tabla ? <div className="tabla-envoltura alto"><table className="tabla compacta">
            <thead><tr><th>Día</th><th className="num">Citas</th><th className="num">Ingresos</th></tr></thead>
            <tbody>{r.por_dia.map(d => <tr key={d.fecha}><td>{fechaCorta(d.fecha)}</td><td className="num">{d.citas}</td><td className="num">{pesos(d.ingresos)}</td></tr>)}</tbody>
          </table></div> : <div className="grafica"><Bar {...grafica} aria-label="Ingresos por día" role="img" /></div>}
        </section>

        <div className="dos-columnas">
          <section className="tarjeta">
            <h3>Servicios</h3>
            <ul className="barras">{r.servicios.map(s => (
              <li key={s.servicio}>
                <span className="b-nombre">{s.servicio}</span>
                <span className="b-pista"><span className="b-barra" style={{ width: `${(100 * s.ingresos) / maxServ}%` }} /></span>
                <span className="b-valor">{pesos(s.ingresos)} <small>{s.cantidad}</small></span>
              </li>))}
              {!r.servicios.length && <li className="vacio">Sin citas atendidas en el periodo.</li>}
            </ul>
            <p className="nota">Ingresos y número de servicios atendidos.</p>
          </section>
          <section className="tarjeta">
            <h3>Cómo reservan</h3>
            <ul className="barras">{Object.entries(ORIGENES).map(([k, txt]) => {
              const n = r.origen[k] || 0
              return <li key={k}><span className="b-nombre">{txt}</span>
                <span className="b-pista"><span className="b-barra" style={{ width: `${totalOrigen ? (100 * n) / totalOrigen : 0}%` }} /></span>
                <span className="b-valor">{totalOrigen ? Math.round((100 * n) / totalOrigen) : 0}% <small>{n}</small></span></li>
            })}</ul>
            <p className="nota">Citas agendadas (sin contar canceladas) según por dónde llegaron.</p>
          </section>
        </div>

        <section className="tarjeta">
          <h3>Equipo</h3>
          <div className="tabla-envoltura"><table className="tabla">
            <thead><tr><th>Barbero</th><th className="num">Atendidas</th><th className="num">Ingresos</th><th className="num">Faltas</th><th>Ocupación de su horario</th></tr></thead>
            <tbody>{r.barberos.map(b => (
              <tr key={b.id}><td><span className="con-icono"><Iniciales nombre={b.nombre} color={b.color} chico />{b.nombre}</span></td>
                <td className="num">{b.citas}</td><td className="num">{pesos(b.ingresos)}</td><td className="num">{b.faltas}</td>
                <td><span className="ocupacion"><span className="b-pista"><span className="b-barra" style={{ width: `${Math.min(100, b.ocupacion)}%` }} /></span>{b.ocupacion}%</span></td></tr>))}</tbody>
          </table></div>
        </section>

        <section className="tarjeta">
          <h3>Horas pico</h3>
          <p className="nota">Citas por día de la semana y hora de inicio (incluye faltas: la silla estaba apartada). Más oscuro = más citas.</p>
          <div className="mapa" style={{ gridTemplateColumns: `72px repeat(${r.horas_pico.horas.length}, minmax(28px, 1fr))` }} role="table" aria-label="Horas pico">
            <span />{r.horas_pico.horas.map(h => <span key={h} className="m-h" role="columnheader">{h}</span>)}
            {r.horas_pico.dias.map((fila, i) => [
              <span key={`d${i}`} className="m-d" role="rowheader">{DIAS_SEMANA[i].slice(0, 3)}</span>,
              ...fila.map((n, j) => {
                const k = n ? Math.min(RAMPA.length - 1, Math.round((n / maxPico) * (RAMPA.length - 1))) : -1
                return <span key={`${i}-${j}`} role="cell" className="m-c" title={`${DIAS_SEMANA[i]} ${r.horas_pico.horas[j]}:00 · ${n} citas`}
                             style={{ background: k < 0 ? '#f5f5f5' : RAMPA[k], color: k > 6 ? '#fff' : '#191919' }}>{n || ''}</span>
              }),
            ])}
          </div>
        </section>
      </>}
    </div>
  )
}
