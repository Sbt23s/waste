import React, { useEffect, useRef, useState } from 'react'
import { api, send, tok, Msg } from '../api.jsx'

// Settings card: change the login-page photo and text. The login page reads /api/branding on every load, so changes show instantly.
export function BrandingCard() {
  const [b, setB] = useState(null), [t, setT] = useState({ title: '', tagline: '' }), [err, setErr] = useState(''), [ok, setOk] = useState(''), [busy, setBusy] = useState(false)
  const file = useRef()
  const apply = d => { setB(d); setT({ title: d.title, tagline: d.tagline }) }
  useEffect(() => { fetch('/api/branding').then(r => r.json()).then(apply) }, [])
  const flash = m => { setOk(m); setTimeout(() => setOk(''), 2500) }
  const upload = async e => {
    const f = e.target.files[0]; e.target.value = ''
    if (!f) return
    setErr(''); setBusy(true)
    try {
      const fd = new FormData(); fd.append('file', f)
      const r = await fetch('/api/branding/image', { method: 'POST', headers: { Authorization: 'Bearer ' + tok() }, body: fd })
      const j = await r.json().catch(() => ({}))
      if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'Upload failed')
      apply(j); flash('Login image updated')
    } catch (x) { setErr(x.message) } finally { setBusy(false) }
  }
  const reset = async () => { if (!confirm('Go back to the default login image?')) return; setErr(''); try { apply(await api('/branding/image', { method: 'DELETE' })); flash('Reset to default') } catch (x) { setErr(x.message) } }
  const saveText = async () => { setErr(''); try { apply(await send('/branding', 'PUT', t)); flash('Text saved') } catch (x) { setErr(x.message) } }
  if (!b) return null
  return (<div className="card" style={{ marginBottom: 16 }}>
    <h3 style={{ marginTop: 0 }}>Login page</h3>
    <p className="sub" style={{ marginBottom: 12 }}>The photo and headline shown beside the sign-in card. Changes apply instantly, no restart.</p>
    <div className="grid g2" style={{ alignItems: 'start' }}>
      <div><img src={b.image_url} alt="login" style={{ width: '100%', maxHeight: 220, objectFit: 'cover', borderRadius: 12, border: '1px solid var(--line)' }} />
        <div className="row" style={{ marginTop: 10 }}>
          <input ref={file} type="file" accept="image/png,image/jpeg,image/webp" style={{ display: 'none' }} onChange={upload} />
          <button className="btn" disabled={busy} onClick={() => file.current.click()}>{busy ? 'Uploading…' : 'Upload new image'}</button>
          <button className="btn ghost" disabled={!b.custom_image} onClick={reset}>Use default</button></div>
        <p className="sub" style={{ marginTop: 6 }}>PNG / JPG / WEBP, up to 8 MB, at least 300 px. A wide photo (16:10) looks best. To see it, sign out (or open a private window).</p></div>
      <div><label className="sub">Headline</label><input value={t.title} maxLength={120} onChange={e => setT({ ...t, title: e.target.value })} />
        <p><label className="sub">Tagline</label><input value={t.tagline} maxLength={240} onChange={e => setT({ ...t, tagline: e.target.value })} /></p>
        <button className="btn" onClick={saveText}>Save text</button> <span style={{ color: '#16a34a' }}>{ok}</span></div></div>
    <Msg e={err} /></div>)
}
