import React, { useEffect, useRef, useState } from 'react'
import { api, tok, BIO, DRY } from '../api.jsx'

const HELLO = 'Hi! I am your waste assistant. Ask me whether something is **biodegradable** or not, how to dispose of it, or how to use this app. You can also **send a photo** and I will count the items and sort them.'
const CHIPS = ['Is paper biodegradable?', 'How do I recycle plastic bottles?', 'Banana peel, aluminium can, glass: which group?', 'How do I use Live Camera?', 'What does Tracking do?']

// tiny safe markdown: **bold**, *italic*, bullet lines. Builds React nodes, never raw HTML.
function inline(t, k) {
  const out = []; const re = /\*\*(.+?)\*\*|\*(.+?)\*|`(.+?)`/g; let last = 0, m, i = 0
  while ((m = re.exec(t))) {
    if (m.index > last) out.push(t.slice(last, m.index))
    out.push(m[1] ? <b key={k + '-' + i++}>{m[1]}</b> : m[2] ? <em key={k + '-' + i++}>{m[2]}</em> : <code key={k + '-' + i++}>{m[3]}</code>)
    last = m.index + m[0].length
  }
  if (last < t.length) out.push(t.slice(last))
  return out
}
function Md({ text }) {
  const lines = (text || '').split('\n'); const out = []; let list = []
  const flush = () => { if (list.length) { out.push(<ul key={'u' + out.length}>{list}</ul>); list = [] } }
  lines.forEach((ln, i) => {
    const b = ln.match(/^\s*(?:[-•*]|\d+\.)\s+(.*)$/)
    if (b) list.push(<li key={i}>{inline(b[1], i)}</li>)
    else { flush(); if (ln.trim()) out.push(<p key={i}>{inline(ln, i)}</p>) }
  })
  flush()
  return <div className="md">{out}</div>
}

function ImageResult({ r }) {
  return (<div className="cb-res">
    <img src={r.annotated} alt="Detected waste" />
    <div className="cb-chips">
      <span className="cb-chip all">Total {r.total}</span>
      <span className="cb-chip b">Biodegradable {r.biodegradable}</span>
      <span className="cb-chip d">Non-Bio / Dry {r.non_biodegradable}</span></div>
    {r.items.length > 0 && <table className="cb-tbl"><thead><tr><th>Item</th><th>Group</th><th>Material</th><th style={{ textAlign: 'right' }}>Count</th></tr></thead>
      <tbody>{r.items.map((x, i) => <tr key={i}><td>{x.label}</td><td><span className={'tag ' + (x.group === BIO ? 'b' : 'd')}>{x.group === BIO ? 'Biodegradable' : 'Non-Bio / Dry'}</span></td><td>{x.material}</td><td style={{ textAlign: 'right' }}><b>{x.count}</b></td></tr>)}</tbody></table>}
  </div>)
}

