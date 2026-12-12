import React, { useEffect, useMemo, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { ArrowDownRight, ArrowRight, CalendarDays, Check, ChevronDown, Clock3, Compass, LogOut, MapPin, Minus, Plus, Search, Sparkles, Ticket, TicketCheck, X } from 'lucide-react'
import './style.css'

const API = import.meta.env.VITE_API_URL || '/api'
const money = n => new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(n)
const dateLabel = v => new Date(v).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })
const timeLabel = v => new Date(v).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })
const art = [
  'linear-gradient(135deg,#b04a2d,#291915 56%,#12120f)',
  'linear-gradient(135deg,#9b7650,#402e1d 55%,#15130f)',
  'linear-gradient(135deg,#313e5e,#181c31 55%,#11120f)',
  'linear-gradient(135deg,#74404e,#321e2c 58%,#11120f)',
]
const icons = { concert: '◉', conference: '✳', sports: '◈', theatre: '✦', festival: '✺' }

async function request(path, token, options = {}) {
  const response = await fetch(`${API}${path}`, { ...options, headers: { ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}), ...options.headers } })
  const data = response.status === 204 ? null : await response.json()
  if (!response.ok) throw new Error(data?.detail || 'Something went wrong. Please try again.')
  return data
}

function App() {
  const [session, setSession] = useState(() => JSON.parse(localStorage.getItem('encore-session') || 'null'))
  const [events, setEvents] = useState([])
  const [bookings, setBookings] = useState([])
  const [paymentMode, setPaymentMode] = useState('demo')
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('All events')
  const [venue, setVenue] = useState('')
  const [minPrice, setMinPrice] = useState('')
  const [maxPrice, setMaxPrice] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [page, setPage] = useState('discover')
  const [modal, setModal] = useState(null)
  const [toast, setToast] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [filtersOpen, setFiltersOpen] = useState(false)

  async function loadEvents() {
    if (!session) { setLoading(false); return }
    setLoading(true)
    try {
      const params = new URLSearchParams()
      if (search) params.set('name', search)
      if (venue) params.set('venue', venue)
      if (category !== 'All events') params.set('category', category.toLowerCase())
      if (minPrice !== '') params.set('min_price', minPrice)
      if (maxPrice !== '') params.set('max_price', maxPrice)
      if (dateFrom) params.set('date_from', new Date(`${dateFrom}T00:00:00`).toISOString())
      if (dateTo) params.set('date_to', new Date(`${dateTo}T23:59:59`).toISOString())
      setEvents(await request(`/events${params.size ? `/search?${params}` : ''}`, session.access_token))
      setError('')
    } catch (e) { setError(e.message) } finally { setLoading(false) }
  }
  async function loadBookings() { if (session) try { setBookings(await request('/bookings/me', session.access_token)) } catch (e) { setError(e.message) } }
  useEffect(() => { const t = setTimeout(loadEvents, 180); return () => clearTimeout(t) }, [session, search, category, venue, minPrice, maxPrice, dateFrom, dateTo])
  useEffect(() => { request('/config', null).then(value => setPaymentMode(value.payments_mode)).catch(() => setPaymentMode('demo')) }, [])
  useEffect(() => { if (page === 'bookings') loadBookings() }, [page, session])
  useEffect(() => { if (toast) { const t = setTimeout(() => setToast(''), 2800); return () => clearTimeout(t) } }, [toast])
  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const verifyToken = params.get('verify')
    const resetToken = params.get('reset')
    const checkoutSession = params.get('session_id')
    const paymentState = params.get('payment')
    if (verifyToken) request('/auth/verify-email', null, { method: 'POST', body: JSON.stringify({ token: verifyToken }) }).then(() => setToast('Email verified · you can log in')).catch(e => setError(e.message))
    if (resetToken) setModal({ type: 'auth', mode: 'reset', resetToken })
    if (paymentState === 'cancelled') setToast('Checkout was cancelled. Its seats will be released when the reservation expires.')
    if (checkoutSession && session?.access_token) {
      setPage('bookings')
      request(`/payments/checkout-result?session_id=${encodeURIComponent(checkoutSession)}`, session.access_token)
        .then(result => { setToast(result.payment_status === 'paid' ? 'Payment confirmed · your tickets are ready' : 'Payment is processing. Your tickets will appear after confirmation'); loadBookings() })
        .catch(e => setError(e.message))
    }
    if (verifyToken || resetToken || checkoutSession || paymentState) window.history.replaceState({}, '', window.location.pathname)
  }, [])

  const featured = useMemo(() => events[0], [events])
  async function authenticate(kind, form) {
    try {
      let data = await request(`/auth/${kind}`, null, { method: 'POST', body: JSON.stringify(form) })
      if (kind === 'register') {
        if (!data.verification_token) { setModal(null); setToast('Check your inbox to verify your email before logging in'); return }
        await request('/auth/verify-email', null, { method: 'POST', body: JSON.stringify({ token: data.verification_token }) })
        data = await request('/auth/login', null, { method: 'POST', body: JSON.stringify(form) })
      }
      const next = { access_token: data.access_token, user: data.user }
      localStorage.setItem('encore-session', JSON.stringify(next)); setSession(next); setModal(null); setError(''); setToast(`Welcome${kind === 'register' ? ' to Encore' : ' back'}, ${data.user.name.split(' ')[0]}`)
    } catch (e) { setError(e.message) }
  }
  async function handlePasswordReset(action, values) {
    try {
      const result = await request(`/auth/${action === 'request' ? 'request-password-reset' : 'reset-password'}`, null, { method: 'POST', body: JSON.stringify(values) })
      if (action === 'request' && result.reset_token) setModal({ type: 'auth', mode: 'reset', resetToken: result.reset_token })
      else if (action === 'request') setToast(result.message)
      else { setModal({ type: 'auth', mode: 'login' }); setToast(result.message) }
      setError('')
    } catch (e) { setError(e.message) }
  }
  async function book(event, tickets, idempotencyKey) {
    try {
      const path = paymentMode === 'stripe' ? `/events/${event.id}/checkout` : `/events/${event.id}/book`
      const result = await request(path, session.access_token, { method: 'POST', headers: { 'Idempotency-Key': idempotencyKey }, body: JSON.stringify({ tickets }) })
      if (result.checkout_url) { window.location.assign(result.checkout_url); return }
      setToast(`${tickets} ${tickets === 1 ? 'ticket' : 'tickets'} secured for ${event.name}`); setModal(null); await loadEvents(); if (page === 'bookings') await loadBookings()
    }
    catch (e) { setError(e.message) }
  }
  async function cancel(booking) {
    try { await request(`/bookings/${booking.id}/cancel`, session.access_token, { method: 'POST' }); setToast('Booking cancelled · seats returned'); loadBookings(); loadEvents() }
    catch (e) { setError(e.message) }
  }
  async function adminAction(action, data) {
    try {
      const eventId = modal?.event?.id
      if (action === 'create') await request('/events', session.access_token, { method: 'POST', body: JSON.stringify(data) })
      if (action === 'update') await request(`/events/${eventId}`, session.access_token, { method: 'PUT', body: JSON.stringify(data) })
      if (action === 'delete') await request(`/events/${eventId}`, session.access_token, { method: 'DELETE' })
      if (action === 'seats') await request(`/events/${eventId}/add-seats`, session.access_token, { method: 'POST', body: JSON.stringify(data) })
      setModal(null); setToast('Event details updated'); loadEvents()
    } catch (e) { setError(e.message) }
  }
  function logout() { localStorage.removeItem('encore-session'); setSession(null); setEvents([]); setPage('discover') }

  return <div className="app-shell">
    <header className="topbar">
      <a className="brand" href="#top" onClick={() => setPage('discover')}><span className="brand-mark"><Sparkles size={17}/></span><span>encore<span className="brand-dot">.</span></span></a>
      <nav className="desktop-nav"><button className={page === 'discover' ? 'nav-active' : ''} onClick={() => setPage('discover')}>Discover</button><button className={page === 'bookings' ? 'nav-active' : ''} onClick={() => session ? setPage('bookings') : setModal({ type: 'auth', mode: 'login' })}>My tickets</button></nav>
      <div className="top-actions">{session ? <><span className="user-greeting">Hey, {session.user.name.split(' ')[0]}</span>{session.user.role === 'admin' && <button className="admin-link" onClick={() => setModal({ type: 'admin', action: 'create' })}>＋ Add event</button>}<button className="avatar" title="Sign out" onClick={logout}>{session.user.name[0].toUpperCase()}<span className="avatar-status"/></button></> : <><button className="login-btn" onClick={() => setModal({ type: 'auth', mode: 'login' })}>Log in</button><button className="join-btn" onClick={() => setModal({ type: 'auth', mode: 'register' })}>Join Encore <ArrowRight size={14}/></button></>}</div>
    </header>

    <main id="top">
      {!session ? <section className="welcome-screen"><div className="welcome-glow"/><div className="welcome-copy"><div className="eyebrow"><span className="eyebrow-line"/> YOUR NEXT NIGHT STARTS HERE</div><h1>Make room<br/>for <em>the moment.</em></h1><p>Find your people. Feel the music. Be there when it happens. The best nights don't come around twice.</p><div className="welcome-actions"><button className="primary-cta" onClick={() => setModal({ type: 'auth', mode: 'register' })}>Find your next event <ArrowRight size={16}/></button><button className="quiet-cta" onClick={() => setModal({ type: 'auth', mode: 'login' })}>Already a member? Log in</button></div><div className="welcome-foot"><div className="avatar-stack"><b>J</b><b>M</b><b>A</b><b>+</b></div><span>Good nights, shared by <strong>2,400+</strong> people</span></div></div><div className="welcome-art"><div className="poster poster-main"><div className="poster-light"/><div className="poster-top"><span>ENCORE PRESENTS</span><span>NO. 001</span></div><div className="poster-name">LIVE<br/><i>LOUD.</i></div><div className="poster-bottom"><span>THE NIGHT IS YOURS</span><ArrowDownRight size={20}/></div></div><div className="floating-note"><span className="note-icon">♫</span><span><b>The good stuff</b><small>is happening tonight</small></span><span className="note-pulse"/></div><div className="art-orbit orbit-one"/><div className="art-orbit orbit-two"/></div><div className="welcome-index">01 <span/> THE ENCORE EXPERIENCE</div></section> : <>
        <section className="hero"><div className="hero-copy"><div className="eyebrow"><span className="eyebrow-line"/> YOUR CITY, AFTER HOURS</div><h1>Go where<br/>you <em>feel alive.</em></h1><p>Big nights. Small rooms. Stories you'll tell for years.</p><div className="hero-search"><Search size={17}/><input value={search} onChange={e => setSearch(e.target.value)} placeholder="Artists, venues, the feeling…"/><button onClick={() => setFiltersOpen(!filtersOpen)} aria-label="Toggle filters"><ChevronDown size={16}/></button></div></div><div className="hero-visual"><div className="hero-image" style={{ background: art[0] }}><div className="hero-image-grain"/><div className="hero-sun"/><div className="hero-silhouette silhouette-a"/><div className="hero-silhouette silhouette-b"/><div className="hero-silhouette silhouette-c"/><div className="hero-visual-label"><span>UP NEXT</span><b>STAY A LITTLE LONGER</b></div></div><div className="hero-stamp">GOOD<br/>THINGS<br/><i>LIVE</i><br/>HERE <ArrowDownRight size={17}/></div>{featured && <div className="feature-tag"><span className="live-dot"/> NEXT UP <b>{dateLabel(featured.starts_at).toUpperCase()}</b></div>}</div><div className="hero-side-label">SCROLL TO EXPLORE <span/></div></section>
        <section className="events-section"><div className="section-heading"><div><div className="eyebrow muted"><span className="eyebrow-line"/> CURATED FOR YOU</div><h2>{page === 'bookings' ? <>Your <em>tickets.</em></> : <>The <em>lineup.</em></>}</h2></div><div className="section-right"><span className="event-count">{page === 'bookings' ? bookings.length : events.length} {page === 'bookings' ? 'bookings' : 'experiences'}</span><button className="view-toggle" onClick={() => setFiltersOpen(!filtersOpen)}><Compass size={15}/><span>Explore</span></button></div></div>
          {page === 'discover' && <><div className={`filter-row ${filtersOpen ? 'filter-open' : ''}`}><div className="category-list">{['All events', 'Concert', 'Festival', 'Theatre', 'Sports', 'Conference'].map(c => <button key={c} onClick={() => setCategory(c)} className={`category-pill ${category === c ? 'selected' : ''}`}>{c !== 'All events' && <span>{icons[c.toLowerCase()] || '✦'}</span>}{c}</button>)}</div><div className="sort-label">SORT BY <button>Coming up <ChevronDown size={13}/></button></div></div>{filtersOpen && <div className="advanced-filters"><label>Venue<input value={venue} onChange={e => setVenue(e.target.value)} placeholder="Any venue"/></label><label>From<input type="date" value={dateFrom} onChange={e => setDateFrom(e.target.value)}/></label><label>To<input type="date" value={dateTo} onChange={e => setDateTo(e.target.value)}/></label><label>Min price<input type="number" min="0" value={minPrice} onChange={e => setMinPrice(e.target.value)} placeholder="$0"/></label><label>Max price<input type="number" min="0" value={maxPrice} onChange={e => setMaxPrice(e.target.value)} placeholder="Any"/></label><button className="clear-filters" onClick={() => { setSearch(''); setVenue(''); setCategory('All events'); setMinPrice(''); setMaxPrice(''); setDateFrom(''); setDateTo('') }}>Clear filters</button></div>}{error && <div className="inline-error"><span>{error}</span><button onClick={() => setError('')}><X size={14}/></button></div>}{loading ? <div className="loading-grid"><i/><i/><i/></div> : events.length ? <div className="event-grid">{events.map((event, i) => <EventCard key={event.id} event={event} index={i} onBook={() => setModal({ type: 'book', event })} admin={session.user.role === 'admin'} onAdmin={action => setModal({ type: 'admin', action, event })}/>)}</div> : <EmptyState search={search} onReset={() => { setSearch(''); setCategory('All events') }}/>}</>}
          {page === 'bookings' && (bookings.length ? <div className="booking-list">{bookings.map(b => <BookingRow key={b.id} booking={b} token={session.access_token} onCancel={() => cancel(b)}/>)}</div> : <EmptyBookings onDiscover={() => setPage('discover')}/>)}
        </section>
      </>}
    </main>
    <footer><a className="brand footer-brand" href="#top"><span className="brand-mark"><Sparkles size={15}/></span><span>encore<span className="brand-dot">.</span></span></a><span>For the nights that turn into stories.</span><span className="footer-right">MADE FOR BEING THERE <span>© 2025 ENCORE</span></span></footer>
    {modal && <Modal modal={modal} error={error} onClearError={() => setError('')} onClose={() => setModal(null)} onAuth={authenticate} onPasswordReset={handlePasswordReset} onBook={book} onAdmin={adminAction}/>}
    {toast && <div className="toast"><span><Check size={15}/></span>{toast}<button onClick={() => setToast('')}><X size={14}/></button></div>}
  </div>
}

