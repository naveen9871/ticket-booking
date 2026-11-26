import { useEffect, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import api from '../api'
import { TheatreCard } from '../components/TheatreCard'

const FORMATS = ['All', 'IMAX', 'Dolby', '4DX', '2D', '3D']

interface Showtime {
  id: number
  movie_id: number
  start_time: string
  base_price: number
  format: string
  status: string
  movie_title?: string
  theatre_name?: string
  theatre_id?: number
  screen_name?: string
  city?: string
}

const FALLBACK_MOVIE = {
  id: 1, title: 'Coolie', description: 'An electrifying action blockbuster from director Lokesh Kanagaraj starring Rajinikanth as a fiery railway coolie turned vigilante. A mass entertainer with top-notch action sequences and a gripping storyline.',
  genre: 'Action, Thriller', language: 'Tamil', duration_mins: 172, rating: 9.1,
  poster_url: 'https://images.unsplash.com/photo-1536440136628-849c177e76a1?w=600&q=80',
  tags: 'Mass, Action, Rajini',
}

export default function MovieDetailPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const [movie, setMovie] = useState<typeof FALLBACK_MOVIE | null>(null)
  const [showtimes, setShowtimes] = useState<Showtime[]>([])
  const [selectedFormat, setSelectedFormat] = useState('All')
  const [selectedDate, setSelectedDate] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const dates = Array.from({ length: 5 }, (_, i) => {
    const d = new Date(); d.setDate(d.getDate() + i)
    return d
  })

  useEffect(() => {
    const city = localStorage.getItem('ticketly_city') || 'Bengaluru'
    Promise.allSettled([
      api.get(`/movies/${id}`),
      api.get('/showtimes', { params: { movie_id: id, city } }),
    ]).then(([movieRes, stRes]) => {
      if (movieRes.status === 'fulfilled') setMovie(movieRes.value.data)
      else setError(movieRes.reason?.response?.data?.detail || 'This movie could not be loaded.')
      if (stRes.status === 'fulfilled') setShowtimes(stRes.value.data)
    }).finally(() => setLoading(false))
  }, [id])

  const filteredShowtimes = showtimes.filter(st => {
    const d = new Date(st.start_time)
    const target = dates[selectedDate]
    const sameDay = d.getDate() === target.getDate() && d.getMonth() === target.getMonth()
    const sameFormat = selectedFormat === 'All' || st.format?.toLowerCase().includes(selectedFormat.toLowerCase())
    return sameDay && sameFormat
  })

  const displayShowtimes = filteredShowtimes
  const nearbyTheatres = Array.from(
    new Map(showtimes.filter(st => st.theatre_name).map(st => [st.theatre_id || st.theatre_name, st])).values()
  ).slice(0, 4)

  if (loading) return (
    <div style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', background: 'var(--surface-base)', color: 'var(--text-muted)' }}>
      Loading movie…
    </div>
  )
  if (!movie) return (
    <div style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', background: 'var(--surface-base)', padding: 24 }}>
      <div style={{ textAlign: 'center' }}>
        <p style={{ fontSize: 18, marginBottom: 12 }}>{error || 'Movie not found.'}</p>
        <button className="btn btn-primary" onClick={() => navigate('/')}>Back to movies</button>
      </div>
    </div>
  )
  const m = movie

  return (
    <div style={{ minHeight: '100vh', background: 'var(--surface-base)' }}>
      {/* Hero banner */}
      <div style={{
        position: 'relative', height: 420, overflow: 'hidden',
        background: `linear-gradient(to bottom, rgba(9,12,16,0.1) 0%, rgba(9,12,16,0.97) 100%), url('${m.poster_url}') center/cover`,
      }}>
        <div style={{ position: 'absolute', bottom: 0, left: 0, right: 0, padding: '0 32px 36px' }}>
          <div style={{ display: 'flex', gap: 24, alignItems: 'flex-end', maxWidth: 1200 }}>
            <img
              src={m.poster_url}
              alt={m.title}
              style={{ width: 140, borderRadius: 12, border: '2px solid rgba(255,255,255,0.15)', boxShadow: '0 8px 32px rgba(0,0,0,0.6)', flexShrink: 0 }}
              onError={e => { (e.target as HTMLImageElement).style.display = 'none' }}
            />
            <div>
              <p className="eyebrow" style={{ marginBottom: 8 }}>{m.genre} · {m.language} · {m.duration_mins} min</p>
              <h1 style={{ fontSize: 'clamp(28px,4vw,56px)', fontWeight: 900, fontFamily: "'Space Grotesk',sans-serif", marginBottom: 10, lineHeight: 1 }}>
                {m.title}
              </h1>
              <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap', marginBottom: 14 }}>
                <span style={{ fontSize: 18, fontWeight: 700, color: '#F5A623' }}>⭐ {m.rating}</span>
                {m.tags?.split(',').map(t => t.trim()).filter(t => t && t !== 'poc-v1').slice(0, 3).map(t => (
                  <span key={t} className="pill pill-teal" style={{ fontSize: 10 }}>{t}</span>
                ))}
              </div>
              <p style={{ color: 'rgba(237,244,242,0.65)', fontSize: 14, maxWidth: 600, lineHeight: 1.6 }}>{m.description}</p>
            </div>
          </div>
        </div>
      </div>

      {/* Content */}
      <div style={{ maxWidth: 1200, margin: '0 auto', padding: '24px 24px' }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr) 320px', gap: 24 }}>
          {/* Left — showtime picker */}
          <div>
            {/* Date tabs */}
            <div style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
              {dates.map((d, i) => (
                <button
                  key={i}
                  onClick={() => setSelectedDate(i)}
                  style={{
                    padding: '8px 14px',
                    borderRadius: 9,
                    background: selectedDate === i ? 'rgba(245,166,35,0.15)' : 'rgba(255,255,255,0.04)',
                    border: `1px solid ${selectedDate === i ? 'rgba(245,166,35,0.5)' : 'rgba(255,255,255,0.1)'}`,
                    color: selectedDate === i ? '#F5A623' : 'rgba(237,244,242,0.7)',
                    fontSize: 13, fontWeight: 600,
                    cursor: 'pointer', transition: 'all 0.15s',
                    flexShrink: 0,
                  }}
                >
                  <div>{d.toLocaleDateString('en', { weekday: 'short' })}</div>
                  <div style={{ fontSize: 11, fontWeight: 400, opacity: 0.7 }}>{d.getDate()} {d.toLocaleDateString('en', { month: 'short' })}</div>
                </button>
              ))}
            </div>

            {/* Format filter */}
            <div style={{ display: 'flex', gap: 6, marginBottom: 20, flexWrap: 'wrap' }}>
              {FORMATS.map(f => (
                <button
                  key={f}
                  onClick={() => setSelectedFormat(f)}
                  className={`pill ${selectedFormat === f ? 'pill-gold' : ''}`}
                  style={{
                    cursor: 'pointer', border: '1px solid',
                    background: selectedFormat === f ? 'rgba(245,166,35,0.15)' : 'rgba(255,255,255,0.04)',
                    borderColor: selectedFormat === f ? 'rgba(245,166,35,0.5)' : 'rgba(255,255,255,0.1)',
                    color: selectedFormat === f ? '#F5A623' : 'rgba(237,244,242,0.6)',
                    padding: '5px 12px', borderRadius: 999, fontSize: 12, fontWeight: 600,
                    transition: 'all 0.15s',
                  }}
                >{f}</button>
              ))}
            </div>

            {/* Showtimes */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              {displayShowtimes.length === 0 && (
                <div style={{ padding: 28, textAlign: 'center', color: 'var(--text-muted)', background: 'var(--surface-02)', borderRadius: 12 }}>
                  No shows in {localStorage.getItem('ticketly_city') || 'this city'} for this date. Try another day or switch city from the top bar.
                </div>
              )}
              {Array.from(
                displayShowtimes.reduce((groups, st) => {
                  const key = `${st.theatre_name}|${st.screen_name}|${st.format}`
                  const list = groups.get(key) || []
                  list.push(st)
                  groups.set(key, list)
                  return groups
                }, new Map<string, Showtime[]>()),
              ).map(([key, shows]) => (
                <div key={key} style={{ background: 'var(--surface-02)', border: '1px solid var(--border-subtle)', borderRadius: 12, padding: 16 }}>
                  <div style={{ fontWeight: 700, marginBottom: 4 }}>{shows[0].theatre_name}</div>
                  <div style={{ fontSize: 12, color: 'var(--text-muted)', marginBottom: 12 }}>
                    {shows[0].screen_name} · {shows[0].format} · {shows[0].city}
                  </div>
                  <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                    {shows.map(st => (
                      <button
                        key={st.id}
                        className="btn btn-secondary"
                        onClick={() => navigate(`/seats/${st.id}`)}
                        style={{ minWidth: 108, flexDirection: 'column', gap: 2, padding: '8px 12px' }}
                      >
                        <span>{new Date(st.start_time).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
                        <span style={{ fontSize: 11, color: '#F5A623' }}>₹{st.base_price}</span>
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Right — theatre info */}
          <div>
            <div style={{ background: 'var(--surface-02)', border: '1px solid var(--border-subtle)', borderRadius: 14, padding: 18, marginBottom: 16 }}>
              <p className="eyebrow" style={{ marginBottom: 10 }}>Before you book</p>
              <p style={{ fontSize: 14, color: 'var(--text-secondary)', lineHeight: 1.5 }}>
                Standard, premium, and recliner seats are priced separately. A convenience fee and GST are added at checkout. Seats stay held for 3 minutes.
              </p>
              <p style={{ fontSize: 13, color: 'var(--text-muted)', marginTop: 12 }}>
                {nearbyTheatres.length} theatre{nearbyTheatres.length === 1 ? '' : 's'} playing this film nearby.
              </p>
            </div>

            <div style={{ background: 'var(--surface-02)', border: '1px solid var(--border-subtle)', borderRadius: 14, padding: 18 }}>
              <p className="eyebrow" style={{ marginBottom: 12 }}>Top Theatres Nearby</p>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {nearbyTheatres.length === 0 && (
                  <p style={{ color: 'var(--text-muted)', fontSize: 13 }}>Theatres appear here once showtimes load.</p>
                )}
                {nearbyTheatres.map((st, index) => (
                  <TheatreCard
                    key={st.theatre_id || st.theatre_name}
                    theatre={{
                      id: st.theatre_id || index,
                      name: st.theatre_name || 'Theatre',
                      city: st.city || '',
                      address: st.screen_name || '',
                      supported_formats: [st.format],
                      base_price: st.base_price,
                      rank: index + 1,
                    }}
                  />
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