export function ChatPage() {
  const [msgs, setMsgs] = useState([{ role: 'assistant', content: HELLO }]), [text, setText] = useState(''), [busy, setBusy] = useState(false)
  const [file, setFile] = useState(null), [prev, setPrev] = useState(''), [cfg, setCfg] = useState(null), [over, setOver] = useState(false)
  const end = useRef(null), fileRef = useRef(null), boxRef = useRef(null), abort = useRef(null)
  useEffect(() => { api('/chat/config').then(setCfg).catch(() => {}) }, [])
  useEffect(() => { end.current && end.current.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [msgs, busy])
  useEffect(() => () => { abort.current && abort.current.abort() }, [])
  useEffect(() => { if (!file) { setPrev(''); return } const u = URL.createObjectURL(file); setPrev(u); return () => URL.revokeObjectURL(u) }, [file])

  const pick = f => {
    if (!f) return
    if (!f.type.startsWith('image/')) { setMsgs(m => [...m, { role: 'assistant', content: 'Please choose an image file (JPG or PNG).', err: true }]); return }
    setFile(f)
  }
  const patchLast = fn => setMsgs(m => { const c = m.slice(); c[c.length - 1] = fn(c[c.length - 1]); return c })

  const send = async (q0) => {
    const q = (q0 ?? text).trim()
    if (busy || (!q && !file)) return
    const f = file
    setText(''); setFile(null); setBusy(true)
    const history = msgs.filter(m => !m.err && !m.result).map(m => ({ role: m.role, content: m.content })).filter((m, i) => !(i === 0 && m.role === 'assistant'))
    setMsgs(m => [...m, { role: 'user', content: q || 'What waste is in this photo?', img: f ? URL.createObjectURL(f) : '' }, { role: 'assistant', content: '', pending: true }])
    try {
      if (f) {
        const fd = new FormData(); fd.append('file', f); fd.append('question', q)
        const r = await fetch('/api/chat/image', { method: 'POST', headers: { Authorization: 'Bearer ' + tok() }, body: fd })
        const j = await r.json().catch(() => ({}))
        if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'Could not read the photo')
        patchLast(() => ({ role: 'assistant', content: j.reply, result: j }))
      } else {
        const ac = new AbortController(); abort.current = ac
        const r = await fetch('/api/chat/stream', { method: 'POST', signal: ac.signal, headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + tok() }, body: JSON.stringify({ messages: [...history, { role: 'user', content: q }] }) })
        if (r.status === 401) { sessionStorage.removeItem('token'); location.reload(); return }
        if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error(typeof j.detail === 'string' ? j.detail : 'The assistant is not available right now') }
        const rd = r.body.getReader(), dec = new TextDecoder(); let acc = ''
        for (;;) { const { done, value } = await rd.read(); if (done) break; acc += dec.decode(value, { stream: true }); patchLast(() => ({ role: 'assistant', content: acc, pending: true })) }
        patchLast(() => ({ role: 'assistant', content: acc || 'No answer came back. Please try again.' }))
      }
    } catch (e) {
      if (e.name !== 'AbortError') patchLast(() => ({ role: 'assistant', content: e.message || 'Something went wrong. Please try again.', err: true }))
    }
    setBusy(false)
    setTimeout(() => boxRef.current && boxRef.current.focus(), 50)
  }
  const clear = () => { abort.current && abort.current.abort(); setBusy(false); setFile(null); setText(''); setMsgs([{ role: 'assistant', content: HELLO }]) }
  const onKey = e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() } }

  return (<div className="chat-wrap">
    <div className="chat-head">
      <div><h1 style={{ marginBottom: 2 }}>Waste Assistant</h1><p className="sub" style={{ margin: 0 }}>Ask about any waste item, how to dispose of it, or how to use the app. Photos are counted and sorted too.</p></div>
      <div className="row" style={{ gap: 8 }}>
        {cfg && <span className={'cb-status ' + (cfg.configured ? 'on' : 'off')} title={cfg.configured ? 'Model: ' + cfg.model : 'Admins can add a Groq key in Settings & Categories'}><i />{cfg.configured ? 'Smart mode · Groq' : 'Basic mode'}</span>}
        <button className="btn ghost" onClick={clear}>New chat</button></div></div>
    <div className={'chat-card' + (over ? ' over' : '')} onDragOver={e => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)} onDrop={e => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files[0]) }}>
      <div className="chat-log" aria-live="polite">
        {msgs.map((m, i) => (<div key={i} className={'cm ' + m.role}>
          <span className="cm-av">{m.role === 'user' ? 'You'.charAt(0) : '♻'}</span>
          <div className={'cm-b' + (m.err ? ' err' : '')}>
            {m.img && <img className="cm-img" src={m.img} alt="Your upload" />}
            {m.pending && !m.content ? <span className="typing"><i /><i /><i /></span> : <Md text={m.content} />}
            {m.result && <ImageResult r={m.result} />}</div></div>))}
        {msgs.length === 1 && <div className="chips">{CHIPS.map(c => <button key={c} className="chip" onClick={() => send(c)}>{c}</button>)}</div>}
        <div ref={end} /></div>
      {prev && <div className="chat-prev"><img src={prev} alt="" /><span>{file.name}</span><button className="x" aria-label="Remove photo" onClick={() => setFile(null)}>✕</button></div>}
      <div className="chat-in">
        <input ref={fileRef} type="file" accept="image/*" hidden onChange={e => { pick(e.target.files[0]); e.target.value = '' }} />
        <button className="attach" title="Upload a waste photo" aria-label="Upload a photo" onClick={() => fileRef.current.click()}>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="4" width="18" height="16" rx="3" /><circle cx="9" cy="10" r="1.8" /><path d="M21 16l-5-5-8 8" /></svg></button>
        <textarea ref={boxRef} rows={1} maxLength={1500} placeholder={file ? 'Add a question about the photo (optional)…' : 'Ask about a waste item or the app…'} value={text} onChange={e => { setText(e.target.value); e.target.style.height = 'auto'; e.target.style.height = Math.min(120, e.target.scrollHeight) + 'px' }} onKeyDown={onKey} />
        <button className="sendbtn" disabled={busy || (!text.trim() && !file)} onClick={() => send()} aria-label="Send">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M22 2L11 13" /><path d="M22 2l-7 20-4-9-9-4z" /></svg></button></div></div>
    <p className="sub" style={{ marginTop: 8, fontSize: 12 }}>Counts and groups for photos come from the app's detector. Answers may sometimes be imperfect, so check local disposal rules.</p>
  </div>)
}
