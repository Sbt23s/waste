import React, { useEffect, useRef, useState } from 'react'
try { localStorage.removeItem('token') } catch (e) {} // old builds kept the login forever; now it ends with the tab

export const tok = () => sessionStorage.getItem('token') || ''
export const api = async (u, o = {}) => {
  const r = await fetch('/api' + u, { ...o, headers: { ...(o.headers || {}), Authorization: 'Bearer ' + tok() } })
  if (r.status === 401 && !u.startsWith('/auth/')) { sessionStorage.removeItem('token'); location.reload() }
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : j.detail ? JSON.stringify(j.detail) : 'Request failed')
  return j
}
export const T = () => '?token=' + tok()
export const JSONH = { 'Content-Type': 'application/json' }
export const send = (u, method, body) => api(u, { method, headers: JSONH, body: JSON.stringify(body ?? {}) })
export const BIO = 'Biodegradable'
export const DRY = 'Non-Biodegradable (Dry)'
export const col = g => (g === BIO ? '#16a34a' : '#ea7c1c')
export const Tag = ({ g }) => <span className={'tag ' + (g === BIO ? 'b' : 'd')}>{g === BIO ? 'Biodegradable' : 'Non-Bio / Dry'}</span>
export const can = (me, p) => me.permissions.includes(p)
export const qs = o => '?' + Object.entries(o).filter(([, v]) => v !== '' && v != null).map(([k, v]) => k + '=' + encodeURIComponent(v)).join('&')
export const download = (path, params = {}) => { window.open('/api' + path + qs({ ...params, token: tok() }), '_blank') }

// run fn on mount and every ms; returns nothing
export function usePoll(fn, ms, deps = []) {
  const ref = useRef(fn); ref.current = fn
  useEffect(() => { let on = true; const go = () => on && Promise.resolve(ref.current()).catch(() => {}); go(); const t = setInterval(go, ms); return () => { on = false; clearInterval(t) } }, deps)
}

export function Bar({ value, max = 100, color = '#16a34a' }) {
  return <div className="bar"><i style={{ width: Math.min(100, max ? (value / max) * 100 : 0) + '%', background: color }} /></div>
}

export function Msg({ e }) { return e ? <p style={{ color: '#dc2626', fontSize: 13 }}>{e}</p> : null }

// simple multi-series SVG line chart. series: [{name,color,data:[number|null]}]
export function LineChart({ series, labels, h = 200, fmt = v => v.toFixed(2) }) {
  const W = 560, P = 34
  const all = series.flatMap(s => s.data).filter(v => v != null)
  if (!all.length) return <p className="sub">No data yet.</p>
  const lo = Math.min(0, ...all), hi = Math.max(...all) || 1, n = Math.max(2, labels.length)
  const x = i => P + (i * (W - P - 8)) / (n - 1), y = v => h - 22 - ((v - lo) / (hi - lo || 1)) * (h - 36)
  return (<svg viewBox={`0 0 ${W} ${h}`} style={{ width: '100%', background: '#fbfdfc', borderRadius: 10 }}>
    {[0, 0.5, 1].map(f => <g key={f}><line x1={P} x2={W - 8} y1={y(lo + (hi - lo) * f)} y2={y(lo + (hi - lo) * f)} stroke="#e3eae6" /><text x={2} y={y(lo + (hi - lo) * f) + 4} fontSize="10" fill="#667a70">{fmt(lo + (hi - lo) * f)}</text></g>)}
    {labels.map((l, i) => (labels.length < 16 || i % Math.ceil(labels.length / 12) === 0) && <text key={i} x={x(i)} y={h - 6} fontSize="10" fill="#667a70" textAnchor="middle">{l}</text>)}
    {series.map(s => <g key={s.name}><polyline fill="none" stroke={s.color} strokeWidth="2.5" points={s.data.map((v, i) => v == null ? null : `${x(i)},${y(v)}`).filter(Boolean).join(' ')} />
      {s.data.map((v, i) => v != null && <circle key={i} cx={x(i)} cy={y(v)} r="3" fill={s.color} />)}</g>)}
    {series.map((s, i) => <g key={s.name}><rect x={P + 8 + i * 110} y={4} width="10" height="10" fill={s.color} rx="2" /><text x={P + 22 + i * 110} y={13} fontSize="11" fill="#14231c">{s.name}</text></g>)}
  </svg>)
}

export function Stat({ label, value, cls }) { return <div className="card stat"><span>{label}</span><b className={cls}>{value}</b></div> }
