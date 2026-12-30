import { useRef } from 'react'
import { useGSAP } from '@gsap/react'
import gsap from 'gsap'
import { Check, Cpu, Database, RotateCcw, ShieldCheck } from 'lucide-react'

const STAGES = [
  {
    id: 'memory',
    title: '1. Memory Lookup',
    desc: 'Checks if this exact error happened before (0 AI cost).',
    Icon: Database,
  },
  {
    id: 'patch',
    title: '2. AI Surgical Edit',
    desc: 'Edits only the broken line instead of rewriting files.',
    Icon: Cpu,
  },
  {
    id: 'verify',
    title: '3. Automated Test',
    desc: 'Runs real compiler/test checks to prove the fix works.',
    Icon: Check,
  },
  {
    id: 'gate',
    title: '4. Judge or Roll Back',
    desc: 'Grades trustworthiness—or safely undoes failed edits.',
    Icon: ShieldCheck,
  },
]

export default function PipelineVisualizer({ busy, activeResult }) {
  const trackRef = useRef(null)

  useGSAP(
    () => {
      if (busy) {
        gsap.fromTo(
          '.pipeline-beam',
          { scaleX: 0 },
          { scaleX: 1, duration: 0.7, stagger: 0.25, repeat: -1, ease: 'power1.inOut' }
        )
      } else if (activeResult?.mode === 'fix') {
        gsap.killTweensOf('.pipeline-beam')
        gsap.to('.pipeline-beam', {
          scaleX: 1,
          duration: 0.45,
          stagger: 0.1,
          ease: 'power2.out',
        })
      } else {
        gsap.killTweensOf('.pipeline-beam')
        gsap.set('.pipeline-beam', { scaleX: 0 })
      }
    },
    { scope: trackRef, dependencies: [busy, activeResult] }
  )

  const getNodeState = (idx) => {
    if (busy) return idx === 1 ? 'active' : idx === 0 ? 'done' : ''
    if (!activeResult) return ''
    if (activeResult.mode === 'verify') {
      if (idx === 0) return 'done'
      if (idx === 2) return activeResult.passed ? 'done' : 'failed'
      return ''
    }
    if (activeResult.passed) return 'done'
    if (activeResult.rolled_back && idx === 3) return 'active'
    return idx <= 2 ? 'failed' : ''
  }

  return (
    <section className="pipeline-section" ref={trackRef}>
      <div className="section-header">
        <div>
          <h2 className="section-title">How the Safety Loop Protects Your Code</h2>
          <p className="section-sub">
            Every AI edit passes through deterministic checks—if it fails, changes are undone.
          </p>
        </div>
        {activeResult?.rolled_back && (
          <span className="status-chip">
            <RotateCcw size={13} /> Atomic Rollback Triggered
          </span>
        )}
      </div>

      <div className="pipeline-track">
        {STAGES.map((stage, idx) => {
          const Icon = stage.Icon
          const stateClass = getNodeState(idx)
          return (
            <div key={stage.id} style={{ display: 'contents' }}>
              <div className={`pipe-node ${stateClass}`}>
                <div className="pipe-top">
                  <span>STEP 0{idx + 1}</span>
                  <Icon size={14} />
                </div>
                <h4>{stage.title}</h4>
                <p>{stage.desc}</p>
              </div>
              {idx < STAGES.length - 1 && (
                <div className="pipeline-connector">
                  <div className="pipeline-beam" />
                </div>
              )}
            </div>
          )
        })}
      </div>
    </section>
  )
}
