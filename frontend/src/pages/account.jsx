import React, { useState } from 'react'
import { api, send, Msg } from '../api.jsx'

export function AccountPage({ me }) {
  const [em, setEm] = useState({ email: '', password: '' }), [eerr, setEerr] = useState(''), [eok, setEok] = useState(''), [rok, setRok] = useState(''), [f, setF] = useState({ current: '', new: '', again: '' }), [err, setErr] = useState(''), [ok, setOk] = useState('')
  const set = k => e => setF({ ...f, [k]: e.target.value })
  const submit = async e => {
    e.preventDefault(); setErr(''); setOk('')
    if (f.new !== f.again) { setErr('The two new passwords do not match'); return }
    try { await send('/auth/password', 'POST', { current: f.current, new: f.new }); setOk('Password changed. Use the new one next time you sign in.'); setF({ current: '', new: '', again: '' }) }
    catch (x) { setErr(x.message) }
  }
  const changeEmail = async e => {
    e.preventDefault(); setEerr(''); setEok('')
    try { const r = await send('/auth/email', 'POST', em); setEok('Sign-in e-mail changed to ' + r.email + '. Reloading…'); setTimeout(() => location.reload(), 900) } catch (x) { setEerr(x.message) }
  }
  const mailReset = async () => { setEerr(''); setRok(''); try { await send('/auth/forgot', 'POST', { email: me.email }); setRok('Reset link sent to ' + me.email + ' (valid 30 minutes).') } catch (x) { setEerr(x.message) } }
  return (<>
    <h1>My Account</h1><p className="sub">Manage your profile, sign-in e-mail and password.</p>
    <div className="grid g2" style={{ alignItems: 'start' }}>
      <div className="card"><div className="acct-head"><span className="avatar lg">{(me.name || me.email || '?').trim().charAt(0).toUpperCase()}</span>
        <div><h3>{me.name}</h3><p className="sub"><span className="rolepill">{me.role_label}</span></p></div></div>
        <div className="kv"><span>Sign-in e-mail</span><b>{me.email}</b><span>Role</span><b>{me.role_label}</b></div>
        <button type="button" className="btn ghost" onClick={mailReset}>✉ E-mail me a password reset link</button>{rok && <p style={{ color: '#16a34a', fontSize: 13 }}>{rok}</p>}</div>
      <form className="card" onSubmit={submit}><h3 style={{ marginTop: 0 }}>Change password</h3>
        <p><label className="sub">Current password</label><input type="password" autoComplete="current-password" value={f.current} onChange={set('current')} required /></p>
        <p><label className="sub">New password (8+ characters, with a letter and a number)</label><input type="password" autoComplete="new-password" value={f.new} onChange={set('new')} required /></p>
        <p><label className="sub">New password again</label><input type="password" autoComplete="new-password" value={f.again} onChange={set('again')} required /></p>
        <Msg e={err} />{ok && <p style={{ color: '#16a34a', fontSize: 13 }}>{ok}</p>}
        <button className="btn">Change password</button></form>
      <form className="card" onSubmit={changeEmail}><h3 style={{ marginTop: 0 }}>Change sign-in e-mail</h3>
        <p><label className="sub">New e-mail</label><input type="email" name="new-login-email" autoComplete="off" placeholder="you@company.com" value={em.email} onChange={e => setEm({ ...em, email: e.target.value })} required /></p>
        <p><label className="sub">Your password (to confirm)</label><input type="password" name="confirm-pw" autoComplete="new-password" value={em.password} onChange={e => setEm({ ...em, password: e.target.value })} required /></p>
        <Msg e={eerr} />{eok && <p style={{ color: '#16a34a', fontSize: 13 }}>{eok}</p>}
        <button className="btn">Change e-mail</button></form></div></>)
}
