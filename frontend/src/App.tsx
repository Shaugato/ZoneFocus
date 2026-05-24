import {
  AlertTriangle,
  Bell,
  Camera,
  LayoutDashboard,
  Settings,
  ShieldAlert,
  Trash2,
  Wifi,
  WifiOff,
} from 'lucide-react'
import { useEffect, useMemo, useRef, useState, type MouseEvent } from 'react'

type View = 'live' | 'incidents' | 'setup'
type Severity = 'low' | 'medium' | 'high'
type Rule = { id: string; name: string; statement: string; severity: Severity; composer_authored: boolean }
type NormalizedRect = { x: number; y: number; w: number; h: number }
type Zone = { id: string; camera_id: string; name: string; rule_id: string; bbox: number[] }
type Incident = {
  id: string
  zone_id: string
  zone_name: string
  rule_id: string
  object_label: string
  severity: Severity
  reason: string
  bbox_json: number[]
  snapshot_path: string
  status: 'open' | 'closed'
  created_at: string
}
type DashboardData = { rules: Rule[]; zones: Zone[]; incidents: Incident[] }
type SortKey = 'created_at' | 'zone_name' | 'object_label' | 'severity'
type SortConfig = { key: SortKey; direction: 'asc' | 'desc' }

const API = 'http://127.0.0.1:8000'
const WS = 'ws://127.0.0.1:8000/ws'
const DEFAULT_CAMERA_ID = 'default'
const SEVERITY_RANK: Record<Severity, number> = { high: 3, medium: 2, low: 1 }

async function fetchDashboardData(): Promise<DashboardData> {
  const [rulesRes, zonesRes, incidentsRes] = await Promise.all([
    fetch(`${API}/api/rules`),
    fetch(`${API}/api/zones?camera_id=${encodeURIComponent(DEFAULT_CAMERA_ID)}`),
    fetch(`${API}/api/incidents`),
  ])
  const rulesJson = await rulesRes.json()
  const zonesJson = await zonesRes.json()
  const incidentsJson = await incidentsRes.json()
  return {
    rules: rulesJson.rules ?? [],
    zones: zonesJson.zones ?? [],
    incidents: incidentsJson.incidents ?? [],
  }
}

function rectFromBbox(bbox: number[]): NormalizedRect {
  return { x: bbox[0] ?? 0, y: bbox[1] ?? 0, w: bbox[2] ?? 0, h: bbox[3] ?? 0 }
}

function bboxFromRect(rect: NormalizedRect) {
  return [rect.x, rect.y, rect.w, rect.h]
}

function preferredDefaultRuleId(rules: Rule[]) {
  return rules.find((rule) => !rule.id.toLowerCase().includes('demo'))?.id ?? rules[0]?.id ?? ''
}

function severityClass(severity: string) {
  if (severity === 'high') return 'pill pill-high'
  if (severity === 'medium') return 'pill pill-medium'
  return 'pill pill-low'
}

function normalizeRect(start: { x: number; y: number }, end: { x: number; y: number }): NormalizedRect {
  const x = Math.min(start.x, end.x)
  const y = Math.min(start.y, end.y)
  return {
    x,
    y,
    w: Math.abs(end.x - start.x),
    h: Math.abs(end.y - start.y),
  }
}

function pointerToNormalized(canvas: HTMLCanvasElement, event: MouseEvent<HTMLCanvasElement>) {
  const bounds = canvas.getBoundingClientRect()
  const x = Math.max(0, Math.min(1, (event.clientX - bounds.left) / bounds.width))
  const y = Math.max(0, Math.min(1, (event.clientY - bounds.top) / bounds.height))
  return { x, y }
}

function drawRect(ctx: CanvasRenderingContext2D, rect: NormalizedRect, width: number, height: number, stroke: string, fill?: string) {
  const x = rect.x * width
  const y = rect.y * height
  const w = rect.w * width
  const h = rect.h * height
  if (fill) {
    ctx.fillStyle = fill
    ctx.fillRect(x, y, w, h)
  }
  ctx.strokeStyle = stroke
  ctx.lineWidth = 2
  ctx.strokeRect(x, y, w, h)
}

function drawLabel(ctx: CanvasRenderingContext2D, rect: NormalizedRect, width: number, height: number, label: string) {
  const x = rect.x * width
  const y = rect.y * height
  ctx.fillStyle = 'rgba(10, 10, 15, 0.75)'
  ctx.fillRect(x, Math.max(0, y - 24), Math.min(width - x, Math.max(80, label.length * 8 + 16)), 24)
  ctx.fillStyle = '#ececf3'
  ctx.font = '13px Inter, Segoe UI, Arial, sans-serif'
  ctx.fillText(label, x + 8, Math.max(16, y - 7))
}

