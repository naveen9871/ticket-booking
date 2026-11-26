import { useEffect, useMemo, useState } from 'react'
import { motion } from 'framer-motion'
import api from '../api'
import { MovieCard, type MovieCardData } from '../components/MovieCard'
import { ChatPanel } from '../components/ChatPanel'

interface Props {
  city: string
}

const LANGUAGES = ['All', 'Telugu', 'Tamil', 'Hindi', 'Kannada', 'Malayalam', 'English']

export default function HomePage({ city }: Props) {
  const [movies, setMovies] = useState<MovieCardData[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [chatOpen, setChatOpen] = useState(false)
  const [language, setLanguage] = useState('All')

  useEffect(() => {
    api.get('/movies')
      .then(r => setMovies(r.data))
      .catch(() => setLoadError('Movies could not be loaded. Start the API and refresh.'))
      .finally(() => setLoading(false))
  }, [])

  const visible = useMemo(
    () => movies.filter(movie => language === 'All' || movie.language === language),
    [movies, language],
  )

  return (
    <div style={{ display: 'flex', minHeight: '100vh' }}>
      <aside className="left-chat">
        <ChatPanel city={city} />
      </aside>

      <main style={{ flex: 1, minWidth: 0, overflowY: 'auto' }}>
        <section style={{
          minHeight: 280,
          background: `
            linear-gradient(to bottom, rgba(9,12,16,0.25), rgba(9,12,16,0.94)),
            url('https://images.unsplash.com/photo-1489599849927-2ee91cede3ba?auto=format&fit=crop&w=1800&q=80')
            center / cover`,
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'flex-end',
          padding: '36px 28px 28px',
          position: 'relative',
        }}>
          <div style={{ position: 'relative', maxWidth: 760 }}>
            <p className="eyebrow" style={{ marginBottom: 10 }}>Now showing in {city}</p>
            <h1 style={{
              fontSize: 'clamp(32px, 5vw, 58px)',
              fontWeight: 900,
              lineHeight: 0.95,
              fontFamily: "'Space Grotesk',sans-serif",
              marginBottom: 12,
            }}>
              Book the show.{' '}
              <span className="gradient-text">Keep the good seats.</span>
            </h1>
            <p style={{ fontSize: 16, color: 'rgba(237,244,242,0.75)', maxWidth: 560, marginBottom: 18 }}>
              Pick a film, a theatre, and seats the way you would at the counter.
              Ask the concierge if you want it to shortlist shows around {city}.
            </p>
            <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
              <a href="#now-showing" className="btn btn-primary btn-lg">Browse showtimes</a>
              <button className="btn btn-secondary btn-lg" onClick={() => setChatOpen(true)}>
                Ask the concierge
              </button>
            </div>
          </div>
        </section>

        <div id="now-showing" style={{ padding: '24px 24px 48px', maxWidth: 1300, margin: '0 auto' }}>
          <div className="section-head">
            <div>
              <p className="eyebrow">This week</p>
              <h2 style={{ fontSize: 24 }}>Movies in {city}</h2>
            </div>
            <span className="pill pill-gold">Demo checkout</span>
          </div>

          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 18 }}>
            {LANGUAGES.map(item => (
              <button
                key={item}
                onClick={() => setLanguage(item)}
                style={{
                  padding: '6px 12px',
                  borderRadius: 999,
                  border: `1px solid ${language === item ? 'rgba(245,166,35,0.55)' : 'rgba(255,255,255,0.1)'}`,
                  background: language === item ? 'rgba(245,166,35,0.14)' : 'transparent',
                  color: language === item ? '#F5A623' : 'rgba(237,244,242,0.7)',
                  fontSize: 13,
                  fontWeight: 600,
                  cursor: 'pointer',
                }}
              >
                {item}
              </button>
            ))}
          </div>

          {loading ? (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(160px,1fr))', gap: 14 }}>
              {Array.from({ length: 8 }).map((_, i) => (
                <div key={i} className="skeleton" style={{ aspectRatio: '2/3' }} />
              ))}
            </div>
          ) : visible.length === 0 ? (
            <p style={{ color: 'var(--text-muted)' }}>{loadError || 'No movies in this language yet.'}</p>
          ) : (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(160px,1fr))', gap: 14 }}>
              {visible.map((movie, i) => (
                <motion.div key={movie.id} initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.03 }}>
                  <MovieCard movie={movie} />
                </motion.div>
              ))}
            </div>
          )}
        </div>
      </main>

      {chatOpen && (
        <div
          style={{ position: 'fixed', inset: 0, zIndex: 200, background: 'rgba(0,0,0,0.7)', display: 'flex', alignItems: 'flex-end' }}
          onClick={() => setChatOpen(false)}
        >
          <motion.div
            initial={{ y: '100%' }}
            animate={{ y: 0 }}
            transition={{ type: 'spring', damping: 30, stiffness: 300 }}
            style={{ width: '100%', height: '85vh', background: 'var(--surface-01)', borderRadius: '20px 20px 0 0', overflow: 'hidden' }}
            onClick={e => e.stopPropagation()}
          >
            <ChatPanel city={city} mobileOpen onClose={() => setChatOpen(false)} />
          </motion.div>
        </div>
      )}
    </div>
  )
}
