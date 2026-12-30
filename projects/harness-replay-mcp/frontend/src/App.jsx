import { useEffect, useState } from 'react'
import DiffAndTrustPanel from './components/DiffAndTrustPanel.jsx'
import HeroWorkbench from './components/HeroWorkbench.jsx'
import Navbar from './components/Navbar.jsx'
import PipelineVisualizer from './components/PipelineVisualizer.jsx'
import ReplayVault from './components/ReplayVault.jsx'

const API_BASE = import.meta.env.VITE_API_URL || ''

export default function App() {
  const [health, setHealth] = useState(null)
  const [theme, setTheme] = useState(() => localStorage.getItem('hr_theme') || 'dark')
  const [devMode, setDevMode] = useState(false)
  const [workspace, setWorkspace] = useState('sample_workspace')
  const [testCmd, setTestCmd] = useState('pytest -q')
  const [bugDescription, setBugDescription] = useState(
    'The sum_inclusive function gives the wrong total because it stops one number too early.'
  )
  const [model, setModel] = useState('openai/gpt-oss-120b')
  const [apiKey, setApiKey] = useState('')
  const [busy, setBusy] = useState(false)
  const [activeResult, setActiveResult] = useState(null)
  const [clusters, setClusters] = useState([])
  const [runs, setRuns] = useState([])
  const [error, setError] = useState('')

  const headers = () => {
    const h = { 'Content-Type': 'application/json' }
    if (apiKey.trim()) h['X-API-Key'] = apiKey.trim()
    return h
  }

  const refreshData = async () => {
    try {
      const [hRes, cRes, rRes] = await Promise.all([
        fetch(`${API_BASE}/health`),
        fetch(`${API_BASE}/api/clusters`, { headers: headers() }),
        fetch(`${API_BASE}/api/runs?limit=8`, { headers: headers() }),
      ])
      if (hRes.ok) setHealth(await hRes.json())
      if (cRes.ok) setClusters(await cRes.json())
      if (rRes.ok) setRuns(await rRes.json())
    } catch {
      // Backend might still be starting
    }
  }

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
    localStorage.setItem('hr_theme', theme)
  }, [theme])

  useEffect(() => {
    refreshData()
  }, [])

  const runVerify = async () => {
    setBusy(true)
    setError('')
    try {
      const res = await fetch(`${API_BASE}/api/verify`, {
        method: 'POST',
        headers: headers(),
        body: JSON.stringify({ workspace, test_cmd: testCmd }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Verification failed')
      setActiveResult({ mode: 'verify', ...data })
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const runFix = async () => {
    setBusy(true)
    setError('')
    try {
      const res = await fetch(`${API_BASE}/api/fix`, {
        method: 'POST',
        headers: headers(),
        body: JSON.stringify({
          workspace,
          bug_description: bugDescription,
          test_cmd: testCmd,
          max_attempts: 3,
          model,
        }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Auto-fix failed')
      setActiveResult({ mode: 'fix', ...data })
      await refreshData()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const replayRun = async (runId) => {
    setBusy(true)
    setError('')
    try {
      const res = await fetch(`${API_BASE}/api/runs/${runId}/replay`, {
        method: 'POST',
        headers: headers(),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Replay failed')
      setActiveResult({
        mode: 'replay',
        run_id: runId,
        passed: data.current_verification.passed,
        stage: data.current_verification.stage,
        signature_id: data.saved_run.signature_id,
        output: data.current_verification.output,
        patch_summary: data.saved_run.patch_summary,
        eval_score: data.saved_run.eval_score,
      })
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="app-shell">
      <Navbar
        health={health}
        devMode={devMode}
        onToggleDevMode={() => setDevMode((d) => !d)}
        theme={theme}
        onToggleTheme={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
      />

      <HeroWorkbench
        theme={theme}
        devMode={devMode}
        workspace={workspace}
        setWorkspace={setWorkspace}
        testCmd={testCmd}
        setTestCmd={setTestCmd}
        bugDescription={bugDescription}
        setBugDescription={setBugDescription}
        model={model}
        setModel={setModel}
        apiKey={apiKey}
        setApiKey={setApiKey}
        busy={busy}
        activeResult={activeResult}
        error={error}
        onVerify={runVerify}
        onFix={runFix}
      />

      <PipelineVisualizer busy={busy} activeResult={activeResult} />

      <div className="panels-grid">
        <DiffAndTrustPanel activeResult={activeResult} devMode={devMode} />
        <ReplayVault
          clusters={clusters}
          runs={runs}
          busy={busy}
          devMode={devMode}
          onReplay={replayRun}
        />
      </div>
    </div>
  )
}
