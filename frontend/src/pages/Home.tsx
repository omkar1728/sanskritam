import { Link } from 'react-router-dom'
import { bookmarkPath, toggleBookmark, useBookmarks } from '../bookmarks'
import { epicLabels } from './epics/helpers'
import './home.css'

export default function Home() {
  const marks = useBookmarks()
  return (
    <>
      <h1>Home</h1>
      <h2>Bookmarks</h2>
      {marks.length === 0 ? (
        <p className="muted">No bookmarks yet. Bookmark a śloka while reading and it will appear here.</p>
      ) : (
        <ul className="home-list">
          {marks.map(b => (
            <li key={`${b.epic}/${b.verseId}`}>
              <Link to={bookmarkPath(b)}>
                <strong>{b.label}</strong>
                <span className="devanagari" lang="sa">{b.snippet}</span>
                <span className="muted">{epicLabels(null, b.epic).name}</span>
              </Link>
              <button type="button" className="btn secondary" aria-label={`Remove bookmark ${b.label}`} onClick={() => toggleBookmark(b)}>Remove</button>
            </li>
          ))}
        </ul>
      )}
      <p><Link to="/epics">Browse the Epics</Link></p>
    </>
  )
}
