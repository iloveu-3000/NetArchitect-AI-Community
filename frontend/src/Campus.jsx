import Topology from './Topology.jsx'
import { useState } from 'react'

export function SiteFabric({ doc, s, edit }) {
  const f = { mode: 'branch', medium: 'OM3', longest_m: 90, ...s.fabric }
  const set = (k, v) =>
    edit(() => {
      s.fabric = { ...f, [k]: v }
      if (s.fabric.mode !== 'branch') doc.edge_pair = true
    })
  return (
    <>
      <div className="efields">
        <label>
          Switching architecture
          <select value={f.mode} onChange={(e) => set('mode', e.target.value)}>
            <option value="branch">Branch · access chain</option>
            <option value="collapsed">Two tiers · collapsed core</option>
            <option value="campus">Three tiers · core and distribution</option>
          </select>
        </label>
        {f.mode !== 'branch' && (
          <>
            <label>
              10G backbone fibre
              <select value={f.medium} onChange={(e) => set('medium', e.target.value)}>
                <option>OM3</option>
                <option>OS2</option>
              </select>
            </label>
            <label>
              Longest 10G run · m
              <input type="number" value={f.longest_m} onChange={(e) => set('longest_m', +e.target.value)} />
            </label>
          </>
        )}
      </div>
      {f.mode !== 'branch' && (
        <p>
          Paired edge routers are enabled for every site. Each access switch has two independent 1G trunks.
          Confirm the equipment and unit prices below.
        </p>
      )}
    </>
  )
}

export function Catalogue({ cfg, doc, edit, Grid }) {
  const p = { ...cfg.equipment, ...doc.equipment },
    [filter, search] = useState('')
  const set = (k, v) => edit(() => (doc.equipment = { ...p, [k]: v }))
  const options = Object.values(cfg.models)
  const records = [...options]
  for (const profile of Object.values(cfg.profiles))
    for (const part of profile.parts)
      if (!records.some((m) => m.model === part.sku))
        records.push({
          model: part.sku,
          role: 'access',
          vendor: profile.vendor,
          source: profile.source,
          summary: part.ports + ' ports · ' + part.poe + ' W PoE · ' + profile.uplink,
        })
  const campus = doc.sites.some((s) => s.fabric?.mode === 'campus'),
    core = campus || doc.sites.some((s) => s.fabric?.mode === 'collapsed')
  return (
    <>
      <div className="efields">
        {[
          ['edge', 'Edge router'],
          ['ap', 'Access point'],
          ['firewall', 'Perimeter firewall'],
          ...(core ? [['core', 'Core switch']] : []),
          ...(campus ? [['distribution', 'Distribution switch']] : []),
        ].map(([k, label]) => {
          const role = ['core', 'distribution'].includes(k) ? 'backbone' : k
          return (
            <label key={k}>
              {label}
              <select value={p[k]} onChange={(e) => set(k, e.target.value)}>
                {role !== 'backbone' && (
                  <option value="">{k === 'firewall' ? 'No allowance' : 'Capacity profile'}</option>
                )}
                {options
                  .filter((m) => m.role === role)
                  .map((m) => (
                    <option key={m.model} value={m.model}>
                      {m.vendor} · {m.model}
                    </option>
                  ))}
              </select>
              {p[k] && (
                <a href={cfg.models[p[k]].source} target="_blank" rel="noreferrer">
                  {cfg.models[p[k]].summary} ↗
                </a>
              )}
            </label>
          )
        })}
      </div>
      <div className="efields">
        {[
          ['core_price', 'Core', core],
          ['distribution_price', 'Distribution', campus],
          ['firewall_price', 'Firewall', p.firewall],
          ['optic_price', '10G optic', core],
        ]
          .filter((row) => row[2])
          .map(([k, label]) => (
            <label key={k}>
              {label} · SGD per unit
              <input type="number" step=".01" value={p[k]} onChange={(e) => set(k, +e.target.value)} />
            </label>
          ))}
      </div>
      <p>
        Confirm the router and AP prices in Supplier quote after choosing a model. Check licenses,
        availability, mounting and firmware with the vendor. Firewall sizing is a procurement allowance.
      </p>
      <details>
        <summary>Hardware catalogue · {records.length} models</summary>
        <label>
          Find hardware
          <input
            type="search"
            placeholder="Vendor, model or role"
            value={filter}
            onChange={(e) => search(e.target.value)}
          />
        </label>
        <Grid
          cols={['Role', 'Vendor', 'Model', 'Published or modeled limits']}
          rows={records
            .filter((m) =>
              [m.model, m.vendor, m.role, m.summary].join(' ').toLowerCase().includes(filter.toLowerCase()),
            )
            .map((m) => [
              m.role,
              m.vendor,
              <a href={m.source} target="_blank" rel="noreferrer">
                {m.model} ↗
              </a>,
              m.summary,
            ])}
        />
        <p>
          Reference devices are listed for research only. Published throughput depends on the vendor test
          profile.
        </p>
      </details>
    </>
  )
}

export function Connections({ site, Grid }) {
  const graph = site.fabric
  if (!graph) return <p>Recalculate this historical revision to see the link schedule.</p>
  return (
    <>
      <Topology site={site} />
      <h3>LAN link schedule</h3>
      <p>
        Access uplinks carry all planned VLANs. Verify port names and optics with the vendor. Redundant switch
        paths require a working spanning tree. R denotes a gateway, C the core and D distribution.
      </p>
      <Grid
        cols={['Link', 'Device A', 'Port', 'Device B', 'Port', 'Media', 'Bundle']}
        rows={graph.links.map((e) => [e.id, e.a, e.left, e.b, e.right, e.media, e.bundle || 'Independent'])}
      />
      <h3>Failure analysis</h3>
      <p>
        These are possible physical paths after convergence. A failed access switch disconnects its own
        clients. This analysis does not verify switching or routing protocol state.
      </p>
      <Grid
        cols={['Scenario', 'Component', 'Lost access switches', 'Split LAN', 'Possible paths']}
        rows={graph.cases.map((c) => [
          c.kind,
          c.key,
          c.unreachable.join(', ') || 'None',
          c.split ? 'Yes' : 'No',
          Object.values(c.paths)
            .filter((path) => path.length)
            .map((path) => path.join(' → '))
            .join(' / ') || '—',
        ])}
      />
    </>
  )
}
