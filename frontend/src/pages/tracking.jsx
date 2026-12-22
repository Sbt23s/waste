import React, { useEffect, useRef, useState } from 'react'
import { api, send, T, usePoll, Bar, Msg, Tag } from '../api.jsx'

export function TrackingPage() {
  const [line, setLine] = useState(0.5), [axis, setAxis] = useState('y'), [rid, setRid] = useState(null), [st, setSt] = useState(null), [runs, setRuns] = useState([]), [cams, setCams] = useState([]), [cam, setCam] = useState(''), [err, setErr] = useState(''), [tick, setTick] = useState(0), [seg, setSeg] = useState(null), [busy, setBusy] = useState(false)
  const ref = useRef(), sref = useRef()
  useEffect(() => { api('/cameras').then(setCams).catch(() => {}) }, [])
  usePoll(async () => { setRuns(await api('/tracking/runs')); if (rid) { setSt(await api('/tracking/' + rid)); setTick(t => t + 1) } }, 1500, [rid])
  const video = async f => { if (!f) return; setErr(''); const fd = new FormData(); fd.append('file', f); fd.append('line', line); fd.append('axis', axis); try { setRid((await api('/tracking/video', { method: 'POST', body: fd })).id) } catch (e) { setErr(e.message) } }
  const camera = async () => { setErr(''); try { setRid((await send(`/tracking/camera?camera_id=${cam}&line=${line}&axis=${axis}`, 'POST')).id) } catch (e) { setErr(e.message) } }
  const segment = async f => { if (!f) return; setBusy(true); const fd = new FormData(); fd.append('file', f); try { setSeg(await api('/detect/segment', { method: 'POST', body: fd })) } catch (e) { setErr(e.message) } setBusy(false) }
  const running = st?.status === 'running'
  return (<>
    <h1>Tracking & Counting</h1><p className="sub">Objects are tracked across frames and counted once when they cross the red line (conveyor-belt counting). One run at a time.</p>
    <div className="card"><div className="row">
      <label className="sub">Line position</label><input type="range" min="0.1" max="0.9" step="0.05" style={{ width: 140 }} value={line} onChange={e => setLine(+e.target.value)} /><span>{Math.round(line * 100)}%</span>
      <select value={axis} onChange={e => setAxis(e.target.value)}><option value="y">Horizontal line (items move down)</option><option value="x">Vertical line (items move sideways)</option></select>
      <input ref={ref} type="file" accept="video/*" hidden onChange={e => { video(e.target.files[0]); e.target.value = '' }} /><button className="btn" disabled={running} onClick={() => ref.current.click()}>Upload video & count</button>
      <span style={{ width: 16 }} /><select value={cam} onChange={e => setCam(e.target.value)}><option value="">camera…</option>{cams.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
      <button className="btn ghost" disabled={running || !cam} onClick={camera}>Count from camera</button>
      {running && <button className="btn red" onClick={() => send(`/tracking/${rid}/stop`, 'POST')}>Stop</button>}</div><Msg e={err} /></div>
    {st && <div className="grid g21" style={{ marginTop: 16 }}>
      <div className="card"><img className="media" src={`/api/tracking/${rid}/frame${T()}&t=${tick}`} onError={e => (e.target.style.opacity = 0.2)} /></div>
      <div className="card"><h3 style={{ marginTop: 0 }}>{st.status} {Math.round(st.progress || 0)}%</h3><Bar value={st.progress || 0} />
        <div className="stat"><span>Counted</span><b>{st.total}</b></div><h4>By group</h4>
        {Object.entries(st.counts.groups || {}).map(([g, n]) => <div key={g}><Tag g={g} /> × {n}</div>)}<h4>By material</h4>
        {Object.entries(st.counts.materials || {}).map(([m, n]) => <div key={m}>{m} × {n}</div>)}{st.error && <Msg e={st.error} />}
        <h4>Counted items (live)</h4>{st.items?.length ? <div style={{ maxHeight: 220, overflowY: 'auto' }}><table><thead><tr><th>#</th><th>Item</th><th>Type</th><th>Sure</th><th>Time</th></tr></thead><tbody>
          {[...st.items].reverse().map(i => <tr key={i.n}><td>{i.n}</td><td>{i.label}</td><td><Tag g={i.group} /></td><td>{Math.round(i.confidence * 100)}%</td><td>{i.at}</td></tr>)}</tbody></table></div> : <p className="sub">Nothing has crossed the red line yet.</p>}</div></div>}
    <div className="grid g2" style={{ marginTop: 16 }}>
      <div className="card"><h3 style={{ marginTop: 0 }}>Previous runs</h3><table><thead><tr><th>When</th><th>Source</th><th>Status</th><th>Total</th><th /></tr></thead><tbody>
        {runs.map(r => <tr key={r.id}><td>{r.created}</td><td>{r.name}</td><td>{r.status}</td><td>{r.total}</td><td><button className="btn ghost" onClick={() => setRid(r.id)}>View</button></td></tr>)}</tbody></table></div>
      <div className="card"><h3 style={{ marginTop: 0 }}>Segmentation (approximate)</h3><p className="sub">Outlines each detected item with GrabCut inside its box (no segmentation model is bundled).</p>
        <input ref={sref} type="file" accept="image/*" hidden onChange={e => segment(e.target.files[0])} /><button className="btn ghost" disabled={busy} onClick={() => sref.current.click()}>{busy ? 'Working…' : 'Choose image'}</button>
        {seg && <><img className="media" style={{ marginTop: 10 }} src={seg.annotated} />{seg.objects.map((o, i) => <div key={i} className="sub">{o.label} ({o.material}) mask {o.mask_area_px}px · {o.mask_pct_of_box}% of box</div>)}</>}</div></div>
  </>)
}