function EventCard({ event, index, onBook, admin, onAdmin }) {
  const started = new Date(event.starts_at) <= new Date()
  return <article className="event-card"><div className="card-art" style={{ background: art[index % art.length] }}><div className={`card-graphic graphic-${index % 4}`}><span>{icons[event.category?.toLowerCase()] || '✦'}</span></div><div className="card-date"><b>{new Date(event.starts_at).toLocaleDateString('en-US', { day: '2-digit' })}</b><span>{new Date(event.starts_at).toLocaleDateString('en-US', { month: 'short' }).toUpperCase()}</span></div><div className="card-art-label"><span>{event.category.toUpperCase()}</span><span>#{String(event.id).padStart(3, '0')}</span></div>{admin && <div className="admin-actions"><button onClick={() => onAdmin('update')}>Edit</button><button onClick={() => onAdmin('delete')}>Delete</button><button onClick={() => onAdmin('seats')}>+ Seats</button></div>}</div><div className="card-content"><div className="card-title-row"><h3>{event.name}</h3><span className="card-price">{money(event.price)}<small> / ticket</small></span></div><div className="card-meta"><span><MapPin size={13}/>{event.venue}</span><span><Clock3 size={13}/>{timeLabel(event.starts_at)}</span></div><div className="card-footer"><span className={`availability ${event.seats_available === 0 ? 'sold-out' : ''}`}><i/>{event.seats_available === 0 ? 'SOLD OUT' : `${event.seats_available} SPOTS LEFT`}</span><button className="book-btn" disabled={started || event.seats_available < 1} onClick={onBook}>{started ? 'Started' : 'Book'} <ArrowRight size={14}/></button></div></div></article>
}

