import React, { useEffect, useRef, useState } from 'react'
import { api, send, BIO, DRY, Tag, Msg } from '../api.jsx'
import { BrandingCard } from './branding.jsx'

const EMPTY = { name: '', keywords: '', group: DRY, material: '', tip: '', recyclable: true, hazardous: false, active: true, position: 0 }

function SmtpCard() {
  const [c, setC] = useState(null), [pw, setPw] = useState(''), [to, setTo] = useState(''), [err, setErr] = useState(''), [ok, setOk] = useState(''), [busy, setBusy] = useState(false)
  useEffect(() => { api('/smtp').then(setC).catch(e => setErr(e.message)) }, [])
  if (!c) return <div className="card" style={{ marginTop: 16 }}><h3 style={{ margin: 0 }}>E-mail (SMTP)</h3><Msg e={err} /></div>
  const set = k => e => setC({ ...c, [k]: e.target.value })
  const body = () => ({ host: c.host, port: +c.port || 587, user: c.user, password: pw, from_addr: c.from_addr, security: c.security })
  const save = async () => { setErr(''); setOk(''); try { setC(await send('/smtp', 'PUT', body())); setPw(''); setOk('Saved') } catch (e) { setErr(e.message) } }
  const test = async () => { setErr(''); setOk(''); setBusy(true); try { await send('/smtp', 'PUT', body()); setPw(''); const r = await send('/smtp/test', 'POST', { to }); setOk('Test e-mail sent to ' + r.sent_to + '. Check the inbox (and spam).'); api('/smtp').then(setC) } catch (e) { setErr(e.message) } setBusy(false) }
  return (<div className="card" style={{ marginTop: 16 }}><h3 style={{ marginTop: 0 }}>E-mail (SMTP) <span className="sub" style={{ fontWeight: 400 }}>· used for “Forgot password” e-mails</span></h3>
    {c.from_env && <p className="sub">Host is set by server environment variables (SMTP_HOST …); those override these fields.</p>}
    <div className="grid g4">
      <div><label className="sub">SMTP host</label><input placeholder="smtp.gmail.com" value={c.host} onChange={set('host')} /></div>
      <div><label className="sub">Port</label><input type="number" value={c.port} onChange={set('port')} /></div>
      <div><label className="sub">Security</label><select value={c.security} onChange={set('security')}><option value="starttls">STARTTLS (587)</option><option value="ssl">SSL/TLS (465)</option><option value="none">None (25, testing only)</option></select></div>
      <div><label className="sub">User name</label><input autoComplete="off" placeholder="you@gmail.com" value={c.user} onChange={set('user')} /></div>
      <div><label className="sub">Password {c.password_set && <span style={{ color: '#16a34a' }}>(saved)</span>}</label><input type="password" autoComplete="new-password" placeholder={c.password_set ? 'leave empty to keep' : 'App password'} value={pw} onChange={e => setPw(e.target.value)} /></div>
      <div><label className="sub">From address</label><input placeholder="same as user name" value={c.from_addr} onChange={set('from_addr')} /></div></div>
    <p className="sub" style={{ margin: '8px 0' }}>Gmail: turn on 2-step verification, create an <b>App password</b> and use it here (not your normal password). Host <code>smtp.gmail.com</code>, port 587, STARTTLS.</p>
    <div className="row"><button className="btn" onClick={save}>Save e-mail settings</button>
      <input style={{ maxWidth: 260 }} type="email" placeholder="send a test e-mail to…" value={to} onChange={e => setTo(e.target.value)} />
      <button className="btn ghost" disabled={busy || !to} onClick={test}>{busy ? 'Sending…' : 'Send test e-mail'}</button><span style={{ color: '#16a34a' }}>{ok}</span></div><Msg e={err} /></div>)
}

