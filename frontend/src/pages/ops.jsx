import React, { useState } from 'react'
import { api, send, can, usePoll, Bar, Msg, Stat, BIO, DRY } from '../api.jsx'

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const lvl = l => (l === 'critical' ? 'r' : l === 'warn' ? 'w' : 'g')

function Form({ fields, init, onSave, label = 'Add' }) {
  const [v, setV] = useState(init), [err, setErr] = useState('')
  const save = async () => { setErr(''); try { await onSave(v); setV(init) } catch (e) { setErr(e.message) } }
  return (<div><div className="row">{fields.map(([k, ph, type, opts]) => opts
    ? <select key={k} value={v[k] ?? ''} onChange={e => setV({ ...v, [k]: type === 'number' ? +e.target.value : e.target.value })}>{opts.map(o => <option key={o[0]} value={o[0]}>{o[1]}</option>)}</select>
    : <input key={k} style={{ width: type === 'number' ? 110 : 150 }} type={type || 'text'} placeholder={ph} value={v[k] ?? ''} onChange={e => setV({ ...v, [k]: type === 'number' ? (e.target.value === '' ? '' : +e.target.value) : e.target.value })} />)}
    <button className="btn" onClick={save}>{label}</button></div><Msg e={err} /></div>)
}

export function OpsPage({ me }) {
  const [tab, setTab] = useState('Overview'), [d, setD] = useState({}), manage = can(me, 'ops.manage')
  const load = async () => {
    const [ov, bins, col, rec, sch, nt] = await Promise.all(['overview', 'bins', 'collections', 'recycling', 'schedules', 'notifications'].map(x => api('/ops/' + x)))
    setD({ ov, bins, col, rec, sch, nt })
  }
  usePoll(load, 8000)
  if (!d.ov) return <p>Loading…</p>
  const binOpts = [['', '— bin —'], ...d.bins.map(b => [b.id, b.name])]
  const del = (path) => async () => { if (confirm('Delete?')) { try { await api(path, { method: 'DELETE' }); load() } catch (e) { alert(e.message) } } }
  const add = (path, body) => send(path, 'POST', body).then(load)
  return (<>
    <h1>Waste Operations</h1><p className="sub">Bins, collections, recycling records, schedules and notifications.</p>
    <div className="row" style={{ marginBottom: 14 }}>{['Overview', 'Bins', 'Collections', 'Recycling', 'Schedules', 'Notifications'].map(t => <button key={t} className={'btn' + (t === tab ? '' : ' ghost')} onClick={() => setTab(t)}>{t}{t === 'Notifications' && d.nt.unread > 0 ? ` (${d.nt.unread})` : ''}</button>)}</div>

    {tab === 'Overview' && <><div className="grid g4"><Stat label="Bins" value={d.ov.bins} /><Stat label="Full bins" value={d.ov.full} cls={d.ov.full ? 'dry' : ''} /><Stat label="Avg fill %" value={d.ov.avg_fill} /><Stat label="Collected kg (30 d)" value={d.ov.collected_kg_30d} /></div>
      <div className="grid g2" style={{ marginTop: 16 }}><div className="card"><h3 style={{ marginTop: 0 }}>Recycled (30 days) · revenue {d.ov.revenue_30d}</h3>{Object.entries(d.ov.recycled_kg_30d).map(([m, k]) => <div key={m}>{m} · {k} kg<Bar value={k} max={Math.max(...Object.values(d.ov.recycled_kg_30d))} /></div>)}{!Object.keys(d.ov.recycled_kg_30d).length && <p className="sub">No records.</p>}</div>
        <div className="card"><h3 style={{ marginTop: 0 }}>Bin levels</h3>{d.bins.map(b => <div key={b.id}>{b.name} · {b.location} · {Math.round(b.fill_pct)}%<Bar value={b.fill_pct} color={b.fill_pct >= 80 ? '#dc2626' : '#16a34a'} /></div>)}</div></div></>}

    {tab === 'Bins' && <div className="card">{manage && <Form label="Add bin" init={{ name: '', location: '', grp: BIO, capacity_kg: 100, fill_pct: 0, weight_kg: 0 }} onSave={v => add('/ops/bins', v)}
      fields={[['name', 'Name'], ['location', 'Location'], ['grp', '', 'text', [[BIO, BIO], [DRY, DRY]]], ['capacity_kg', 'Capacity kg', 'number'], ['fill_pct', 'Fill %', 'number'], ['weight_kg', 'Weight kg', 'number']]} />}
      <table style={{ marginTop: 10 }}><thead><tr><th>Name</th><th>Location</th><th>Type</th><th>Fill</th><th>Weight / cap.</th><th>Status</th><th>Updated</th><th /></tr></thead><tbody>
        {d.bins.map(b => <tr key={b.id}><td>{b.name}</td><td>{b.location}</td><td>{b.grp}</td><td style={{ minWidth: 110 }}>{Math.round(b.fill_pct)}%<Bar value={b.fill_pct} color={b.fill_pct >= 80 ? '#dc2626' : '#16a34a'} /></td><td>{b.weight_kg} / {b.capacity_kg} kg</td>
          <td><span className={'tag ' + (b.status === 'full' ? 'r' : b.status === 'ok' ? 'b' : 'w')}>{b.status}</span></td><td>{b.updated}</td>
          <td>{manage && <><button className="btn ghost" onClick={async () => { const f = prompt('Fill % (0-100)', b.fill_pct); if (f != null) { try { await send('/ops/bins/' + b.id, 'PUT', { ...b, fill_pct: +f }); load() } catch (e) { alert(e.message) } } }}>Set fill</button> <button className="btn ghost" onClick={del('/ops/bins/' + b.id)}>✕</button></>}</td></tr>)}</tbody></table></div>}

    {tab === 'Collections' && <div className="card">{manage && <Form label="Log collection (empties bin)" init={{ bin_id: '', collector: '', weight_kg: 0, notes: '' }} onSave={v => add('/ops/collections', { ...v, bin_id: +v.bin_id })}
      fields={[['bin_id', '', 'number', binOpts], ['collector', 'Collector'], ['weight_kg', 'Weight kg', 'number'], ['notes', 'Notes']]} />}
      <table style={{ marginTop: 10 }}><thead><tr><th>When</th><th>Bin</th><th>Collector</th><th>kg</th><th>Notes</th><th /></tr></thead><tbody>{d.col.map(c => <tr key={c.id}><td>{c.collected}</td><td>{c.bin}</td><td>{c.collector}</td><td>{c.weight_kg}</td><td>{c.notes}</td><td>{manage && <button className="btn ghost" onClick={del('/ops/collections/' + c.id)}>✕</button>}</td></tr>)}</tbody></table></div>}

    {tab === 'Recycling' && <div className="card">{manage && <Form label="Add record" init={{ material: '', weight_kg: '', facility: '', revenue: 0 }} onSave={v => add('/ops/recycling', v)}
      fields={[['material', 'Material (plastic…)'], ['weight_kg', 'Weight kg', 'number'], ['facility', 'Facility'], ['revenue', 'Revenue', 'number']]} />}
      <table style={{ marginTop: 10 }}><thead><tr><th>When</th><th>Material</th><th>kg</th><th>Facility</th><th>Revenue</th><th /></tr></thead><tbody>{d.rec.map(c => <tr key={c.id}><td>{c.recycled}</td><td>{c.material}</td><td>{c.weight_kg}</td><td>{c.facility}</td><td>{c.revenue}</td><td>{manage && <button className="btn ghost" onClick={del('/ops/recycling/' + c.id)}>✕</button>}</td></tr>)}</tbody></table></div>}

    {tab === 'Schedules' && <div className="card">{manage && <Form label="Add schedule" init={{ title: '', bin_id: '', weekday: 0, at: '09:00', assignee: '' }} onSave={v => add('/ops/schedules', { ...v, bin_id: v.bin_id === '' ? null : +v.bin_id })}
      fields={[['title', 'Title'], ['bin_id', '', 'number', binOpts], ['weekday', '', 'number', DAYS.map((x, i) => [i, x])], ['at', 'HH:MM'], ['assignee', 'Assignee']]} />}
      <table style={{ marginTop: 10 }}><thead><tr><th>Day</th><th>Time</th><th>Title</th><th>Bin</th><th>Assignee</th><th>Active</th><th /></tr></thead><tbody>{d.sch.map(s => <tr key={s.id}><td>{s.day}</td><td>{s.at}</td><td>{s.title}</td><td>{s.bin}</td><td>{s.assignee}</td>
        <td>{manage ? <button className="btn ghost" onClick={async () => { await send('/ops/schedules/' + s.id, 'PUT', { ...s, active: !s.active }); load() }}>{s.active ? '✓' : 'off'}</button> : (s.active ? '✓' : '—')}</td><td>{manage && <button className="btn ghost" onClick={del('/ops/schedules/' + s.id)}>✕</button>}</td></tr>)}</tbody></table></div>}

    {tab === 'Notifications' && <div className="card"><button className="btn ghost" onClick={async () => { await send('/ops/notifications/read', 'POST'); load() }}>Mark all read</button>
      <table style={{ marginTop: 10 }}><tbody>{d.nt.items.map(n => <tr key={n.id} style={{ fontWeight: n.read ? 400 : 700 }}><td><span className={'tag ' + lvl(n.level)}>{n.level}</span></td><td>{n.title}<div className="sub" style={{ margin: 0 }}>{n.body}</div></td><td>{n.created}</td></tr>)}</tbody></table>
      {!d.nt.items.length && <p className="sub">No notifications.</p>}</div>}
  </>)
}
