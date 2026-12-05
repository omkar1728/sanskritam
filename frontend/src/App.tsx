import { useEffect, type ReactElement } from 'react'
import { Navigate, NavLink, Route, Routes } from 'react-router-dom'
import { DATA_MODE, packSource } from './api'
import Home from './pages/Home'
import Library from './pages/Library'
import Generate from './pages/Generate'
import Learn from './pages/Learn'
import EpicsHome from './pages/epics/EpicsHome'
import Kandas from './pages/epics/Kandas'
import Sargas from './pages/epics/Sargas'
import SargaView from './pages/epics/SargaView'
import SargaReader from './pages/epics/SargaReader'
import Settings from './pages/Settings'
import Terminal from './pages/Terminal'
import { packGate } from './pages/packUi'
import { usePackStatus } from './pages/usePackStatus'

// the offline pack app is an epic reader: no library, rendering or terminal
const PACK = DATA_MODE === 'pack'

export default function App() {
  const status = usePackStatus(packSource)
  useEffect(() => { void packSource?.open() }, [])
  const gate = PACK ? packGate(status) : 'page'
  // data pages unmount while the library is (re)opening, so they load afresh after the folder changes
  const data = (page: ReactElement) => gate === 'page' ? page
    : gate === 'setup' ? <Navigate to="/settings" replace />
      : <p className="muted" role="status">Opening the data folder…</p>

  return (
    <>
      <nav className="app-nav">
        <span className="brand">Sanskrit Śloka Studio</span>
        <NavLink to="/" end>Home</NavLink>
        {!PACK && <NavLink to="/library">Library</NavLink>}
        {!PACK && <NavLink to="/generate">Generate</NavLink>}
        <NavLink to="/epics">Epics</NavLink>
        {!PACK && <NavLink to="/terminal">EC2 Terminal</NavLink>}
        <NavLink to="/settings">Settings</NavLink>
      </nav>
      <main>
        <Routes>
          <Route path="/" element={<Home />} />
          {!PACK && (
            <>
              <Route path="/library" element={<Library />} />
              <Route path="/generate" element={<Generate />} />
              <Route path="/terminal" element={<Terminal />} />
            </>
          )}
          <Route path="/learn/:jobId" element={data(<Learn />)} />
          <Route path="/epics" element={data(<EpicsHome />)} />
          <Route path="/epics/:epic" element={data(<Kandas />)} />
          <Route path="/epics/:epic/:kanda" element={data(<Sargas />)} />
          <Route path="/epics/:epic/:kanda/:sarga" element={data(<SargaView />)} />
          <Route path="/epics/:epic/:kanda/:sarga/read/:verseId" element={data(<SargaReader />)} />
          <Route path="/settings" element={<Settings />} />
          {PACK && <Route path="*" element={<Navigate to="/" replace />} />}
        </Routes>
      </main>
    </>
  )
}
