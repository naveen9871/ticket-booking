import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { BarChart, Bar, ResponsiveContainer, XAxis, Tooltip } from 'recharts'
import api from '../api'

export default function TheatreOwnerDashboard() {
  const [activeTab, setActiveTab] = useState<'overview' | 'shows' | 'pricing' | 'screens'>('overview')
  const [data, setData] = useState<any>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api.get('/owner/dashboard')
      .then(r => setData(r.data))
      .catch(e => setError(e?.response?.data?.detail || 'Could not load this theatre.'))
  }, [])

  const occupancy = data?.occupancy_week || []
  const screens = (data?.screens || []).map((s: any) => ({ ...s, format: s.name, status: s.status || 'Active' }))
  const shows = (data?.shows || []).map((s: any) => ({
    id: s.id,
    movie: s.movie,
    time: s.start_time ? new Date(s.start_time).toLocaleString([], { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '',
    format: s.format,
    screen_name: s.screen_name,
    seats_sold: s.seats_sold,
    capacity: s.capacity || 1,
    revenue: s.revenue,
    base_price: s.base_price,
  }))
  const stats = data?.stats || { revenue_today: 0, seats_sold_today: 0, occupancy: 0, active_shows: 0 }
  const theatre = data?.theatre

  const TABS = [
    { id: 'overview', label: '📊 Overview' },
    { id: 'shows', label: '🎬 Shows' },
    { id: 'screens', label: '🖥️ Screens' },
    { id: 'pricing', label: '💰 Pricing' },
  ] as const

  return (
    <div style={{ minHeight: '100vh', background: 'var(--surface-base)', padding: 24 }}>
      <div style={{ maxWidth: 1300, margin: '0 auto' }}>

        {/* Header */}
        <div style={{ marginBottom: 24 }}>
          <p className="eyebrow">Theatre Owner</p>
          <h1 style={{ fontSize: 30, fontWeight: 800, fontFamily: "'Space Grotesk',sans-serif", marginTop: 4 }}>
            {theatre ? `${theatre.name} — ${theatre.city}` : 'Theatre dashboard'}
          </h1>
          <p style={{ color: 'var(--text-secondary)', fontSize: 14, marginTop: 6 }}>
            {error || (theatre ? `${theatre.address} · ${theatre.screen_count} screens · ${theatre.approval_status}` : 'Loading your theatre…')}
          </p>
        </div>

        {/* Quick stats */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(160px,1fr))', gap: 12, marginBottom: 24 }}>
          {[
            { label: "Today's Revenue", value: `₹${Number(stats.revenue_today).toLocaleString('en-IN')}`, color: '#F5A623' },
            { label: 'Seats Sold Today', value: String(stats.seats_sold_today), color: '#8FD6C8' },
            { label: 'Occupancy Rate', value: `${stats.occupancy}%`, color: '#22C55E' },
            { label: 'Shows Today', value: String(stats.active_shows), color: '#A855F7' },
          ].map((s, i) => (
            <motion.div
              key={s.label}
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.05 }}
              className="stat-card"
            >
              <div style={{ fontSize: 12, color: 'var(--text-muted)', marginBottom: 8 }}>{s.label}</div>
              <div className="stat-value" style={{ color: s.color, fontSize: 28 }}>{s.value}</div>
            </motion.div>
          ))}
        </div>

        {/* Tabs */}
        <div style={{ display: 'flex', gap: 4, marginBottom: 20, background: 'rgba(255,255,255,0.04)', borderRadius: 12, padding: 4, width: 'fit-content' }}>
          {TABS.map(t => (
            <button
              key={t.id}
              onClick={() => setActiveTab(t.id)}
              style={{
                padding: '8px 16px', borderRadius: 9,
                background: activeTab === t.id ? 'rgba(245,166,35,0.15)' : 'transparent',
                border: `1px solid ${activeTab === t.id ? 'rgba(245,166,35,0.4)' : 'transparent'}`,
                color: activeTab === t.id ? '#F5A623' : 'rgba(237,244,242,0.6)',
                fontSize: 13, fontWeight: 600, cursor: 'pointer', transition: 'all 0.15s',
              }}
            >{t.label}</button>
          ))}
        </div>

        {/* Tab content */}
        {activeTab === 'overview' && (
          <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0,1.4fr) minmax(0,1fr)', gap: 20 }}>
            {/* Occupancy chart */}
            <div style={{ background: 'var(--surface-02)', border: '1px solid var(--border-subtle)', borderRadius: 14, padding: 20 }}>
              <p className="eyebrow" style={{ marginBottom: 4 }}>This Week's Occupancy</p>
              <h3 style={{ fontSize: 20, marginBottom: 16 }}>Daily seat fill rate</h3>
              <ResponsiveContainer width="100%" height={180}>
                <BarChart data={occupancy} barSize={28}>
                  <XAxis dataKey="day" tick={{ fontSize: 11, fill: 'rgba(237,244,242,0.5)' }} axisLine={false} tickLine={false} />
                  <Tooltip contentStyle={{ background: '#141C28', border: '1px solid rgba(255,255,255,0.1)', borderRadius: 8, fontSize: 12 }} formatter={(v: any) => [`${v}%`, 'Occupancy']} />
                  <Bar dataKey="pct" fill="#F5A623" radius={[5,5,0,0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>

            {/* Recent shows */}
            <div style={{ background: 'var(--surface-02)', border: '1px solid var(--border-subtle)', borderRadius: 14, padding: 20 }}>
              <p className="eyebrow" style={{ marginBottom: 4 }}>Revenue Breakdown</p>
              <h3 style={{ fontSize: 20, marginBottom: 16 }}>Today's shows</h3>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {shows.slice(0, 4).map(s => (
                  <div key={s.id} style={{
                    background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.07)',
                    borderRadius: 10, padding: '10px 14px',
                  }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                      <span style={{ fontWeight: 600, fontSize: 13 }}>{s.movie}</span>
                      <span className="pill pill-teal" style={{ fontSize: 9 }}>{s.format}</span>
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, color: 'var(--text-muted)' }}>
                      <span>{s.seats_sold}/{s.capacity} seats · {Math.round(s.seats_sold/s.capacity*100)}%</span>
                      <span style={{ color: '#22C55E', fontWeight: 600 }}>₹{s.revenue.toLocaleString('en-IN')}</span>
                    </div>
                    <div style={{ marginTop: 6, height: 4, borderRadius: 999, background: 'rgba(255,255,255,0.08)', overflow: 'hidden' }}>
                      <div style={{ height: '100%', width: `${Math.round(s.seats_sold/s.capacity*100)}%`, background: 'linear-gradient(90deg, #8FD6C8, #F5A623)', borderRadius: 999 }} />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {activeTab === 'shows' && (
          <div style={{ background: 'var(--surface-02)', border: '1px solid var(--border-subtle)', borderRadius: 14, padding: 20 }}>
            <div className="section-head">
              <div>
                <p className="eyebrow">Show Manager</p>
                <h3 style={{ fontSize: 20, marginTop: 4 }}>All scheduled shows</h3>
              </div>
              <button className="btn btn-ghost btn-sm" disabled title="Schedule shows from the admin catalog">Scheduled</button>
            </div>
            <table className="data-table">
              <thead>
                <tr><th>Movie</th><th>Date / Time</th><th>Format</th><th>Occupancy</th><th>Revenue</th><th>Screen</th></tr>
              </thead>
              <tbody>
                {shows.map(s => (
                  <tr key={s.id}>
                    <td style={{ fontWeight: 600, color: 'var(--text-primary)' }}>{s.movie}</td>
                    <td>{s.time}</td>
                    <td><span className="pill pill-teal" style={{ fontSize: 9 }}>{s.format}</span></td>
                    <td>
                      <span style={{ color: s.seats_sold/s.capacity > 0.85 ? '#22C55E' : '#F5A623', fontWeight: 600 }}>
                        {Math.round(s.seats_sold/s.capacity*100)}%
                      </span>
                    </td>
                    <td style={{ color: '#22C55E', fontWeight: 600 }}>₹{s.revenue.toLocaleString()}</td>
                    <td>{s.screen_name || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {activeTab === 'screens' && (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill,minmax(280px,1fr))', gap: 14 }}>
            {screens.map(sc => (
              <div key={sc.id} style={{ background: 'var(--surface-02)', border: '1px solid var(--border-subtle)', borderRadius: 14, padding: 20 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 12 }}>
                  <h3 style={{ fontSize: 16, fontWeight: 700 }}>{sc.name}</h3>
                  <span className={`pill ${sc.status === 'Active' ? 'pill-success' : 'pill-error'}`} style={{ fontSize: 10 }}>
                    {sc.status}
                  </span>
                </div>
                <div style={{ fontSize: 13, color: 'var(--text-secondary)', marginBottom: 8 }}>
                  Capacity: {sc.capacity} seats
                </div>
                <span className="pill pill-teal" style={{ fontSize: 10, marginBottom: 14, display: 'inline-block' }}>{sc.format}</span>
                <div style={{ display: 'flex', gap: 8 }}>
                  <button className="btn btn-secondary btn-sm" style={{ flex: 1 }}>Configure</button>
                  <button className="btn btn-primary btn-sm" style={{ flex: 1 }}>Seat Layout</button>
                </div>
              </div>
            ))}
            <div style={{
              background: 'rgba(255,255,255,0.02)', border: '2px dashed rgba(255,255,255,0.1)',
              borderRadius: 14, padding: 20, display: 'grid', placeItems: 'center',
              minHeight: 160, cursor: 'pointer',
            }}>
              <div style={{ textAlign: 'center' }}>
                <div style={{ fontSize: 32, marginBottom: 8, opacity: 0.5 }}>+</div>
                <div style={{ color: 'var(--text-muted)', fontSize: 14 }}>Add New Screen</div>
              </div>
            </div>
          </div>
        )}

        {activeTab === 'pricing' && (
          <div style={{ background: 'var(--surface-02)', border: '1px solid var(--border-subtle)', borderRadius: 14, padding: 20 }}>
            <div className="section-head" style={{ marginBottom: 20 }}>
              <div>
                <p className="eyebrow">Pricing</p>
                <h3 style={{ fontSize: 20, marginTop: 4 }}>Base price on each show</h3>
              </div>
            </div>
            <div style={{ display: 'grid', gap: 10 }}>
              {shows.length === 0 && <p style={{ color: 'var(--text-muted)' }}>No upcoming shows.</p>}
              {shows.slice(0, 12).map(s => (
                <div key={s.id} style={{ display: 'flex', justifyContent: 'space-between', padding: '12px 14px', borderRadius: 10, background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.07)' }}>
                  <span style={{ fontWeight: 600 }}>{s.movie} · {s.format}</span>
                  <span style={{ color: '#F5A623', fontWeight: 700 }}>₹{s.base_price}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
