import { useRef } from 'react'
import { useGSAP } from '@gsap/react'
import gsap from 'gsap'

const RADIUS = 38
const CIRCUMFERENCE = 2 * Math.PI * RADIUS

export default function DiffAndTrustPanel({ activeResult, devMode }) {
  const panelRef = useRef(null)
  const score = activeResult?.eval_score ?? (activeResult?.passed ? 1.0 : 0.0)
  const pct = activeResult ? Math.round(score * 100) : 0
  const strokeColor = activeResult?.passed ? '#10b981' : '#f59e0b'

  useGSAP(
    () => {
      if (!activeResult) return
      const targetOffset = CIRCUMFERENCE * (1 - score)
      gsap.fromTo(
        '.gauge-progress',
        { strokeDashoffset: CIRCUMFERENCE },
        { strokeDashoffset: targetOffset, duration: 0.75, ease: 'power2.out' }
      )
    },
    { scope: panelRef, dependencies: [activeResult] }
  )

  return (
    <section className="panel" ref={panelRef}>
      <div className="section-header">
        <div>
          <h2 className="section-title">Verification &amp; Trust Report</h2>
          <p className="section-sub">
            Independent proof that the AI did not hallucinate or leave broken code behind.
          </p>
        </div>
      </div>

      {!activeResult ? (
        <div className="empty-note">
          Run <strong>Scan for Bugs</strong> or <strong>Auto-Fix &amp; Prove It Works</strong> above
          to see the live trust score and verification report.
        </div>
      ) : (
        <>
          <div className="trust-layout">
            <div className="gauge-wrap">
              <svg width="96" height="96" viewBox="0 0 96 96">
                <circle
                  cx="48"
                  cy="48"
                  r={RADIUS}
                  fill="none"
                  stroke="var(--border)"
                  strokeWidth="7"
                />
                <circle
                  className="gauge-progress"
                  cx="48"
                  cy="48"
                  r={RADIUS}
                  fill="none"
                  stroke={strokeColor}
                  strokeWidth="7"
                  strokeLinecap="round"
                  strokeDasharray={CIRCUMFERENCE}
                  strokeDashoffset={CIRCUMFERENCE}
                  transform="rotate(-90 48 48)"
                />
              </svg>
              <div className="gauge-center">
                <span className="gauge-pct">{pct}%</span>
                <span className="gauge-lbl">Trust</span>
              </div>
            </div>

            <div style={{ flex: 1, minWidth: 200 }}>
              <div style={{ marginBottom: 8, fontWeight: 600 }}>
                {activeResult.passed
                  ? 'All automated checks passed'
                  : activeResult.rolled_back
                    ? 'Could not verify fix — safely rolled back'
                    : 'Bug detected by automated tests'}
              </div>
              <div className="summary-card">
                {activeResult.patch_summary ||
                  'Deterministic scan completed. Click "Auto-Fix & Prove It Works" to repair.'}
              </div>
            </div>
          </div>

          {devMode && (
            <div>
              <div className="mono" style={{ color: '#a1a1aa', marginTop: 10 }}>
                {activeResult.signature_id && `sig:${activeResult.signature_id}  `}
                {activeResult.trace_id && `trace:${activeResult.trace_id}`}
              </div>
              <pre className="terminal">
                {activeResult.verification_output || activeResult.output || '(no output)'}
              </pre>
            </div>
          )}
        </>
      )}
    </section>
  )
}