function sortIncidents(incidents: Incident[], sort: SortConfig) {
  return [...incidents].sort((a, b) => {
    let comparison: number
    if (sort.key === 'severity') {
      comparison = SEVERITY_RANK[a.severity] - SEVERITY_RANK[b.severity]
    } else if (sort.key === 'created_at') {
      comparison = new Date(a.created_at).getTime() - new Date(b.created_at).getTime()
    } else {
      comparison = String(a[sort.key]).localeCompare(String(b[sort.key]))
    }
    return sort.direction === 'asc' ? comparison : -comparison
  })
}

function App() {
  const [view, setView] = useState<View>('live')
  const [rules, setRules] = useState<Rule[]>([])
  const [zones, setZones] = useState<Zone[]>([])
  const [incidents, setIncidents] = useState<Incident[]>([])
  const [incidentSort, setIncidentSort] = useState<SortConfig>({ key: 'created_at', direction: 'desc' })
  const [connectionState, setConnectionState] = useState<'connecting' | 'connected' | 'disconnected'>('connecting')
  const [cameraError, setCameraError] = useState('')
  const [videoReady, setVideoReady] = useState(false)
  const [cameraStream, setCameraStream] = useState<MediaStream | null>(null)
  const [referenceFrame, setReferenceFrame] = useState('')
  const [referenceFrameVersion, setReferenceFrameVersion] = useState(0)
  const [newZoneName, setNewZoneName] = useState('')
  const [newZoneRuleId, setNewZoneRuleId] = useState('')
  const [draftRect, setDraftRect] = useState<NormalizedRect | null>(null)
  const [drawStart, setDrawStart] = useState<{ x: number; y: number } | null>(null)
  const captureVideoRef = useRef<HTMLVideoElement | null>(null)
  const liveVideoRef = useRef<HTMLVideoElement | null>(null)
  const captureCanvasRef = useRef<HTMLCanvasElement | null>(null)
  const liveOverlayRef = useRef<HTMLCanvasElement | null>(null)
  const setupCanvasRef = useRef<HTMLCanvasElement | null>(null)
  const referenceImageRef = useRef<HTMLImageElement | null>(null)
  const uploadingRef = useRef(false)

  const activeIncidents = useMemo(
    () => incidents.filter((incident) => incident.status === 'open'),
    [incidents],
  )
  const activeByZone = useMemo(() => {
    const map = new Map<string, Incident>()
    activeIncidents.forEach((incident) => map.set(incident.zone_id, incident))
    return map
  }, [activeIncidents])
  const latestActiveIncident = activeIncidents[0]
  const sortedIncidents = useMemo(() => sortIncidents(incidents, incidentSort), [incidents, incidentSort])
  const ruleNameById = useMemo(() => new Map(rules.map((rule) => [rule.id, rule.name])), [rules])

  async function refreshData() {
    const data = await fetchDashboardData()
    setRules(data.rules)
    setZones(data.zones)
    setIncidents(data.incidents)
    setNewZoneRuleId((current) => current || preferredDefaultRuleId(data.rules))
  }

  useEffect(() => {
    let cancelled = false
    fetchDashboardData()
      .then((data) => {
        if (cancelled) return
        setRules(data.rules)
        setZones(data.zones)
        setIncidents(data.incidents)
        setNewZoneRuleId((current) => current || preferredDefaultRuleId(data.rules))
      })
      .catch(console.error)
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    let ws: WebSocket | null = null
    let ping = 0
    let retry = 0
    let stopped = false

    function handleMessage(evt: MessageEvent<string>) {
      const msg = JSON.parse(evt.data)
      if (msg.type === 'incident_created') {
        const incident = msg.payload as Incident
        setIncidents((prev) => [incident, ...prev])
      }
      if (msg.type === 'incident_closed') {
        const { id, status } = msg.payload as { id: string; status: 'closed' }
        setIncidents((prev) => prev.map((incident) => (incident.id === id ? { ...incident, status } : incident)))
      }
    }

    function connect() {
      setConnectionState('connecting')
      ws = new WebSocket(WS)
      ws.onopen = () => {
        console.info('connected')
        setConnectionState('connected')
        void refreshData()
        ping = window.setInterval(() => {
          if (ws?.readyState === WebSocket.OPEN) ws.send('ping')
        }, 15000)
      }
      ws.onmessage = handleMessage
      ws.onerror = () => {
        ws?.close()
      }
      ws.onclose = () => {
        window.clearInterval(ping)
        if (stopped) return
        setConnectionState('disconnected')
        retry = window.setTimeout(connect, 2000)
      }
    }

    connect()
    return () => {
      stopped = true
      window.clearInterval(ping)
      window.clearTimeout(retry)
      ws?.close()
    }
  }, [])

  useEffect(() => {
    let stream: MediaStream | null = null
    let cancelled = false
    navigator.mediaDevices
      .getUserMedia({ video: true })
      .then((mediaStream) => {
        if (cancelled) {
          mediaStream.getTracks().forEach((track) => track.stop())
          return
        }
        stream = mediaStream
        setCameraStream(mediaStream)
        setCameraError('')
      })
      .catch((error: unknown) => {
        const denied = error instanceof DOMException && error.name === 'NotAllowedError'
        setCameraError(denied ? 'Camera permission is blocked in this browser.' : 'Camera unavailable.')
      })
    return () => {
      cancelled = true
      stream?.getTracks().forEach((track) => track.stop())
    }
  }, [])

  useEffect(() => {
    if (captureVideoRef.current) captureVideoRef.current.srcObject = cameraStream
    if (liveVideoRef.current) liveVideoRef.current.srcObject = cameraStream
  }, [cameraStream, view])

  useEffect(() => {
    const id = window.setInterval(async () => {
      if (uploadingRef.current || !videoReady) return
      const video = captureVideoRef.current
      const canvas = captureCanvasRef.current
      if (!video || !canvas || video.videoWidth === 0 || video.videoHeight === 0) return

      uploadingRef.current = true
      try {
        canvas.width = video.videoWidth
        canvas.height = video.videoHeight
        const ctx = canvas.getContext('2d')
        if (!ctx) return
        ctx.drawImage(video, 0, 0, canvas.width, canvas.height)
        const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.7))
        if (!blob) return
        const formData = new FormData()
        formData.append('file', blob, 'frame.jpg')
        formData.append('camera_id', DEFAULT_CAMERA_ID)
        formData.append('captured_at', new Date().toISOString())
        await fetch(`${API}/api/frame`, { method: 'POST', body: formData })
      } finally {
        uploadingRef.current = false
      }
    }, 2500)
    return () => window.clearInterval(id)
  }, [videoReady])

  useEffect(() => {
    const overlay = liveOverlayRef.current
    const video = liveVideoRef.current
    if (!overlay || !video) return

    let raf = 0
    const draw = () => {
      const width = video.clientWidth
      const height = video.clientHeight
      overlay.width = width
      overlay.height = height
      const ctx = overlay.getContext('2d')
      if (!ctx) {
        raf = requestAnimationFrame(draw)
        return
      }
      ctx.clearRect(0, 0, width, height)
      zones.forEach((zone) => {
        const active = activeByZone.get(zone.id)
        drawRect(
          ctx,
          rectFromBbox(zone.bbox),
          width,
          height,
          active ? '#ff5757' : '#7c5cff',
          active ? 'rgba(255, 87, 87, 0.18)' : 'rgba(124, 92, 255, 0.14)',
        )
      })
      raf = requestAnimationFrame(draw)
    }
    raf = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(raf)
  }, [zones, activeByZone, view])

  useEffect(() => {
    function redrawSetup() {
      const canvas = setupCanvasRef.current
      const image = referenceImageRef.current
      if (!canvas || !image) return
      const bounds = image.getBoundingClientRect()
      const dpr = window.devicePixelRatio || 1
      canvas.width = Math.max(1, Math.round(bounds.width * dpr))
      canvas.height = Math.max(1, Math.round(bounds.height * dpr))
      canvas.style.width = `${bounds.width}px`
      canvas.style.height = `${bounds.height}px`
      const ctx = canvas.getContext('2d')
      if (!ctx) return
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      ctx.clearRect(0, 0, bounds.width, bounds.height)
      zones.forEach((zone) => {
        const rect = rectFromBbox(zone.bbox)
        drawRect(ctx, rect, bounds.width, bounds.height, '#7c5cff', 'rgba(124, 92, 255, 0.14)')
        drawLabel(ctx, rect, bounds.width, bounds.height, zone.name)
      })
      if (draftRect) {
        drawRect(ctx, draftRect, bounds.width, bounds.height, '#ffbc4d', 'rgba(255, 188, 77, 0.16)')
      }
    }
    redrawSetup()
    window.addEventListener('resize', redrawSetup)
    return () => window.removeEventListener('resize', redrawSetup)
  }, [zones, draftRect, referenceFrame, referenceFrameVersion])

  function captureReferenceFrame() {
    const video = captureVideoRef.current
    const canvas = captureCanvasRef.current
    if (!video || !canvas || video.videoWidth === 0 || video.videoHeight === 0) {
      const fallbackCanvas = document.createElement('canvas')
      fallbackCanvas.width = 960
      fallbackCanvas.height = 540
      const ctx = fallbackCanvas.getContext('2d')
      if (!ctx) return
      ctx.fillStyle = '#111116'
      ctx.fillRect(0, 0, fallbackCanvas.width, fallbackCanvas.height)
      ctx.fillStyle = '#24242c'
      ctx.fillRect(70, 70, 820, 150)
      ctx.fillRect(70, 270, 820, 150)
      ctx.fillStyle = '#3c365a'
      for (let i = 0; i < 8; i += 1) {
        ctx.fillRect(95 + i * 95, 100, 55, 90)
        ctx.fillRect(110 + i * 95, 300, 60, 85)
      }
      ctx.strokeStyle = '#7c5cff'
      ctx.lineWidth = 3
      ctx.strokeRect(70, 70, 820, 350)
      setReferenceFrame(fallbackCanvas.toDataURL('image/jpeg', 0.7))
      setDraftRect(null)
      return
    }
    canvas.width = video.videoWidth
    canvas.height = video.videoHeight
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height)
    setReferenceFrame(canvas.toDataURL('image/jpeg', 0.7))
    setDraftRect(null)
  }

  async function createZone() {
    if (!draftRect || !newZoneName.trim() || !newZoneRuleId || draftRect.w < 0.005 || draftRect.h < 0.005) return
    const response = await fetch(`${API}/api/zones`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        camera_id: DEFAULT_CAMERA_ID,
        name: newZoneName.trim(),
        rule_id: newZoneRuleId,
        bbox: bboxFromRect(draftRect),
      }),
    })
    if (!response.ok) {
      console.error(await response.text())
      return
    }
    setDraftRect(null)
    setNewZoneName('')
    await refreshData()
  }

  async function deleteZone(zoneId: string) {
    const response = await fetch(`${API}/api/zones/${zoneId}`, { method: 'DELETE' })
    if (response.ok) await refreshData()
  }

  function updateIncidentSort(key: SortKey) {
    setIncidentSort((current) => {
      if (current.key === key) return { key, direction: current.direction === 'asc' ? 'desc' : 'asc' }
      return { key, direction: key === 'created_at' ? 'desc' : 'asc' }
    })
  }

  function sortIndicator(key: SortKey) {
    if (incidentSort.key !== key) return ''
    return incidentSort.direction === 'asc' ? ' up' : ' down'
  }

  const bannerText = latestActiveIncident
    ? `${latestActiveIncident.severity} · ${latestActiveIncident.object_label} in ${latestActiveIncident.zone_name}`
    : 'Monitoring...'

  return (
    <div className="app-root">
      <aside className="sidebar">
        <div className="brand"><ShieldAlert size={18} /> ZoneFocus</div>
        <button className={view === 'live' ? 'nav active' : 'nav'} onClick={() => setView('live')}><LayoutDashboard size={16} /> Live Monitor</button>
        <button className={view === 'incidents' ? 'nav active' : 'nav'} onClick={() => setView('incidents')}><Bell size={16} /> Incidents</button>
        <button className={view === 'setup' ? 'nav active' : 'nav'} onClick={() => setView('setup')}><Settings size={16} /> Setup</button>
        <div className={connectionState === 'connected' ? 'connection connected' : 'connection disconnected'}>
          {connectionState === 'connected' ? <Wifi size={15} /> : <WifiOff size={15} />}
          {connectionState}
        </div>
      </aside>

      <main className="main">
        <header className={latestActiveIncident ? 'top-banner alerting' : 'top-banner'}><AlertTriangle size={16} /> {bannerText}</header>
        <video
          ref={captureVideoRef}
          autoPlay
          muted
          playsInline
          className="camera-source"
          onLoadedMetadata={() => setVideoReady(true)}
        />
        <canvas ref={captureCanvasRef} className="hidden" />

        {view === 'live' && (
          <section className="grid">
            <div className="card">
              <div className="card-title"><Camera size={15} /> Live Webcam</div>
              <div className="video-wrap">
                <video
                  ref={liveVideoRef}
                  autoPlay
                  muted
                  playsInline
                  className="video"
                  onLoadedMetadata={() => setVideoReady(true)}
                />
                <canvas ref={liveOverlayRef} className="overlay" />
                {cameraError && <div className="camera-error">{cameraError}</div>}
              </div>
            </div>
            <div className="card">
              <div className="card-title">Active Alerts</div>
              <div className="stack">
                {activeIncidents.length === 0 && <div className="muted">No active alerts.</div>}
                {activeIncidents.slice(0, 4).map((inc) => (
                  <div key={inc.id} className="alert-item">
                    <div className={severityClass(inc.severity)}>{inc.severity}</div>
                    <div>{inc.object_label} - {inc.zone_name}</div>
                  </div>
                ))}
              </div>
            </div>
          </section>
        )}

        {view === 'incidents' && (
          <section className="card">
            <div className="card-title">Incident Log</div>
            <table className="table">
              <thead>
                <tr>
                  <th>Snapshot</th>
                  <th><button className="th-button" onClick={() => updateIncidentSort('zone_name')}>Zone{sortIndicator('zone_name')}</button></th>
                  <th><button className="th-button" onClick={() => updateIncidentSort('object_label')}>Object{sortIndicator('object_label')}</button></th>
                  <th><button className="th-button" onClick={() => updateIncidentSort('severity')}>Severity{sortIndicator('severity')}</button></th>
                  <th>Reason</th>
                  <th>Status</th>
                  <th><button className="th-button" onClick={() => updateIncidentSort('created_at')}>Time{sortIndicator('created_at')}</button></th>
                </tr>
              </thead>
              <tbody>
                {sortedIncidents.map((inc) => (
                  <tr key={inc.id}>
                    <td><img src={`${API}/snapshots/${inc.snapshot_path}`} className="thumb" alt="" /></td>
                    <td>{inc.zone_name}</td>
                    <td>{inc.object_label}</td>
                    <td><span className={severityClass(inc.severity)}>{inc.severity}</span></td>
                    <td>{inc.reason}</td>
                    <td>{inc.status}</td>
                    <td>{new Date(inc.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}

        {view === 'setup' && (
          <section className="grid">
            <div className="card">
              <div className="card-title">Zone Setup</div>
              <div className="zone-toolbar">
                <button className="btn" onClick={captureReferenceFrame}>Capture reference frame</button>
                <input value={newZoneName} onChange={(e) => setNewZoneName(e.target.value)} placeholder="Zone name" className="field" />
                <select value={newZoneRuleId} onChange={(e) => setNewZoneRuleId(e.target.value)} className="field">
                  {rules.map((rule) => <option key={rule.id} value={rule.id}>{rule.name}</option>)}
                </select>
                <button className="btn" onClick={createZone} disabled={!draftRect || !newZoneName.trim() || !newZoneRuleId}>Save Zone</button>
              </div>
              <div className="setup-wrap">
                {referenceFrame ? (
                  <div className="reference-frame">
                    <img
                      ref={referenceImageRef}
                      src={referenceFrame}
                      className="reference-image"
                      alt=""
                      onLoad={() => setReferenceFrameVersion((current) => current + 1)}
                    />
                    <canvas
                      ref={setupCanvasRef}
                      className="drawing-layer"
                      onMouseDown={(e) => setDrawStart(pointerToNormalized(e.currentTarget, e))}
                      onMouseMove={(e) => {
                        if (!drawStart) return
                        setDraftRect(normalizeRect(drawStart, pointerToNormalized(e.currentTarget, e)))
                      }}
                      onMouseUp={(e) => {
                        if (drawStart) setDraftRect(normalizeRect(drawStart, pointerToNormalized(e.currentTarget, e)))
                        setDrawStart(null)
                      }}
                    />
                  </div>
                ) : (
                  <div className="setup-empty">{cameraError || 'Capture a reference frame before drawing zones.'}</div>
                )}
              </div>
            </div>
            <div className="card">
              <div className="card-title">Rules</div>
              <div className="stack">
                {rules.map((rule) => (
                  <div key={rule.id} className="rule-item">
                    <div>{rule.name}</div>
                    {rule.composer_authored && <span className="composer-badge">Composer</span>}
                  </div>
                ))}
              </div>
              <div className="card-title after-list">Zones</div>
              <div className="stack">
                {zones.map((zone) => (
                  <div key={zone.id} className="rule-item">
                    <div>
                      <div>{zone.name}</div>
                      <div className="zone-rule">{ruleNameById.get(zone.rule_id) ?? zone.rule_id}</div>
                    </div>
                    <button className="icon-btn" onClick={() => deleteZone(zone.id)} aria-label={`Delete ${zone.name}`}>
                      <Trash2 size={15} />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </section>
        )}
      </main>
    </div>
  )
}

export default App