function GroqCard() {
  const [c, setC] = useState(null), [key, setKey] = useState(''), [model, setModel] = useState(''), [err, setErr] = useState(''), [ok, setOk] = useState(''), [busy, setBusy] = useState(false)
  const load = () => api('/chat/config').then(r => { setC(r); setModel(r.model) }).catch(e => setErr(e.message))
  useEffect(() => { load() }, [])
  if (!c) return <div className="card" style={{ marginTop: 16 }}><h3 style={{ margin: 0 }}>Chatbot (Groq)</h3><Msg e={err} /></div>
  const save = async () => { setErr(''); setOk(''); try { setC(await send('/chat/config', 'PUT', { api_key: key, model })); setKey(''); setOk('Saved') } catch (e) { setErr(e.message) } }
  const test = async () => { setErr(''); setOk(''); setBusy(true); try { const r = await send('/chat/test', 'POST', { api_key: key, model }); setKey(''); setOk('Works: ' + r.model + ' answered in ' + r.ms + ' ms'); load() } catch (e) { setErr(e.message) } setBusy(false) }
  const clear = async () => { if (!confirm('Remove the saved Groq key? The chatbot will use basic answers.')) return; setErr(''); try { setC(await api('/chat/config/key', { method: 'DELETE' })); setOk('Key removed') } catch (e) { setErr(e.message) } }
  return (<div className="card" style={{ marginTop: 16 }}><h3 style={{ marginTop: 0 }}>Chatbot (Groq) <span className="sub" style={{ fontWeight: 400 }}>· powers the chat bubble (bottom-right)</span></h3>
    <p className="sub" style={{ marginTop: 0 }}>{c.configured ? <>Status: <b style={{ color: '#16a34a' }}>Smart mode on</b> (key {c.key_hint || 'saved'}{c.from_env ? ', from server environment' : ''}).</> : <>Status: <b>Basic mode</b>. The chatbot still answers waste questions from the app rules. Add a Groq key for free-form smart answers.</>}</p>
    <div className="grid g4">
      <div style={{ gridColumn: 'span 2' }}><label className="sub">Groq API key</label><input type="password" autoComplete="new-password" placeholder={c.configured ? 'leave empty to keep the saved key' : 'gsk_…'} value={key} onChange={e => setKey(e.target.value)} /></div>
      <div><label className="sub">Model</label><select value={model} onChange={e => setModel(e.target.value)}>{[...new Set([...(c.models || []), model])].map(m => <option key={m} value={m}>{m}</option>)}</select></div></div>
    <p className="sub" style={{ margin: '8px 0' }}>Create a free key at console.groq.com → API Keys. The key is stored on the server and is never shown again.</p>
    <div className="row"><button className="btn" onClick={save}>Save</button><button className="btn ghost" disabled={busy} onClick={test}>{busy ? 'Testing…' : 'Save & test connection'}</button>
      {c.configured && !c.from_env && <button className="btn ghost" onClick={clear}>Remove key</button>}<span style={{ color: '#16a34a' }}>{ok}</span></div><Msg e={err} /></div>)
}

