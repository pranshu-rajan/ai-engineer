import { useRef } from 'react'
import { useGSAP } from '@gsap/react'
import gsap from 'gsap'
import { CheckCircle2, Play, ShieldAlert, Wrench } from 'lucide-react'
import { Highlight, themes } from 'prism-react-renderer'

const BUGGY_SNIPPET = `def sum_inclusive(n: int) -> int:
    """Return sum of 1..n inclusive."""
    total = 0
    for i in range(1, n):  # stops 1 early!
        total += i
    return total`

const FIXED_SNIPPET = `def sum_inclusive(n: int) -> int:
    """Return sum of 1..n inclusive."""
    total = 0
    for i in range(1, n + 1):  # verified fix
        total += i
    return total`

export default function HeroWorkbench({
  theme,
  devMode,
  workspace,
  setWorkspace,
  testCmd,
  setTestCmd,
  bugDescription,
  setBugDescription,
  model,
  setModel,
  apiKey,
  setApiKey,
  busy,
  activeResult,
  error,
  onVerify,
  onFix,
}) {
  const heroRef = useRef(null)

  useGSAP(
    () => {
      gsap.from('.hero-stagger', {
        y: 16,
        opacity: 0,
        duration: 0.55,
        stagger: 0.08,
        ease: 'power2.out',
      })
    },
    { scope: heroRef }
  )

  const isFixed = Boolean(activeResult?.passed)
  const codeToShow = isFixed ? FIXED_SNIPPET : BUGGY_SNIPPET

  return (
    <section className="hero-grid" ref={heroRef}>
      <div>
        <div className="eyebrow hero-stagger">Verified Software Maintenance</div>
        <h1 className="hero-title hero-stagger">
          AI that fixes software bugs—and proves the fix works before shipping.
        </h1>
        <p className="hero-sub hero-stagger">
          Standard AI coding tools guess a change and hope nothing breaks. Harness Replay tests
          every edit against real automated checks, remembers recurring errors to save cost, and
          undoes any change that fails verification.
        </p>

        <div className="workbench-box hero-stagger">
          <label className="field-label">
            Describe the problem in plain English
            <textarea
              className="textarea"
              rows={2}
              value={bugDescription}
              onChange={(e) => setBugDescription(e.target.value)}
              placeholder="e.g. sum_inclusive gives the wrong total because it stops one number early."
            />
          </label>

          {devMode && (
            <div className="dev-fields">
              <label className="field-label">
                Workspace Folder
                <input
                  className="input mono"
                  value={workspace}
                  onChange={(e) => setWorkspace(e.target.value)}
                />
              </label>
              <label className="field-label">
                Verification Command
                <input
                  className="input mono"
                  value={testCmd}
                  onChange={(e) => setTestCmd(e.target.value)}
                />
              </label>
              <label className="field-label">
                AI Model
                <select
                  className="select"
                  value={model}
                  onChange={(e) => setModel(e.target.value)}
                >
                  <option value="openai/gpt-oss-120b">Groq · openai/gpt-oss-120b</option>
                  <option value="gemini-3-flash-preview">Gemini · gemini-3-flash-preview</option>
                </select>
              </label>
              <label className="field-label">
                X-API-Key (optional)
                <input
                  className="input mono"
                  type="password"
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  placeholder="Optional"
                />
              </label>
            </div>
          )}

          <div className="action-row">
            <button type="button" className="btn btn-secondary" onClick={onVerify} disabled={busy}>
              <Play size={15} />
              {busy ? 'Checking...' : '1. Scan for Bugs (Free)'}
            </button>
            <button type="button" className="btn btn-primary" onClick={onFix} disabled={busy}>
              <Wrench size={15} />
              {busy ? 'Running Safety Loop...' : '2. Auto-Fix & Prove It Works'}
            </button>
          </div>

          {error && <div className="error-alert">{error}</div>}
        </div>
      </div>

      <div className="code-card hero-stagger">
        <div className="code-header">
          <span>sample_workspace / buggy_math.py</span>
          <span className={`test-pill ${isFixed ? 'pass' : 'fail'}`}>
            {isFixed ? (
              <>
                <CheckCircle2 size={13} /> sum_inclusive(5) == 15 · PASS
              </>
            ) : (
              <>
                <ShieldAlert size={13} /> sum_inclusive(5) == 10 (Expected 15)
              </>
            )}
          </span>
        </div>

        <Highlight
          theme={theme === 'light' ? themes.github : themes.vsDark}
          code={codeToShow}
          language="python"
        >
          {({ tokens, getLineProps, getTokenProps }) => (
            <pre className="code-pre">
              {tokens.map((line, i) => {
                const isTarget = i === 3
                const cls = isTarget ? (isFixed ? 'highlight-fix' : 'highlight-bug') : ''
                return (
                  <div key={i} {...getLineProps({ line })} className={`code-line ${cls}`}>
                    <span className="line-no">{i + 1}</span>
                    <span>
                      {line.map((token, key) => (
                        <span key={key} {...getTokenProps({ token })} />
                      ))}
                    </span>
                  </div>
                )
              })}
            </pre>
          )}
        </Highlight>

        <div className="code-footer">
          <span>
            {isFixed
              ? 'Verified by automated pytest run. Safe to ship.'
              : 'Live preview: Line 4 has an off-by-one bug caught by tests.'}
          </span>
          <span className="mono">{isFixed ? '100% Verified' : 'Needs Repair'}</span>
        </div>
      </div>
    </section>
  )
}
