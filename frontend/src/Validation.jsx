import { useState } from 'react'
import { Activity, Download } from 'lucide-react'
import { matchEvidence } from './evidence.js'

function download(value, name) {
  const a = document.createElement('a')
  a.download = name
  a.href = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], { type: 'application/json' }))
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 10000)
}

export default function Validation({ plan, doc, Grid }) {
  const model = plan.simulation
  const [filter, apply] = useState('All'),
    [branch, select] = useState(2),
    [proof, attach] = useState(null),
    [error, warn] = useState('')
  if (!model) return <p>Recalculate this earlier project to see the validation results.</p>
  const blocked = plan.errors.length > 0
  const status = blocked ? 'Design blocked' : 'Model checks complete'
  const rows = model.checks.filter((r) => filter === 'All' || r.status === filter)
  async function load(file) {
    if (!file) return
    attach(null)
    warn('')
    try {
      if (file.size > 32000) throw Error('Choose a router lab JSON report under 32 KB.')
      const report = JSON.parse(await file.text())
      matchEvidence(report, plan, branch)
      attach(report)
    } catch (e) {
      warn(e instanceof SyntaxError ? 'Use a valid lab JSON file.' : e.message)
    }
  }
  return (
    <>
      <h2>
        <Activity />
        Virtual validation
      </h2>
      <p className={blocked ? 'eerror' : ''}>
        <strong>{status}</strong> · {plan.errors.length} blockers · {model.counts.Pass || 0} model checks
        passed · {model.counts.Review || 0} require review
      </p>
      <p>
        All sites · Calculated from your generated drafts, VLAN paths and WAN costs. Review items identify
        assumptions and uncovered services. A model pass cannot confirm packet delivery or site acceptance.
      </p>
      <div className="erow eactions">
        <button
          className="ego"
          onClick={() => download({ ...model, imported_lab: proof }, 'validation.json')}
        >
          <Download />
          Save validation report
        </button>
        <button onClick={() => download(doc, 'project.json')}>Save private project JSON</button>
      </div>
      {!blocked && (
        <details>
          <summary>Test VLAN tags on a virtual trunk · any office</summary>
          <p>
            With Docker and the Python dependencies installed, save your private project one folder above the
            source. Run these commands from the source folder. Replace site 1 with the office number you want
            to test.
          </p>
          <pre style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>
            {
              'docker build -t na-community-bird:local labs\npython -m labs.vlan --project ../project.json --site 1 --report ../vlan-1.json'
            }
          </pre>
          <p>
            Open the separate JSON report to review each tagged gateway probe and one gateway outage and
            recovery. This Linux test does not run switch firmware or a DHCP server.
          </p>
        </details>
      )}
      {model.lab_branches.length > 0 && !blocked ? (
        <details open>
          <summary>Optional packet test · BIRD or FRRouting</summary>
          <p>
            Use your own local installation with Docker. Save project.json privately, build the lab image once
            and run the command below from the source folder. Adjust both file paths. Each test covers one hub
            and branch.
          </p>
          <label>
            Test branch
            <select
              value={branch}
              onChange={(e) => {
                select(Number(e.target.value))
                attach(null)
                warn('')
              }}
            >
              {model.lab_branches.map((id) => (
                <option key={id} value={id}>
                  S{id} · {plan.sites[id - 1].name}
                </option>
              ))}
            </select>
          </label>
          <pre style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>
            {'docker build -t na-community-bird:local labs\npython -m labs.failover --project ../project.json --branch ' +
              branch +
              ' --report ../lab-' +
              branch +
              '.json'}
          </pre>
          <label>
            Import router lab report
            <input
              type="file"
              accept=".json"
              onChange={(e) => {
                load(e.target.files[0])
                e.target.value = ''
              }}
            />
          </label>
          {error && (
            <p role="alert" className="eerror">
              {error}
            </p>
          )}
          {proof ? (
            <p>
              <b>{proof.engine} report matched</b> · S1 to S{branch} · {proof.checks.length} recorded passes.{' '}
              {proof.engine === 'BIRD'
                ? 'IPv4 and IPv6 failover.'
                : 'IPv4 failover and IPv6 peer checks only.'}{' '}
              The source of uploaded evidence must be verified independently.
            </p>
          ) : (
            <p>Packet evidence pending. Field evidence pending.</p>
          )}
        </details>
      ) : (
        <p>
          WAN packet lab requires paired routers, two or more sites, IPv6 and no blockers. Field evidence
          pending.
        </p>
      )}
      <div className="erow enav">
        {['All', 'Review', 'Blocked', 'Pass'].map((k) => (
          <button key={k} className={k === filter ? 'eon' : ''} onClick={() => apply(k)}>
            {k} ({k === 'All' ? model.checks.length : model.counts[k] || 0})
          </button>
        ))}
      </div>
      {rows.length ? (
        <Grid
          cols={['Scope', 'Model check', 'Result', 'Evidence']}
          rows={rows.map((r) => [r.scope, r.test, r.status, r.detail])}
        />
      ) : (
        <p>No model checks in this category.</p>
      )}
    </>
  )
}
