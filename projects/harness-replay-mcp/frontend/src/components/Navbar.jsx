import { Code2, Moon, ShieldCheck, Sun } from 'lucide-react'

export default function Navbar({ health, devMode, onToggleDevMode, theme, onToggleTheme }) {
  const isOnline = health?.status === 'ok'

  return (
    <nav className="navbar">
      <div className="brand">
        <div className="brand-mark">
          <ShieldCheck size={16} />
        </div>
        <span>Harness Replay</span>
      </div>

      <div className="nav-controls">
        <span className="status-chip">
          <span className={`status-dot ${isOnline ? 'online' : 'offline'}`} />
          {isOnline ? 'System Online' : 'Connecting...'}
        </span>

        {devMode && (
          <span className="status-chip">
            {health?.langfuse_enabled ? 'Langfuse: Active' : 'Langfuse: Local'}
          </span>
        )}

        <button
          type="button"
          className="dev-toggle"
          onClick={onToggleTheme}
          title="Switch light/dark theme"
        >
          {theme === 'dark' ? <Sun size={14} /> : <Moon size={14} />}
          {theme === 'dark' ? 'Light' : 'Dark'}
        </button>

        <button
          type="button"
          className={`dev-toggle ${devMode ? 'active' : ''}`}
          onClick={onToggleDevMode}
        >
          <Code2 size={14} />
          {devMode ? 'Developer Mode: ON' : 'Developer Mode'}
        </button>
      </div>
    </nav>
  )
}
