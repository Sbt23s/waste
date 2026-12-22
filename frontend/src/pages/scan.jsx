import React, { useEffect, useRef, useState } from 'react'
import { api, T, Tag, col, BIO } from '../api.jsx'

const pct = v => Math.round(v * 100)
const nice = s => (s || '').replace(/[_-]+/g, ' ').replace(/^./, c => c.toUpperCase())
const MATERIAL_ICON = { organic: '🍃', plastic: '🧴', metal: '🥫', paper: '📄', glass: '🍾', 'e-waste': '🔋', other: '🗑️' }

// One card per detected item: the cropped photo, what it is, which bin, how sure, how to dispose of it.
export function ItemCards({ items, compact }) {
  return (<div className={'items' + (compact ? ' compact' : '')}>
    {items.map(d => (<div className="item" key={d.id} style={{ borderLeftColor: col(d.group) }}>
      <div className="thumb">{d.thumb ? <img src={d.thumb} alt="" /> : <span>{MATERIAL_ICON[d.material] || '🗑️'}</span>}<i style={{ background: col(d.group) }}>{d.id}</i></div>
      <div className="meta">
        <div className="row" style={{ justifyContent: 'space-between', gap: 6 }}><b>{MATERIAL_ICON[d.material] || ''} {nice(d.label)}</b><Tag g={d.group} /></div>
        <div className="sub" style={{ margin: '2px 0 6px' }}>{nice(d.material)}{(d.plastic_type || d.paper_type) ? ' · ' + (d.plastic_type || d.paper_type) : ''}</div>
        <div className="conf"><i style={{ width: pct(d.confidence) + '%', background: d.unknown ? '#d4a017' : col(d.group) }} /></div>
        <div className="chips">
          <span>{pct(d.confidence)}% sure</span>
          {d.recyclable ? <span className="ok">♻ Recyclable</span> : <span>Not recyclable</span>}
          {d.hazardous && <span className="bad">⚠ Hazardous</span>}
          {d.unknown && <span className="warn">Check manually</span>}
          {!compact && d.size && <span>{d.size}</span>}
          {!compact && d.condition && <span>{d.condition}</span>}
        </div>
        {!compact && d.tip && <div className="tip">{d.tip}</div>}
      </div></div>))}
  </div>)
}

function Totals({ dets, ms }) {
  const bio = dets.filter(d => d.group === BIO).length, dry = dets.length - bio
  return (<div className="totals">
    <div><b>{dets.length}</b><span>item{dets.length === 1 ? '' : 's'} found</span></div>
    <div><b style={{ color: '#16a34a' }}>{bio}</b><span>Biodegradable</span></div>
    <div><b style={{ color: '#ea7c1c' }}>{dry}</b><span>Non-Bio / Dry</span></div>
    {ms != null && <div><b>{(ms / 1000).toFixed(1)}s</b><span>scan time</span></div>}
  </div>)
}