export function SettingsPage() {
  const [s, setS] = useState(null), [cats, setCats] = useState([]), [edit, setEdit] = useState(null), [err, setErr] = useState(''), [ok, setOk] = useState('')
  const [lbl, setLbl] = useState(''), [res, setRes] = useState(null)
  const formRef = useRef(null)
  useEffect(() => { if (edit && formRef.current) formRef.current.scrollIntoView({ behavior: 'smooth', block: 'center' }) }, [edit])
  const load = () => { api('/settings').then(setS); api('/categories').then(setCats) }
  useEffect(load, [])
  const saveSettings = async () => { setErr(''); try { setS(await send('/settings', 'PUT', s)); setOk('Saved - applied to the running detector'); setTimeout(() => setOk(''), 2500) } catch (e) { setErr(e.message) } }
  const saveCat = async () => {
    setErr('')
    try { await send(edit.id ? '/categories/' + edit.id : '/categories', edit.id ? 'PUT' : 'POST', edit); setEdit(null); load() } catch (e) { setErr(e.message) }
  }
  const test = async () => setRes(await api('/categories/test?label=' + encodeURIComponent(lbl)))
  if (!s) return <p>Loading…</p>
  const num = k => e => setS({ ...s, [k]: e.target.value })
  return (<>
    <h1>Settings & Categories</h1><p className="sub">Editable waste rules and detector thresholds. Changes apply immediately, no restart.</p>
    <BrandingCard />
    <SmtpCard />
    <GroqCard />
    <div className="card"><h3 style={{ marginTop: 0 }}>App settings</h3>
      <div className="grid g4">
        <div><label className="sub">App name</label><input value={s.app_name} onChange={num('app_name')} /></div>
        <div><label className="sub">Detection confidence (0.01–0.99)</label><input type="number" step="0.05" value={s.confidence} onChange={num('confidence')} /></div>
        <div><label className="sub">'Unknown' below confidence</label><input type="number" step="0.05" value={s.unknown_below} onChange={num('unknown_below')} /></div>
        <div><label className="sub">Default location</label><input value={s.default_location} onChange={num('default_location')} /></div>
        <div><label className="sub">Bin alert at fill %</label><input type="number" value={s.bin_alert_pct} onChange={num('bin_alert_pct')} /></div>
        <div><label className="sub">Self-registration on the login page</label><select value={s.allow_registration ? 'on' : 'off'} onChange={e => setS({ ...s, allow_registration: e.target.value === 'on' })}><option value="on">Allowed</option><option value="off">Turned off (admin creates users)</option></select></div>
        <div><label className="sub">Show admin login hint on sign-in page</label><select value={s.show_demo_login ? 'on' : 'off'} onChange={e => setS({ ...s, show_demo_login: e.target.value === 'on' })}><option value="on">Yes (only while the default password is unchanged)</option><option value="off">Never</option></select></div>
      </div>
      <div className="row" style={{ marginTop: 12 }}><button className="btn" onClick={saveSettings}>Save settings</button><span style={{ color: '#16a34a' }}>{ok}</span></div><Msg e={err} /></div>
    <div className="card" style={{ marginTop: 16 }}>
      <div className="row" style={{ justifyContent: 'space-between' }}><h3 style={{ margin: 0 }}>Waste categories / rules</h3>
        <div className="row"><button className="btn" onClick={() => setEdit({ ...EMPTY })}>+ Add category</button>
          <button className="btn ghost" onClick={async () => { if (confirm('Reset all categories to the built-in defaults?')) setCats(await send('/categories/reset', 'POST')) }}>Reset to defaults</button></div></div>
      <p className="sub">A detected model label is matched against these keywords (first matching rule wins, lower position first) to decide group, material and disposal tip.</p>
      <div className="row" style={{ marginBottom: 12 }}><input style={{ maxWidth: 260 }} placeholder="Test a model label, e.g. water bottle" value={lbl} onChange={e => setLbl(e.target.value)} onKeyDown={e => e.key === 'Enter' && test()} />
        <button className="btn ghost" onClick={test}>Test</button>{res && <span>{res.group ? <><Tag g={res.group} /> {res.material}</> : 'no rule matches (ignored)'}</span>}</div>
      <table><thead><tr><th>#</th><th>Name</th><th>Material</th><th>Group</th><th>Keywords</th><th>Recyclable</th><th>Hazardous</th><th>Active</th><th /></tr></thead>
        <tbody>{cats.map(c => <tr key={c.id} style={{ opacity: c.active ? 1 : 0.5 }}><td>{c.position}</td><td>{c.name}</td><td>{c.material}</td><td><Tag g={c.group} /></td>
          <td style={{ maxWidth: 280, fontSize: 12 }}>{c.keywords}</td><td>{c.recyclable ? '♻' : '—'}</td><td>{c.hazardous ? '⚠' : '—'}</td><td>{c.active ? '✓' : '—'}</td>
          <td><button className="btn ghost" onClick={() => setEdit(c)}>Edit</button> <button className="btn ghost" onClick={async () => { if (confirm('Delete ' + c.name + '?')) { await api('/categories/' + c.id, { method: 'DELETE' }); load() } }}>✕</button></td></tr>)}</tbody></table></div>
    {edit && <div ref={formRef} className="card" style={{ marginTop: 16, borderColor: '#16a34a', boxShadow: '0 0 0 3px #16a34a33' }}><h3 style={{ marginTop: 0 }}>{edit.id ? 'Edit' : 'New'} category</h3>
      <div className="grid g2">
        <div><label className="sub">Name</label><input value={edit.name} onChange={e => setEdit({ ...edit, name: e.target.value })} /></div>
        <div><label className="sub">Material (plastic, metal, …)</label><input value={edit.material} onChange={e => setEdit({ ...edit, material: e.target.value })} /></div>
        <div><label className="sub">Group</label><select value={edit.group} onChange={e => setEdit({ ...edit, group: e.target.value })}><option>{BIO}</option><option>{DRY}</option></select></div>
        <div><label className="sub">Position (order)</label><input type="number" value={edit.position} onChange={e => setEdit({ ...edit, position: +e.target.value })} /></div></div>
      <p><label className="sub">Keywords (comma separated)</label><input value={edit.keywords} onChange={e => setEdit({ ...edit, keywords: e.target.value })} /></p>
      <p><label className="sub">Disposal tip</label><input value={edit.tip} onChange={e => setEdit({ ...edit, tip: e.target.value })} /></p>
      <div className="row">{['recyclable', 'hazardous', 'active'].map(k => <label key={k}><input type="checkbox" style={{ width: 'auto' }} checked={edit[k]} onChange={e => setEdit({ ...edit, [k]: e.target.checked })} /> {k}</label>)}
        <button className="btn" onClick={saveCat}>Save</button><button className="btn ghost" onClick={() => setEdit(null)}>Cancel</button></div><Msg e={err} /></div>}
  </>)
}
