import { RotateCw } from 'lucide-react'

export default function ReplayVault({ clusters, runs, busy, devMode, onReplay }) {
  return (
    <section className="panel">
      <div className="section-header">
        <div>
          <h2 className="section-title">Memory &amp; Replay Vault</h2>
          <p className="section-sub">
            Past fixes are remembered by error fingerprint and can be re-verified anytime.
          </p>
        </div>
      </div>

      {runs.length === 0 ? (
        <div className="empty-note">
          No repair runs recorded yet. Run an auto-fix to populate the replay vault.
        </div>
      ) : (
        <table className="data-table">
          <thead>
            <tr>
              <th>Run</th>
              <th>Outcome</th>
              <th>Trust</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {runs.map((r) => (
              <tr key={r.run_id}>
                <td className="mono">{r.run_id}</td>
                <td>
                  <span
                    className="mono"
                    style={{ color: r.status === 'passed' ? '#10b981' : '#f59e0b' }}
                  >
                    {r.status === 'passed' ? 'Verified' : 'Rolled Back'}
                  </span>
                </td>
                <td className="mono">
                  {r.eval_score != null ? `${Math.round(r.eval_score * 100)}%` : '—'}
                </td>
                <td>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => onReplay(r.run_id)}
                    disabled={busy}
                  >
                    <RotateCw size={12} /> Re-verify
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {devMode && clusters.length > 0 && (
        <div style={{ marginTop: 18 }}>
          <h3 className="section-title" style={{ fontSize: '0.86rem', marginBottom: 8 }}>
            Failure-Signature Clusters ({clusters.length})
          </h3>
          <table className="data-table">
            <thead>
              <tr>
                <th>Signature</th>
                <th>Seen</th>
                <th>Pattern</th>
              </tr>
            </thead>
            <tbody>
              {clusters.map((c) => (
                <tr key={c.signature_id}>
                  <td className="mono">{c.signature_id}</td>
                  <td className="mono">{c.occurrences}x</td>
                  <td className="truncate mono">{c.normalized_error}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