function BookingRow({ booking, token, onCancel }) {
  const [showPasses, setShowPasses] = useState(false)
  const [passes, setPasses] = useState([])
  const [passError, setPassError] = useState('')
  const canCancel = booking.status === 'confirmed' && new Date(booking.starts_at) > new Date()
  useEffect(() => {
    let disposed = false
    const urls = []
    if (showPasses && booking.status === 'confirmed') {
      Promise.all((booking.ticket_codes || []).map(async code => {
        const response = await fetch(`${API}/tickets/${encodeURIComponent(code)}/qr.svg`, { headers: { Authorization: `Bearer ${token}` } })
        if (!response.ok) throw new Error('Ticket QR could not be loaded')
        const url = URL.createObjectURL(await response.blob()); urls.push(url); return { code, url }
      })).then(items => { if (!disposed) setPasses(items) }).catch(e => setPassError(e.message))
    } else {
      setPasses([])
      setShowPasses(false)
      setPassError('')
    }
    return () => { disposed = true; urls.forEach(URL.revokeObjectURL) }
  }, [showPasses, booking.status, booking.ticket_codes, token])
  return <article className={`booking-row ${booking.status}`}><div className="booking-date"><b>{new Date(booking.starts_at).toLocaleDateString('en-US', { day: '2-digit' })}</b><span>{new Date(booking.starts_at).toLocaleDateString('en-US', { month: 'short' }).toUpperCase()}</span></div><div className="booking-info"><div className="booking-title-row"><h3>{booking.event_name}</h3><span className={`status status-${booking.status}`}>{booking.status}</span></div><div className="card-meta"><span><MapPin size={13}/>{booking.venue}</span><span><Ticket size={13}/>{booking.tickets} {booking.tickets === 1 ? 'ticket' : 'tickets'}</span><span><CalendarDays size={13}/>{timeLabel(booking.starts_at)}</span></div></div><div className="booking-total"><small>{booking.payment?.status === 'demo_paid' ? 'DEMO PAID' : 'PAID'}</small><b>{money(booking.total_price)}</b></div>{canCancel && <button className="cancel-btn" onClick={onCancel}>Cancel booking</button>}{booking.status === 'confirmed' && <button className="cancel-btn pass-toggle" onClick={() => { setShowPasses(!showPasses); setPassError('') }}>{showPasses ? 'Hide passes' : 'View passes'}</button>}{showPasses && <div className="ticket-pass-list">{passError && <p className="inline-error">{passError}</p>}{passes.map(pass => <figure key={pass.code}><img src={pass.url} alt={`QR ticket ${pass.code}`}/><figcaption>Ticket <code>{pass.code}</code></figcaption></figure>)}</div>}</article>
}
function EmptyState({ search, onReset }) { return <div className="empty-state"><span className="empty-icon"><TicketCheck size={25}/></span><h3>{search ? 'No matches just yet.' : 'The stage is still being set.'}</h3><p>{search ? 'Try another artist, venue, or search term.' : 'Check back soon. Good things are on the way.'}</p>{search && <button className="quiet-link" onClick={onReset}>Clear your search <ArrowRight size={14}/></button>}</div> }
function EmptyBookings({ onDiscover }) { return <div className="empty-state"><span className="empty-icon"><Ticket size={25}/></span><h3>Your next story starts somewhere.</h3><p>You haven't booked anything yet. Find a night worth remembering.</p><button className="quiet-link" onClick={onDiscover}>Explore events <ArrowRight size={14}/></button></div> }

function Modal({ modal, error, onClearError, onClose, onAuth, onPasswordReset, onBook, onAdmin }) {
  const [mode, setMode] = useState(modal.mode || 'login')
  const [tickets, setTickets] = useState(1)
  const [bookKey, setBookKey] = useState(() => crypto.randomUUID())
  useEffect(() => setMode(modal.mode || 'login'), [modal.mode])
  function handleAuth(e) { e.preventDefault(); const data = Object.fromEntries(new FormData(e.currentTarget).entries()); if (mode === 'reset-request') return onPasswordReset('request', { email: data.email }); if (mode === 'reset') return onPasswordReset('reset', { token: data.token, password: data.password }); if (mode === 'register') { const [name, ...rest] = data.name.trim().split(/\s+/); return onAuth('register', { name: `${name} ${rest.join(' ')}`.trim(), email: data.email, password: data.password }) } return onAuth('login', { email: data.email, password: data.password }) }
  function handleAdmin(e) { e.preventDefault(); const form = Object.fromEntries(new FormData(e.currentTarget).entries()); if (modal.action === 'delete') return onAdmin('delete'); if (modal.action === 'seats') return onAdmin('seats', { seats: Number(form.seats) }); onAdmin(modal.action, { ...form, price: Number(form.price), seats_available: Number(form.seats_available), starts_at: new Date(form.starts_at).toISOString() }) }
  return <div className="modal-backdrop" onMouseDown={e => e.target === e.currentTarget && onClose()}><section className="modal-card"><button className="modal-close" onClick={onClose}><X size={18}/></button>{error && <div className="inline-error modal-error"><span>{error}</span><button onClick={onClearError}><X size={14}/></button></div>}
    {modal.type === 'auth' && <><div className="modal-kicker"><Sparkles size={14}/> ENCORE MEMBERS</div><h2>{mode === 'login' ? <>Good to<br/><em>have you back.</em></> : mode === 'register' ? <>Your next<br/><em>story starts here.</em></> : mode === 'reset-request' ? <>Check your<br/><em>inbox.</em></> : <>Choose a<br/><em>new password.</em></>}</h2><p className="modal-intro">{mode === 'login' ? 'Pick up where the night left off.' : mode === 'register' ? 'A little more life, right on your calendar.' : mode === 'reset-request' ? 'We will send a one-time reset link if the account exists.' : 'Use at least 12 characters.'}</p>{['login','register'].includes(mode) && <div className="auth-switch"><button onClick={() => setMode('login')} className={mode === 'login' ? 'on' : ''}>Log in</button><button onClick={() => setMode('register')} className={mode === 'register' ? 'on' : ''}>Create account</button></div>}<form className="modal-form" onSubmit={handleAuth}>{mode === 'register' && <label>Your name<input name="name" placeholder="Alex Morgan" minLength="2" required/></label>}{mode === 'reset' && <label>Reset token<input name="token" defaultValue={modal.resetToken} required/></label>}{mode !== 'reset' && <label>Email address<input name="email" type="email" placeholder="you@example.com" required/></label>}{['login','register','reset'].includes(mode) && <label>{mode === 'reset' ? 'New password' : 'Password'}<input name="password" type="password" placeholder={mode === 'register' ? 'At least 8 characters' : mode === 'reset' ? 'At least 12 characters' : 'Your password'} minLength={mode === 'register' ? 8 : mode === 'reset' ? 12 : 1} required/></label>}<button className="primary-cta full" type="submit">{mode === 'login' ? 'Log in to Encore' : mode === 'register' ? 'Create my account' : mode === 'reset-request' ? 'Send reset link' : 'Reset password'} <ArrowRight size={16}/></button></form>{mode === 'login' && <button className="quiet-link auth-forgot" onClick={() => setMode('reset-request')}>Forgot your password?</button>}<p className="privacy-note">Your details stay yours. Always.</p></>}
    {modal.type === 'book' && <><div className="modal-kicker"><Ticket size={14}/> BOOK YOUR NIGHT</div><h2>Be there for<br/><em>{modal.event.name}.</em></h2><p className="modal-intro"><MapPin size={14}/> {modal.event.venue} <span>·</span> {dateLabel(modal.event.starts_at)} at {timeLabel(modal.event.starts_at)}</p><div className="ticket-picker"><span><b>General admission</b><small>{money(modal.event.price)} per ticket</small></span><div className="stepper"><button disabled={tickets <= 1} onClick={() => { setTickets(tickets - 1); setBookKey(crypto.randomUUID()) }}><Minus size={14}/></button><b>{tickets}</b><button disabled={tickets >= modal.event.seats_available} onClick={() => { setTickets(tickets + 1); setBookKey(crypto.randomUUID()) }}><Plus size={14}/></button></div></div><div className="total-line"><span>Your total</span><b>{money(modal.event.price * tickets)}</b></div><button className="primary-cta full" onClick={() => onBook(modal.event, tickets, bookKey)}>Confirm booking <ArrowRight size={16}/></button><p className="privacy-note"><Check size={13}/> Instant confirmation · no hidden fees</p></>}
    {modal.type === 'admin' && <><div className="modal-kicker"><Sparkles size={14}/> EVENT STUDIO</div><h2>{modal.action === 'create' ? <>Put it<br/><em>on the map.</em></> : modal.action === 'delete' ? <>Remove this<br/><em>event?</em></> : modal.action === 'seats' ? <>Make room<br/><em>for more.</em></> : <>Shape the<br/><em>details.</em></>}</h2>{modal.action === 'delete' ? <><p className="modal-intro">{modal.event.name} · {modal.event.code}. Events with bookings cannot be removed.</p><button className="primary-cta full danger" onClick={() => onAdmin('delete')}>Delete event <X size={16}/></button></> : <form className="modal-form admin-form" onSubmit={handleAdmin}>{modal.action === 'seats' ? <label>Additional seats<input name="seats" type="number" min="1" placeholder="50" required/></label> : <><label>Event name<input name="name" defaultValue={modal.event?.name} required/></label><div className="form-two"><label>Event code<input name="code" defaultValue={modal.event?.code} placeholder="EVT-042" required/></label><label>Category<select name="category" defaultValue={modal.event?.category || 'concert'}><option>concert</option><option>festival</option><option>theatre</option><option>sports</option><option>conference</option></select></label></div><label>Venue<input name="venue" defaultValue={modal.event?.venue} required/></label><div className="form-two"><label>Date & time<input name="starts_at" type="datetime-local" defaultValue={modal.event ? new Date(modal.event.starts_at).toISOString().slice(0, 16) : ''} required/></label><label>Price<input name="price" type="number" min="0" step="0.01" defaultValue={modal.event?.price} required/></label></div><label>Seats available<input name="seats_available" type="number" min="0" defaultValue={modal.event?.seats_available ?? 100} required/></label></>}<button className="primary-cta full" type="submit">Save changes <ArrowRight size={16}/></button></form>}</>}
  </section></div>
}

createRoot(document.getElementById('root')).render(<App/>);