export function ImagePage() {
  const [r, setR] = useState(null), [busy, setBusy] = useState(false), [err, setErr] = useState(''), [prev, setPrev] = useState(null), [over, setOver] = useState(false), [hist, setHist] = useState([]), [viewing, setViewing] = useState(null), ref = useRef()
  const loadHist = () => api('/scans').then(setHist).catch(() => {})
  useEffect(() => { loadHist() }, [])
  const view = async id => { setErr(''); try { const d = await api('/scans/' + id); d.annotated += T(); setR(d); setViewing(id); window.scrollTo({ top: 0, behavior: 'smooth' }) } catch (e) { setErr(e.message) } }
  const del = async id => { if (!confirm('Delete this scan from history?')) return; await api('/scans/' + id, { method: 'DELETE' }); if (viewing === id) again(); loadHist() }
  const shrink = f => new Promise(res => {  // big photos are scaled down in the browser: faster upload, and hosts limit request size (~4.5 MB)
    if (f.size < 1.5 * 1024 * 1024) return res(f)
    const im = new Image(); im.onload = () => {
      const k = Math.min(1, 1600 / Math.max(im.width, im.height)), c = document.createElement('canvas'); c.width = Math.round(im.width * k); c.height = Math.round(im.height * k)
      c.getContext('2d').drawImage(im, 0, 0, c.width, c.height); c.toBlob(b => res(b ? new File([b], f.name.replace(/\.\w+$/, '') + '.jpg', { type: 'image/jpeg' }) : f), 'image/jpeg', 0.85) }
    im.onerror = () => res(f); im.src = URL.createObjectURL(f) })
  const go = async f0 => {
    if (!f0) return
    const f = f0
    setErr('')
    if (!f.type.startsWith('image/')) { setErr('That is not an image. Please choose a JPG, PNG or WEBP photo.'); return }
    if (f.size > 25 * 1024 * 1024) { setErr('That photo is larger than 25 MB. Please choose a smaller one.'); return }
    setPrev(URL.createObjectURL(f)); setR(null); setBusy(true)
    const small = await shrink(f)
    const fd = new FormData(); fd.append('file', small)
    try { setR(await api('/detect/image', { method: 'POST', body: fd })); setViewing(null); loadHist() } catch (e) { setErr(e.message); setPrev(null) }
    setBusy(false)
  }
  useEffect(() => {
    const paste = e => { const f = [...(e.clipboardData?.files || [])][0]; if (f) go(f) }
    window.addEventListener('paste', paste); return () => window.removeEventListener('paste', paste)
  }, [])
  const again = () => { setR(null); setPrev(null); setErr(''); setViewing(null) }
  return (<>
    <h1>Image Detection</h1>
    <p className="sub">Upload a photo of waste. Every item is boxed, numbered, shown as a close-up and sorted into <b>Biodegradable</b> or <b>Non-Biodegradable (Dry)</b>.</p>
    <input ref={ref} type="file" accept="image/*" hidden onChange={e => { go(e.target.files[0]); e.target.value = '' }} />
    {!r && !busy && <div className={'drop' + (over ? ' over' : '')} onClick={() => ref.current.click()} onDragOver={e => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}
      onDrop={e => { e.preventDefault(); setOver(false); go(e.dataTransfer.files[0]) }}>
      <div style={{ fontSize: 38 }}>📷</div><b>Click, drag &amp; drop, or paste (Ctrl+V) a photo</b>
      <div className="sub" style={{ margin: '6px 0 0' }}>Tip: good light and a clear view of each item give the best result. Piles of mixed waste are fine.</div></div>}
    {err && <p className="auth-err" style={{ marginTop: 12 }}>{err}</p>}
    {busy && <div className="card" style={{ marginTop: 6 }}><div className="row" style={{ marginBottom: 10 }}><span className="spin" /> <b>Analysing the photo…</b>
      <span className="sub" style={{ margin: 0 }}>crowded photos can take a few seconds</span></div>{prev && <img className="media" src={prev} style={{ maxHeight: 420, objectFit: 'contain' }} />}</div>}
    {r && <>
      <div className="row" style={{ justifyContent: 'space-between', marginBottom: 12 }}><Totals dets={r.detections} ms={r.ms} /><button className="btn" onClick={again}>Scan another photo</button></div>
      <div className="split">
        <div className="card"><img className="media" src={r.annotated} /></div>
        <div className="card" style={{ maxHeight: '78vh', overflowY: 'auto' }}>
          <h3 style={{ marginTop: 0 }}>What was found</h3>
          {r.detections.length ? <ItemCards items={r.detections} /> : <div className="empty"><div style={{ fontSize: 34 }}>🔍</div><b>No waste found in this photo.</b>
            <p className="sub">Try a closer, brighter photo, or check the item is clearly visible. If you think this is wrong, lower “Detection confidence” in Settings.</p></div>}
        </div></div>
    </>}

    <div className="card" style={{ marginTop: 18 }}>
      <h3 style={{ marginTop: 0 }}>Previous scans <span className="sub" style={{ fontWeight: 400 }}>({hist.length})</span></h3>
      {hist.length ? <table><thead><tr><th>#</th><th>Photo</th><th>Date &amp; time</th><th>File</th><th>Items</th><th>Bio</th><th>Dry</th><th>By</th><th /></tr></thead>
        <tbody>{hist.map(h => <tr key={h.id} style={viewing === h.id ? { background: '#f0fdf4' } : null}>
          <td>{h.id}</td>
          <td>{h.has_image ? <img src={'/api/scans/' + h.id + '/image' + T()} style={{ width: 64, height: 44, objectFit: 'cover', borderRadius: 6, cursor: 'pointer' }} onClick={() => view(h.id)} /> : '—'}</td>
          <td>{h.created.replace('T', ' ')}</td><td style={{ maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{h.filename}</td>
          <td><b>{h.total}</b></td><td style={{ color: '#16a34a' }}>{h.bio}</td><td style={{ color: '#ea7c1c' }}>{h.dry}</td><td>{h.user}</td>
          <td style={{ whiteSpace: 'nowrap' }}><button className="btn" onClick={() => view(h.id)}>View</button> <button className="btn ghost" onClick={() => del(h.id)}>✕</button></td></tr>)}</tbody></table>
        : <p className="sub" style={{ margin: 0 }}>No scans yet. Photos you upload above are saved here with their results.</p>}
    </div>
  </>)
}

export function Webcam() {
  const v = useRef(), c = useRef(), [on, setOn] = useState(false), [items, setItems] = useState([]), [info, setInfo] = useState(null), [err, setErr] = useState(''), [peak, setPeak] = useState({}), [snap, setSnap] = useState(null), run = useRef(false), [hist, setHist] = useState([]), [open, setOpen] = useState(null)
  const loadHist = () => api('/scans?source=live&limit=100').then(setHist).catch(() => {})
  useEffect(() => { loadHist() }, [])
  const saveNext = useRef(false)
  const openRow = async id => { try { const d = await api('/scans/' + id); d.annotated += T(); setOpen(d) } catch (e) { setErr(e.message) } }
  const delRow = async id => { await api('/scans/' + id, { method: 'DELETE' }); if (open?.id === id) setOpen(null); loadHist() }
  const insecure = !window.isSecureContext
  const start = async () => {
    setErr('')
    if (!navigator.mediaDevices?.getUserMedia) { setErr('This browser cannot use the camera here. Open the app at http://localhost:8010 (or over HTTPS).'); return }
    try {
      const s = await navigator.mediaDevices.getUserMedia({ video: { width: 960, height: 540 } })
      v.current.srcObject = s; await v.current.play(); setOn(true); setPeak({}); run.current = true; loop()
    } catch (e) {
      setErr(e.name === 'NotAllowedError' ? 'Camera permission was blocked. Click the camera icon in the address bar, allow it, then press Start again.'
        : e.name === 'NotFoundError' ? 'No camera was found on this device.' : e.name === 'NotReadableError' ? 'The camera is being used by another program. Close it and try again.' : 'Could not start the camera: ' + e.message)
    }
  }
  const stop = () => { run.current = false; v.current?.srcObject?.getTracks().forEach(t => t.stop()); setOn(false); const cv = c.current; cv && cv.getContext('2d').clearRect(0, 0, cv.width, cv.height) }
  const loop = async () => {
    const tmp = document.createElement('canvas'), th = document.createElement('canvas'); let fails = 0
    while (run.current) {
      const vid = v.current; if (!vid || !vid.videoWidth) { await new Promise(r => setTimeout(r, 200)); continue }
      tmp.width = vid.videoWidth; tmp.height = vid.videoHeight
      tmp.getContext('2d').drawImage(vid, 0, 0)
      const blob = await new Promise(r => tmp.toBlob(r, 'image/jpeg', 0.75))
      const fd = new FormData(); fd.append('file', blob, 'f.jpg')
      try {
        const sv = saveNext.current && 1; saveNext.current = false
        const r = await api('/detect/frame' + (sv ? '?save=1' : ''), { method: 'POST', body: fd }); fails = 0; setErr(''); setInfo({ ms: r.ms })
        if (sv) { loadHist(); if (!r.saved) setErr('Nothing to save: no waste item was in view.') }
        const cv = c.current; if (!cv) break
        cv.width = r.width; cv.height = r.height; const x = cv.getContext('2d'); x.clearRect(0, 0, cv.width, cv.height)
        x.lineWidth = Math.max(2, r.width / 320); x.font = `bold ${Math.max(13, r.width / 55)}px sans-serif`
        const list = r.detections.map((d, i) => {
          const [a, b, e, f] = d.box; x.strokeStyle = x.fillStyle = col(d.group); x.strokeRect(a, b, e - a, f - b)
          const t = `${i + 1} ${d.label} ${pct(d.confidence)}%`, w = x.measureText(t).width + 10, fh = Math.max(18, r.width / 40)
          x.fillRect(a, Math.max(0, b - fh), w, fh); x.fillStyle = '#fff'; x.fillText(t, a + 5, Math.max(fh - 5, b - 5))
          const sc = 120 / Math.max(e - a, f - b, 1); th.width = Math.max(1, (e - a) * sc); th.height = Math.max(1, (f - b) * sc)
          th.getContext('2d').drawImage(tmp, a, b, e - a, f - b, 0, 0, th.width, th.height)
          return { ...d, id: i + 1, thumb: th.toDataURL('image/jpeg', 0.7) }
        })
        setItems(list)
        setPeak(p => { const n = { ...p }; const cnt = {}; list.forEach(d => { cnt[d.material] = (cnt[d.material] || 0) + 1 }); Object.entries(cnt).forEach(([m, k]) => { n[m] = Math.max(n[m] || 0, k) }); return n })
      } catch (e) { if (++fails >= 3) setErr('Lost connection to the server: ' + e.message + '. Retrying…'); await new Promise(r => setTimeout(r, 800)) }
    }
  }
  useEffect(() => () => { run.current = false; v.current?.srcObject?.getTracks().forEach(t => t.stop()) }, [])
  const total = Object.values(peak).reduce((a, b) => a + b, 0)
  return (<>
    <h1>Live Camera <span className="dot live" style={{ display: on ? 'inline-block' : 'none' }} /></h1>
    <p className="sub">Real-time sorting from your camera. Each item gets a number on the video and a card with its close-up on the right. <span style={{ color: '#16a34a' }}>Green</span> = biodegradable, <span style={{ color: '#ea7c1c' }}>orange</span> = dry / non-biodegradable.</p>
    {insecure && <p className="auth-err">The camera only works on <b>http://localhost:8010</b> or over HTTPS. Open the app from the computer that runs it, or put it behind HTTPS.</p>}
    <div className="row" style={{ marginBottom: 14 }}>
      {!on ? <button className="btn" onClick={start}>▶ Start camera</button> : <button className="btn red" onClick={stop}>■ Stop</button>}
      {on && <button className="btn ghost" disabled={!items.length} onClick={() => { saveNext.current = true; setSnap({ items, at: new Date().toLocaleTimeString() }) }}>📸 Save these results</button>}
      {on && info && <span className="sub" style={{ margin: 0 }}>{items.length} item{items.length === 1 ? '' : 's'} now · {(info.ms / 1000).toFixed(1)}s per scan</span>}</div>
    {err && <p className="auth-err">{err}</p>}
    <div className="split">
      <div className="card"><div className="vw"><video ref={v} className="media" muted playsInline /><canvas ref={c} /></div>
        {!on && !err && <p className="sub" style={{ textAlign: 'center', margin: '14px 0 0' }}>Press <b>Start camera</b>, allow camera access, and hold waste items in view.</p>}
        {on && total > 0 && <div className="row" style={{ marginTop: 10 }}><b>Most seen at once:</b>{Object.entries(peak).map(([m, k]) => <span key={m} className="tag" style={{ background: '#eef2f0' }}>{nice(m)} ×{k}</span>)}</div>}</div>
      <div className="card" style={{ maxHeight: '78vh', overflowY: 'auto' }}>
        <h3 style={{ marginTop: 0 }}>Identified now</h3>
        {items.length ? <ItemCards items={items} compact /> : <p className="sub">{on ? 'Nothing recognised yet. Move closer or improve the light.' : 'Results appear here once the camera is running.'}</p>}
        {snap && <><h3>Saved at {snap.at}</h3><ItemCards items={snap.items} compact /></>}
      </div></div>
    {open && <div className="card" style={{ marginTop: 16, borderColor: '#16a34a' }}>
      <div className="row" style={{ justifyContent: 'space-between' }}><h3 style={{ margin: 0 }}>Capture #{open.id} · {open.created.replace('T', ' ')}</h3><button className="btn ghost" onClick={() => setOpen(null)}>Close</button></div>
      <div className="split" style={{ marginTop: 10 }}><div><img className="media" src={open.annotated} /></div><div><ItemCards items={open.detections} compact /></div></div></div>}
    <div className="card" style={{ marginTop: 16 }}>
      <h3 style={{ marginTop: 0 }}>Detected so far <span className="sub" style={{ fontWeight: 400 }}>({hist.length}) · press “Save these results” while the camera is on to keep a capture here</span></h3>
      {hist.length ? <table><thead><tr><th>#</th><th>Photo</th><th>Date &amp; time</th><th>What was detected</th><th>Bio</th><th>Dry</th><th /></tr></thead>
        <tbody>{hist.map(h => <tr key={h.id} style={open?.id === h.id ? { background: '#f0fdf4' } : null}><td>{h.id}</td>
          <td>{h.has_image ? <img src={'/api/scans/' + h.id + '/image' + T()} style={{ width: 64, height: 44, objectFit: 'cover', borderRadius: 6, cursor: 'pointer' }} onClick={() => openRow(h.id)} /> : '—'}</td>
          <td>{h.created.replace('T', ' ')}</td><td>{h.items}</td><td style={{ color: '#16a34a' }}>{h.bio}</td><td style={{ color: '#ea7c1c' }}>{h.dry}</td>
          <td style={{ whiteSpace: 'nowrap' }}><button className="btn" onClick={() => openRow(h.id)}>View</button> <button className="btn ghost" onClick={() => delRow(h.id)}>✕</button></td></tr>)}</tbody></table>
        : <p className="sub" style={{ margin: 0 }}>Nothing saved yet. Start the camera, show a waste item and press “Save these results”.</p>}
    </div></>)
}
