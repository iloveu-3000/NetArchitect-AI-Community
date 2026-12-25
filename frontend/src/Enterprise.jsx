import { useEffect, useState, useRef } from 'react'
import {
  Moon,
  Sun,
  Search,
  ArrowRight,
  Check,
  CircleUserRound,
  Download,
  FileText,
  FolderOpen,
  GitBranch,
  Layers,
  MapPin,
  Network,
  Plus,
  Save,
  ShieldCheck,
  Sparkles,
  Trash2,
  Wifi,
  X,
} from 'lucide-react'
import { isUnsaved, reviewActions } from './draft.js'
import './enterprise.css'
import Starter from './Starter.jsx'
import './workspace.css'
import Validation from './Validation.jsx'
import Compare from './Compare.jsx'
import { Catalogue, Connections, SiteFabric } from './Campus.jsx'
import { Supply, SiteSettings, Floor, Rack, Advice, Discussion } from './Studio.jsx'

// The optional locked workspace has one in-memory session shared by the designer controls.
let session = null

const money = (n) => 'S$' + Number(n).toLocaleString('en-SG', { maximumFractionDigits: 2 })
const device = () => ({ name: '', kind: 'wired', count: 1, watts: 0 })
const group = () => ({ name: '', items: [device()], isolated: false })
const office = () => ({ name: '', growth: 25, mbps: 300, departments: [group()] })
const base = { name: '', customer: '', block: '', brief: '', sites: [office()], budget: 0, backup: false }
const tabs = ['Brief', 'Requirements', 'Design', 'Review & export']
const icons = [FileText, Layers, Network, ShieldCheck]
const sum = (s) => s.departments.flatMap((d) => d.items).reduce((v, i) => v + i.count, 0)
const pathOf = (r) => '/projects/' + r.project_id + '/' + r.number

async function request(path, body, user) {
  if (!user && session) user = session
  const response = await fetch('/api' + path, {
    method: body ? 'POST' : 'GET',
    headers: {
      ...(body ? { 'Content-Type': 'application/json' } : {}),
      ...(user ? { Authorization: 'Bearer ' + user.token } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  })
  const result = await response.json().catch(() => null)
  if (!response.ok || !result)
    throw Error(result?.detail || 'The local service did not respond. Reopen the launcher.')
  return result
}
function Input({ label, value, set, num = false, placeholder = '', ...rest }) {
  return (
    <label>
      {label}
      <input
        type={num ? 'number' : 'text'}
        value={value ?? ''}
        placeholder={placeholder}
        onChange={(e) => set(num ? Number(e.target.value) : e.target.value)}
        {...rest}
      />
    </label>
  )
}
function Tick({ on, set, children }) {
  return (
    <label className="etick">
      <input type="checkbox" checked={!!on} onChange={(e) => set(e.target.checked)} />
      {children}
    </label>
  )
}
function Grid({ cols, rows }) {
  return (
    <div className="etable">
      <table>
        <thead>
          <tr>
            {cols.map((c) => (
              <th key={c}>{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((c, j) => (
                <td key={j}>{c ?? '—'}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
function Intro({ cfg, text, setText, run, empty, canLive, busy, loadCsv, importFile, start, sample }) {
  const [consent, allow] = useState(false)
  return (
    <>
      <div className="etitle">
        <span>OFFICE NETWORK PLANNER</span>
        <h1>Plan a new office network</h1>
        <p>
          Start from a customer brief or equipment list. Review the assumptions before allocating addresses
          and sizing hardware.
        </p>
      </div>
      <Starter start={start} sample={sample} />
      <div className="estart">
        <article>
          <div className="erow">
            <h2>
              <FileText /> Company brief
            </h2>
            <button className="elink" onClick={() => setText(cfg.example)}>
              Load example
            </button>
            <button className="elink" onClick={() => setText('')}>
              Clear
            </button>
          </div>
          <textarea
            aria-label="Company brief"
            className="ebrief"
            value={text}
            maxLength={2500}
            placeholder="Brightline needs a network. Use 10.50.0.0/16 and 20% growth. At HQ, Sales needs 30 wired PCs and 2 printers."
            onChange={(e) => {
              allow(false)
              setText(e.target.value)
            }}
          />
          <div className="erow emuted">
            <span>{text.length} / 2,500</span>
            <span>Leave out passwords and private keys</span>
          </div>
          <div className="erow eactions">
            <button className="ego" disabled={busy || text.trim().length < 3} onClick={() => run(false)}>
              <Sparkles />
              Read brief locally
              <ArrowRight />
            </button>
            <button onClick={empty}>Enter manually</button>
          </div>
          <details>
            <summary>Optional Gemini extraction</summary>
            {canLive ? (
              <>
                <Tick on={consent} set={allow}>
                  Send only this brief to Gemini once. Charges may apply.
                </Tick>
                <button
                  disabled={!consent || busy || !text.trim()}
                  onClick={() => {
                    allow(false)
                    run(true)
                  }}
                >
                  Send to Gemini
                </button>
              </>
            ) : (
              <p>
                Local rules work offline. For Gemini, enable it on the server and sign in as an engineer. See
                the optional AI section in the README.
              </p>
            )}
          </details>
        </article>
        <aside className="eclass">
          <small>
            <FolderOpen /> STRUCTURED INPUT
          </small>
          <h2>Import a device inventory</h2>
          <p>
            Use one CSV row per device group. Keep the hub office first. Check device counts and isolation
            rules before calculating.
          </p>
          <div className="intake-actions">
            <label className="upload">
              Choose inventory CSV
              <input
                type="file"
                aria-label="Choose inventory CSV"
                accept=".csv"
                onChange={(e) => {
                  loadCsv(e.target.files[0])
                  e.target.value = ''
                }}
              />
            </label>
            <a download="office-inventory.csv" href="/inventory.csv">
              <Download size={16} />
              Example CSV
            </a>
          </div>
          <details>
            <summary>Open a saved design</summary>
            <label>
              Choose project.json from the engineering ZIP
              <input
                type="file"
                accept=".json"
                onChange={(e) => {
                  importFile(e.target.files[0])
                  e.target.value = ''
                }}
              />
            </label>
          </details>
          <p className="intake-note">
            Your project stays on this installation. Optional cloud requests require separate consent.
          </p>
        </aside>
      </div>
      <div className="esteps">
        {['Read the brief', 'Verify the inventory', 'Calculate the design', 'Export or request review'].map(
          (t, i) => (
            <div key={t}>
              <b>0{i + 1}</b>
              {t}
            </div>
          ),
        )}
      </div>
    </>
  )
}
function Inputs({ doc, edit, info, cfg, calculate, busy, task, user }) {
  const field = (obj, key, label, num = false, placeholder = '') => (
    <Input
      label={label}
      num={num}
      value={obj[key]}
      placeholder={placeholder}
      set={(v) => edit(() => (obj[key] = v))}
    />
  )
  const remove = (arr, n, label) => (
    <button aria-label={'Remove ' + label} className="eremove" onClick={() => edit(() => arr.splice(n, 1))}>
      <Trash2 />
    </button>
  )
  const [index, select] = useState(0)
  const ix = Math.min(index, doc.sites.length - 1),
    s = doc.sites[ix]
  return (
    <>
      <div className="etitle">
        <span>STEP 02 &nbsp; / &nbsp; {info?.mode || 'PROJECT INPUTS'}</span>
        <h1>Check the requirements</h1>
        <p>Read the evidence, correct any assumptions and choose the first site as the WAN hub.</p>
      </div>
      {!!info?.unread?.length && (
        <div className="eerror" role="alert">
          <b>Not counted from the brief</b>
          <ul>
            {info.unread.map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
          Add each device group below, or reword the brief and read it again.
        </div>
      )}
      {info && (
        <article className="enote">
          <h3>Confirm with the customer</h3>
          {info.questions.map((n) => (
            <p key={n}>{n}</p>
          ))}
          <details>
            <summary>Source evidence · {info.facts.length} device groups</summary>
            <p className="esource">{doc.brief}</p>
            <Grid
              cols={['Site', 'Department', 'Count', 'Device', 'Source wording']}
              rows={info.facts.map((i) => [i.site, i.department, i.count, i.device, i.evidence])}
            />
          </details>
        </article>
      )}
      <article>
        <h2>
          <FolderOpen />
          Project details
        </h2>
        <div className="efields">
          {field(doc, 'customer', 'Company')}
          {field(doc, 'name', 'Project name')}
          {field(doc, 'block', 'Private IPv4 block', false, '10.42.0.0/16')}
          {field(doc, 'budget', 'Budget in SGD · 0 if unknown', true)}
        </div>
        <div className="efields">
          <Input
            label="Occupied subnets · separate with spaces"
            value={(doc.reserved || []).join(' ')}
            set={(v) => edit(() => (doc.reserved = v.split(/[,\s]/)))}
          />
          <Input
            label="DNS servers · separate with spaces"
            placeholder="10.42.0.53"
            value={(doc.dns || []).join(' ')}
            set={(v) => edit(() => (doc.dns = v.split(/[,\s]/)))}
          />
          <Input
            label="External DHCP pair · optional"
            placeholder="10.42.255.10 10.42.255.11"
            value={(doc.dhcp_servers || []).join(' ')}
            set={(v) => edit(() => (doc.dhcp_servers = v.split(/[,\s]/)))}
          />
          <Input
            label="IPv6 parent · optional /32 to /56"
            placeholder="fd42:ace:5100::/48"
            value={doc.ipv6 || ''}
            set={(v) => edit(() => (doc.ipv6 = v.trim()))}
          />
          <Input
            label="Occupied IPv6 prefixes"
            value={(doc.reserved6 || []).join(' ')}
            set={(v) => edit(() => (doc.reserved6 = v.split(/[,\s]/)))}
          />
        </div>
        <div className="efields">
          <Tick on={doc.edge_pair} set={(v) => edit(() => (doc.edge_pair = v))}>
            Pair edge routers at every site
          </Tick>
          {!doc.edge_pair ? (
            <Tick on={doc.backup} set={(v) => edit(() => (doc.backup = v))}>
              Plan a second WAN path for each branch
            </Tick>
          ) : (
            <p>
              Two routers per site, one virtual gateway per VLAN and separate WAN paths for branches.{' '}
              {doc.dhcp_servers?.filter(Boolean).length ? 'Both routers relay DHCP.' : 'DHCP remains on R1.'}
            </p>
          )}
        </div>
      </article>
      <article>
        <div className="erow">
          <h2>
            <MapPin />
            Offices
          </h2>
          <button
            onClick={() => {
              select(doc.sites.length)
              edit(() => doc.sites.push(office()))
            }}
          >
            <Plus />
            Add site
          </button>
        </div>
        <div className="erow enav">
          {doc.sites.map((a, i) => (
            <button className={ix === i ? 'eon' : ''} key={i} onClick={() => select(i)}>
              {a.name || 'New site'} · {sum(a)}
            </button>
          ))}
        </div>
        {s && (
          <>
            <div className="efields">
              {field(s, 'name', ix ? 'Site' : 'Hub site')}
              {field(s, 'growth', 'Growth %', true)}
              {field(s, 'mbps', 'WAN Mbps', true)}
              {field(s, 'block', 'Site block · optional', false, 'Automatic')}
            </div>
            <SiteFabric {...{ s, edit, doc }} />
            <Input
              label="Unavailable VLANs at this site · separate with spaces"
              placeholder="10 20 99"
              value={(s.avoid_vlans || []).join(' ')}
              set={(v) => edit(() => (s.avoid_vlans = v.split(/[,\s]/)))}
            />
            <details>
              <summary>Floor area, wireless and rack settings</summary>
              <p>
                Use one rectangle per site. Leave dimensions empty for client counts only. Set the area
                assumption from a survey.
              </p>
              <div className="efields">
                {field(s, 'length', 'Length in m', true)}
                {field(s, 'width', 'Width in m', true)}
                {field(s, 'area_per_ap', 'm² per AP', true, '100')}
                {field(s, 'min_aps', 'Minimum APs', true, '0')}
              </div>
              <SiteSettings office={s} edit={edit} />
              {s.positions && (
                <button onClick={() => edit(() => (s.positions = null))}>Clear manual positions</button>
              )}
            </details>
            {s.departments.map((d, j) => (
              <div key={j} className="edep">
                <div className="erow">
                  {field(d, 'name', 'Department')}
                  <Input
                    label="VLAN"
                    placeholder="Auto"
                    value={d.vlan}
                    num
                    set={(v) => edit(() => (d.vlan = v || null))}
                  />
                  <Tick on={d.isolated} set={(v) => edit(() => (d.isolated = v))}>
                    Block outbound access to company space
                  </Tick>
                  {remove(s.departments, j, 'department')}
                </div>
                {d.items.map((it, k) => (
                  <div className="eitem" key={k}>
                    {field(it, 'name', 'Device group')}
                    <label>
                      Connection
                      <select
                        value={it.kind}
                        onChange={(e) =>
                          edit(() => {
                            it.kind = e.target.value
                            it.watts = { phone: 7, powered: 15 }[it.kind] || 0
                          })
                        }
                      >
                        {['wired', 'wireless', 'phone', 'printer', 'powered'].map((t) => (
                          <option key={t} value={t}>
                            {t === 'powered' ? 'Other PoE' : t}
                          </option>
                        ))}
                      </select>
                    </label>
                    {field(it, 'count', 'Count', true)}
                    {it.watts || ['phone', 'powered'].includes(it.kind) ? (
                      field(it, 'watts', 'W each', true)
                    ) : (
                      <span />
                    )}
                    {remove(d.items, k, 'device group')}
                  </div>
                ))}
                <button className="elink" onClick={() => edit(() => d.items.push(device()))}>
                  <Plus />
                  Device group
                </button>
              </div>
            ))}
            <div className="erow">
              <button onClick={() => edit(() => s.departments.push(group()))}>
                <Plus />
                Department
              </button>
              <button onClick={() => edit(() => doc.sites.splice(ix, 1))}>Remove this site</button>
            </div>
          </>
        )}
      </article>
      <article>
        <h2>Equipment and pricing</h2>
        <Catalogue {...{ doc, cfg, edit, Grid }} />
        <Supply {...{ doc, cfg, edit, task, request, user }} />
      </article>
      <article className="erow">
        <Tick on={doc.acknowledged} set={(v) => edit(() => (doc.acknowledged = v), true)}>
          I checked all sites, devices and assumptions.
        </Tick>
        <button className="ego" disabled={!doc.acknowledged || busy} onClick={calculate}>
          Calculate design <ArrowRight />
        </button>
      </article>
    </>
  )
}
function Diagram({ plan, selected, choose }) {
  const [positions, set] = useState({}),
    [drag, move] = useState(null),
    [zoom, scale] = useState(1)
  const nodes = plan.sites.map(
    (s, i) =>
      positions[i] || [i ? 480 : 50, i ? 28 + 125 * (i - 1) : 28 + 62.5 * Math.max(0, plan.sites.length - 2)],
  )
  const height = Math.max(160, 125 * (nodes.length - 1) + 35)
  function pointer(e) {
    const svg = e.currentTarget.ownerSVGElement || e.currentTarget
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse())
    return [p.x, p.y]
  }
  return (
    <>
      <div className="erow">
        <h2>
          <GitBranch />
          {plan.architecture}
        </h2>
        <button onClick={() => scale(Math.max(0.8, zoom - 0.2))}>−</button>
        <button
          onClick={() => {
            set({})
            scale(1)
          }}
        >
          Reset
        </button>
        <button onClick={() => scale(Math.min(2, zoom + 0.2))}>+</button>
      </div>
      <div className="emap">
        <svg
          width={740 * zoom}
          height={height * zoom}
          viewBox={`0 0 740 ${height}`}
          onPointerMove={(e) => {
            if (!drag) return
            const [x, y] = pointer(e)
            set({
              ...positions,
              [drag.i]: [
                Math.min(520, Math.max(6, x - drag.dx)),
                Math.min(height - 92, Math.max(5, y - drag.dy)),
              ],
            })
          }}
          onPointerCancel={() => move(null)}
          onPointerUp={() => move(null)}
        >
          {plan.links.map((link) => {
            const [[a, b], [x, y]] = [nodes[0], nodes[link.spoke - 1]],
              extra = link.cost === 10 ? -11 : 11
            return (
              <path
                key={link.id}
                d={`M${a + 105} ${b + 42 + extra} L${x + 105} ${y + 42 + extra}`}
                stroke={extra > 0 ? '#b88535' : '#129487'}
                strokeDasharray={extra > 0 ? '7 4' : ''}
                strokeWidth="3"
              />
            )
          })}
          {plan.sites.map((s, i) => (
            <g
              key={i}
              transform={`translate(${nodes[i].join(' ')})`}
              onPointerDown={(e) => {
                const [x, y] = pointer(e)
                e.currentTarget.setPointerCapture(e.pointerId)
                move({ i, dx: x - nodes[i][0], dy: y - nodes[i][1] })
                choose(i)
              }}
              style={{ cursor: 'grab', touchAction: 'none' }}
            >
              <rect
                width="210"
                height="84"
                rx="11"
                fill={selected === i ? '#103e43' : 'white'}
                stroke="#61aaa1"
                strokeWidth="1.5"
              />
              <g fill={selected === i ? 'white' : '#184247'}>
                <text x="16" y="25" fontWeight="800">
                  {s.name.slice(0, 22)}
                </text>
                <text x="16" y="46" fontSize="13">
                  {s.block}
                </text>
                <text x="16" y="66" fontSize="12">
                  {i ? 'Branch' : 'Hub'} · {s.hardware.count} SW · {s.hardware.aps} AP
                </text>
              </g>
            </g>
          ))}
        </svg>
      </div>
      <p>
        Drag a site to rearrange this view. Select one to inspect it. Solid lines show preferred links and
        dashed lines show backups.
      </p>
    </>
  )
}
function FieldReview({ doc, record, user }) {
  const [quote, setQuote] = useState(null)
  const [report, show] = useState(null),
    [error, warn] = useState(''),
    [pending, wait] = useState(false)
  const download = (data, name) => {
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }))
    a.download = name
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 10000)
  }
  async function check(file) {
    wait(true)
    warn('')
    show(null)
    try {
      if (file && (!file.size || file.size > 300000)) throw Error('Use a completed JSON file up to 300 KB.')
      if (record && file && quote && (!quote.size || quote.size > 24000))
        throw Error('Choose a supplier CSV under 24 KB.')
      const text = file ? (await file.text()).replace(/^\uFEFF/, '') : ''
      const value =
        record && file
          ? await request(pathOf(record) + '/pilot', { text, quote: quote ? await quote.text() : '' }, user)
          : await request('/field', { project: doc, text })
      if (file) show(value)
      else download(value, 'field-evidence.json')
    } catch (e) {
      warn(e.message)
    } finally {
      wait(false)
    }
  }
  return (
    <>
      <h3>{record ? 'Pilot review · saved revision' : 'Field review · all sites'}</h3>
      {record && (
        <>
          <p>
            Attach a completed supplier request CSV from the engineering ZIP, then select your completed field
            checklist. This checks the latest revision, independent approval, named hardware, stock, expiry
            and budget. Leave the quote empty to see outstanding items.
          </p>
          <label>
            Whole-project supplier CSV
            <input
              disabled={pending}
              type="file"
              accept=".csv"
              onChange={(e) => {
                setQuote(e.target.files[0] || null)
                show(null)
                warn('')
              }}
            />
          </label>
        </>
      )}
      <p>
        Download the checklist for this calculation. Record switch models, firmware, ports, total PoE budgets,
        named equipment counts, test outcomes and customer feedback in the file. Use sanitized references. The
        local planner checks the file without saving it or sending it to an AI service.
      </p>
      <details>
        <summary>How to record wireless readings</summary>
        <p>
          In readings, add one entry per location. Measure the strongest planned AP on the selected band. Use
          metres from the top left of the floor, increasing to the right and down. Include at least three
          distinct locations per wireless site.
        </p>
        <pre>{JSON.stringify([{ site: 1, x: 4, y: 6, strongest_dbm: -61 }], null, 2)}</pre>
      </details>
      <div className="erow">
        <button disabled={pending} onClick={() => check()}>
          Download field checklist
        </button>
        <label>
          Check completed JSON
          <input
            type="file"
            disabled={pending}
            accept=".json"
            onChange={(e) => {
              const f = e.target.files[0]
              if (f) check(f)
              e.target.value = ''
            }}
          />
        </label>
      </div>
      {error && (
        <p role="alert" className="eerror">
          {error}
        </p>
      )}
      {report && (
        <>
          <h3>{report.status}</h3>
          <p>
            {report.access_switches} access switches · {report.hardware_groups} other equipment groups ·{' '}
            {report.tests_passed} of {report.tests_required} field tests marked passed
          </p>
          {report.revision && (
            <p>
              Project {report.project_id} · R{report.revision} ·{' '}
              {report.independently_approved ? 'Independent approval recorded' : 'Approval outstanding'} ·{' '}
              {report.current ? 'Current' : 'Superseded'}
              {report.offer && (
                <>
                  {' '}
                  · First year {money(report.offer.total)} · Quote expires {report.offer.expires}
                </>
              )}
            </p>
          )}
          <p>
            Customer response · {report.customer}. This is a consistency check. The engineer must verify the
            observations and approve changes separately.
          </p>
          {report.issues.map((s, i) => (
            <p key={i}>{s}</p>
          ))}
          {!!report.wireless.length && (
            <Grid
              cols={['Site', 'Samples', 'Below goal', 'Mean error magnitude', 'Measured − predicted']}
              rows={report.wireless.map((w) => [
                w.site,
                w.samples,
                w.below_target,
                w.mean_absolute_error_db + ' dB',
                w.measured_minus_predicted_db + ' dB',
              ])}
            />
          )}
          <button onClick={() => download(report, record ? 'pilot-report.json' : 'field-report.json')}>
            {record ? 'Save pilot report' : 'Save field report'}
          </button>
        </>
      )}
    </>
  )
}
function Inspect({ doc, which, samples }) {
  const [role, choose] = useState(doc.edge_pair ? 'R1' : 'gateway')
  const [os, platform] = useState('ios'),
    [text, update] = useState(''),
    [rows, result] = useState([]),
    [error, warn] = useState('')
  return (
    <>
      <h3>Check a gateway snapshot</h3>
      <p>
        Paste a sanitized interface summary for this site. The comparison checks the listed IPv4 addresses and
        link states. This form has no SSH access.
      </p>
      <label>
        Output format
        <select
          value={os}
          onChange={(e) => {
            platform(e.target.value)
            update('')
            result([])
            warn('')
          }}
        >
          <option value="ios">Cisco IOS · show ip interface brief</option>
          <option value="junos">Junos · show interfaces terse</option>
        </select>
      </label>
      {doc.edge_pair && (
        <label>
          Edge interface to compare
          <select
            value={role}
            onChange={(e) => {
              choose(e.target.value)
              result([])
            }}
          >
            <option>R1</option>
            <option>R2</option>
          </select>
        </label>
      )}
      <textarea
        aria-label="Interface summary"
        value={text}
        onChange={(e) => {
          update(e.target.value)
          result([])
        }}
        maxLength={30000}
      />
      <div className="erow">
        <button
          onClick={() => {
            update(samples[os])
            result([])
            warn('')
          }}
        >
          Load HQ sample
        </button>
        <button
          className="ego"
          disabled={!text}
          onClick={async () => {
            try {
              warn('')
              result(await request('/compare', { project: doc, site: which + 1, os, text, role }))
            } catch (e) {
              warn(e.message)
            }
          }}
        >
          Compare gateways
        </button>
      </div>
      {error && <p className="eerror">{error}</p>}
      {!!rows.length && (
        <Grid
          cols={['LAN', 'Expected IP', 'Interface', 'Result']}
          rows={rows.map((r) => [r.department, r.expected, r.interface || '—', r.verdict])}
        />
      )}
    </>
  )
}
function Coach({ doc, which }) {
  const [question, write] = useState('What if growth reaches 40%?'),
    [answer, reply] = useState(''),
    [pending, wait] = useState(false)
  return (
    <article>
      <h2>
        <Sparkles />
        Ask about {doc.sites[which].name}
      </h2>
      <p>
        Explore growth, subnet size, power, Wi-Fi, cost or backup paths. Local answers use these calculations
        and leave the project unchanged.
      </p>
      <form
        onSubmit={async (e) => {
          e.preventDefault()
          wait(true)
          try {
            reply((await request('/ask', { project: doc, site: which + 1, question })).answer)
          } catch (error) {
            reply(error.message)
          } finally {
            wait(false)
          }
        }}
      >
        <input
          aria-label="Design question"
          disabled={pending}
          value={question}
          onChange={(e) => {
            write(e.target.value)
            reply('')
          }}
        />
        <button className="ego" disabled={pending}>
          Ask locally
        </button>
      </form>
      {answer && <p role="status">{answer}</p>}
    </article>
  )
}
function Design({ doc, plan, place, busy, cfg, user }) {
  const overlays = useRef({})
  const [images, setImages] = useState({})
  function attach(id, url) {
    if (overlays.current[id]) URL.revokeObjectURL(overlays.current[id])
    overlays.current[id] = url
    setImages({ ...overlays.current })
  }
  useEffect(
    () => () =>
      Object.values(overlays.current).forEach((url) => {
        if (url) URL.revokeObjectURL(url)
      }),
    [],
  )
  const [which, choose] = useState(0),
    [tab, tabTo] = useState('Addressing')
  const site = plan.sites[which],
    hw = site.hardware,
    off = doc.sites[which],
    stats = plan.summary
  return (
    <>
      <div className="etitle">
        <span>STEP 03 &nbsp; / &nbsp; ENGINEERING REVIEW</span>
        <h1>{doc.name}</h1>
        <p>
          {doc.customer} · {doc.block} · {doc.quote || 'Sample prices'}
        </p>
      </div>
      <div className="estats">
        {[
          ['Devices today', stats.devices],
          ['After growth', stats.forecast],
          ['Switches', stats.switches],
          ['Access points', stats.aps],
          ['Hardware', money(stats.cost)],
        ].map(([k, v]) => (
          <div key={k}>
            {k}
            <b>{v}</b>
          </div>
        ))}
      </div>
      {plan.errors.map((t) => (
        <p className="eerror" key={t}>
          {t}
        </p>
      ))}
      <article>
        <Diagram
          plan={plan}
          selected={which}
          choose={(i) => {
            choose(i)
          }}
        />
        <div className="erow enav">
          {plan.sites.map((s, i) => (
            <button
              key={i}
              className={which === i ? 'eon' : ''}
              onClick={() => {
                choose(i)
              }}
            >
              {s.name}
            </button>
          ))}
        </div>
        <p>
          {site.architecture} · {off.mbps} Mbps · {site.block}
        </p>
      </article>
      <article>
        <div className="erow enav">
          {[
            'Addressing',
            'Checks',
            'Virtual lab',
            'Equipment',
            'Topology',
            'Compare',
            'WAN & policy',
            'Wi-Fi',
            'Rack & cables',
            'Drafts',
            'Device check',
            'Field review',
          ].map((t) => (
            <button key={t} className={tab === t ? 'eon' : ''} onClick={() => tabTo(t)}>
              {t}
            </button>
          ))}
        </div>
        {tab === 'Field review' && <FieldReview doc={doc} />}
        {tab === 'Compare' && <Compare key={which} {...{ doc, which, Grid, request, money }} />}
        {tab === 'Topology' && <Connections key={which} {...{ site, Grid }} />}
        {tab === 'Device check' && <Inspect key={which} doc={doc} which={which} samples={cfg.samples} />}
        {tab === 'Virtual lab' && <Validation key={plan.simulation?.design} {...{ plan, doc, Grid }} />}
        {tab === 'Checks' && (
          <>
            <h3>
              {plan.errors.length ? 'Design blocked' : 'Design verification'} ·{' '}
              {plan.audit.filter((c) => c.passed).length} of {plan.audit.length} passed
            </h3>
            <p>
              These checks cover the calculated project. Verify forwarding, security rules and wireless
              performance separately.
            </p>
            <Grid
              cols={['Scope', 'Check', 'Status', 'Evidence']}
              rows={plan.audit.map((c) => [c.scope, c.name, c.passed ? 'Pass' : 'Blocked', c.detail])}
            />
            <p>Protected ranges · {plan.protected.join(', ') || 'No occupied ranges supplied'}</p>
          </>
        )}
        {tab === 'Addressing' && (
          <>
            <p>
              Growth is rounded up separately for each device group. The same forecast sizes addresses, switch
              ports and wireless demand.
            </p>
            <Grid
              cols={['Group', 'VLAN', 'Subnet', 'Gateway', 'DHCP range', 'Required', 'Spare']}
              rows={site.allocations.map((a) => [
                a.department,
                a.vlan,
                a.subnet,
                a.first_usable,
                a.dhcp.dhcp_start ? a.dhcp.dhcp_start + ' – ' + a.dhcp.dhcp_end : 'Static',
                a.required_ips,
                a.spare_addresses,
              ])}
            />
            {!!site.relays?.length && (
              <p>
                Relay to {site.relays.join(' and ')}. Configure the listed scopes and DNS on the external
                servers and verify return routes for all VLANs.
              </p>
            )}
            {site.paired && (
              <>
                <h3>IPv4 gateway failover</h3>
                <p>
                  {site.relays?.length ? 'Both routers relay DHCP.' : 'R1 serves leases.'} R1 has priority
                  110. R2 has priority 100. Both use HSRPv2. Test upstream loss and new leases during
                  failover.
                </p>
                <Grid
                  cols={['VLAN', 'Virtual IP', 'R1', 'R2']}
                  rows={site.allocations.map((a) => [a.vlan, a.first_usable, ...a.edges])}
                />
              </>
            )}
            {site.ipv6 && (
              <>
                <h3>IPv6 allocation · {site.ipv6}</h3>
                <Grid
                  cols={['VLAN', 'Prefix', 'R1', 'R2', 'Use']}
                  rows={site.allocations.map((a) => [a.vlan, a.v6.prefix, a.v6.r1, a.v6.r2 || '—', a.v6.use])}
                />
                <p>
                  Address reservations only. Check IPv6 routing, DNS, router advertisements and firewall
                  policy before activation.
                </p>
              </>
            )}
            {site.allocations
              .filter((a) => !a.infra)
              .map((a) => (
                <p key={a.vlan}>
                  <b>{a.department}</b> · {a.current_devices} today + {a.extra_devices} for growth +{' '}
                  {a.gateway_count} gateway IPs = {a.required_ips} addresses. A /{a.prefix} has{' '}
                  {a.usable_addresses} usable.
                </p>
              ))}
          </>
        )}
        {tab === 'Equipment' && (
          <>
            <h3>
              {hw.model} · {hw.uplink} · {hw.ports} of {hw.provisioned} access ports reserved
            </h3>
            <Grid
              cols={['Profile', 'Units', 'Unit price', 'Subtotal']}
              rows={hw.bom.map((p) => [p.item, p.qty, money(p.unit), money(p.total)])}
            />
            <Grid
              cols={['Candidate', 'Power per switch', 'Quantity', 'Switch subtotal']}
              rows={hw.options.map((p) => [
                p.sku || p.width + ' ports',
                p.budget + ' W',
                p.count,
                money(p.cost),
              ])}
            />
            {hw.boxes.map((b) => (
              <details key={b.id}>
                <summary>
                  SW{b.id} · {b.required} W with reserve · {b.free} ports free
                </summary>
                <Grid
                  cols={['Port', 'Group', 'Name', 'VLAN', 'Power', 'State']}
                  rows={b.ports.map((p) => [
                    p.port,
                    p.department,
                    p.name,
                    p.vlan,
                    p.watts + ' W',
                    p.future ? 'Reserved' : 'Active',
                  ])}
                />
              </details>
            ))}
          </>
        )}
        {tab === 'WAN & policy' && (
          <>
            <p>{plan.vpn}</p>
            {site.cross6 && (
              <p>
                IPv6 crosslink · {site.cross6.prefix} · R1 {site.cross6.r1} · R2 {site.cross6.r2}
              </p>
            )}
            {site.transit && (
              <p>
                R1 and R2 routed crosslink · {site.transit} on Gi0/1. The primary tunnel uses R1 and the
                backup uses R2.
              </p>
            )}
            {plan.wan6 && (
              <Grid
                cols={['IPv6 tunnel', 'Path', 'Prefix', 'Hub', 'Branch']}
                rows={plan.links
                  .filter((l) => !which || l.spoke === which + 1)
                  .map((l) => [l.id, l.path, l.v6.prefix, l.v6.r1, l.v6.r2])}
              />
            )}
            {!!plan.links.length && (
              <Grid
                cols={['Path', 'Branch', 'Tunnel', 'Hub', 'Peer', 'OSPF cost']}
                rows={plan.links
                  .filter((l) => !which || l.spoke === which + 1)
                  .map((l) => [l.path, doc.sites[l.spoke - 1].name, l.cidr, l.left, l.right, l.cost])}
              />
            )}
            <h3>Requested firewall policy · pending review</h3>
            <p>
              The LAN draft applies only selected outbound company blocks. Management restrictions, internet
              access and VPN policy need separate firewall implementation.
            </p>
            <Grid
              cols={['From', 'To', 'Service', 'Intent']}
              rows={site.policy.map((p) => [p.source, p.destination, p.service, p.action])}
            />
          </>
        )}
        {tab === 'Wi-Fi' && (
          <>
            <h2>
              <Wifi />
              {hw.aps} planned APs
            </h2>
            <p>
              Size APs for the largest of peak traffic, client density ({site.capacity.density}), floor area (
              {site.capacity.area}) and minimum APs ({off.min_aps || 0}). Verify with a site survey.
            </p>
            {site.traffic?.per_ap > 0 && (
              <p>
                Throughput requires at least {site.traffic.needed} APs · {site.traffic.active} concurrent
                clients, {site.traffic.peak} Mbps peak at {site.traffic.per_ap} Mbps per AP. Verify measured
                cell capacity and backhaul.
              </p>
            )}
            {site.rack ? (
              <Floor
                key={which}
                {...{ site, busy, images, attach }}
                office={off}
                apply={(changes) => place(which, changes)}
                suggest={() => request('/placement', { project: doc, site: which + 1 })}
              />
            ) : (
              <p>Recalculate in Requirements for floor tools.</p>
            )}
          </>
        )}
        {tab === 'Rack & cables' &&
          (site.rack ? (
            <Rack site={site} Grid={Grid} />
          ) : (
            <p>Recalculate in Requirements to view the rack.</p>
          ))}
        {tab === 'Drafts' && (
          <>
            <p>
              Review interface names, optics and existing settings. Provision the WAN separately. Juniper
              switches use Junos ELS drafts. The edge router uses IOS-style syntax. Review platform, uplinks
              and existing configuration.
            </p>
            {Object.entries(site.configs).map(([name, body]) => (
              <details key={name}>
                <summary>{name}</summary>
                <pre>{body}</pre>
              </details>
            ))}
          </>
        )}
      </article>
      <Coach
        key={'ask' + which + JSON.stringify(off.physical) + JSON.stringify(off.positions)}
        doc={doc}
        which={which}
      />
      {site.rack && (
        <Advice
          key={'review' + which + JSON.stringify(off.physical) + JSON.stringify(off.positions)}
          {...{ doc, which, user, cfg, request }}
        />
      )}
      <article>
        <h2>
          <Sparkles />
          Design notes
        </h2>
        {plan.advice.notes.map((v) => (
          <p key={v.topic}>{v.text}</p>
        ))}
      </article>
    </>
  )
}
function Review({ cfg, plan, user, record, exportPack, save, act, busy, open, login, comment, compare }) {
  const [note, write] = useState('')
  const engineer = user?.role === 'engineer',
    status = record?.status
  const historical = record && record.output.planner_version !== cfg.version
  const superseded = record && record.history.some((r) => r.number > record.number)
  const commands = reviewActions(user?.role, status, record?.author === user?.name)
  return (
    <>
      <div className="etitle">
        <span>STEP 04 &nbsp; / &nbsp; HANDOVER</span>
        <h1>Review and export</h1>
        <p>Resolve blocking findings before submitting a revision for independent review.</p>
      </div>
      <article>
        <h3>
          {plan.audit.filter((c) => c.passed).length} of {plan.audit.length} checks passed ·{' '}
          {plan.errors.length} blockers
        </h3>
        <h2>
          {record
            ? 'Project ' + record.project_id + ' · R' + record.number + ' · ' + status
            : 'Unsaved draft'}
        </h2>
        {superseded ? (
          <p className="eerror">Historical revision. Open the latest revision below for a new proposal.</p>
        ) : (
          historical && (
            <p className="eerror">
              This design uses a previous planner. Open Requirements, check the inputs and calculate again.
              Save a new revision before issuing a proposal. Return or withdraw a pending review first.
            </p>
          )
        )}
        {plan.errors.map((e) => (
          <p className="eerror" key={e}>
            {e}
          </p>
        ))}
        {plan.warnings.map((e) => (
          <p key={e}>• {e}</p>
        ))}
        <div className="erow eactions">
          <button className="ego" onClick={() => exportPack(false)} disabled={busy}>
            <Download />
            Download {record ? 'revision' : 'draft'} ZIP
          </button>
          <button
            disabled={busy || !!plan.errors.length || historical || superseded}
            onClick={() => exportPack(true)}
          >
            <Download />
            Customer proposal
          </button>
          {engineer && !record && (
            <button onClick={save} disabled={busy}>
              <Save />
              Save revision
            </button>
          )}
          {!user && <button onClick={login}>Sign in to save</button>}
        </div>
        <p>
          Keep the engineering ZIP private. It includes the brief, addresses, drafts and history. It also
          includes a PDF summary, Excel workbook, rack, cable and RF tables plus isolated lab files. The
          customer ZIP contains a printable proposal. Prices appear only for a current imported supplier
          quote. Review before sharing.
        </p>
      </article>
      {record && (
        <article>
          <FieldReview
            key={pathOf(record) + record.status}
            doc={record.payload}
            record={record}
            user={user}
          />
        </article>
      )}
      {record && (
        <article>
          <h2>Engineer and reviewer history</h2>
          <div className="erow enav">
            {record.history.map((r) => (
              <button key={r.number} disabled={busy} onClick={() => open(r)}>
                R{r.number} · {r.status}
              </button>
            ))}
          </div>
          <Discussion key={pathOf(record)} {...{ record, comment, compare, busy, Grid }} />
          {record.events.map((e) => (
            <p key={e.id}>
              <b>
                {e.actor} · {e.status}
              </b>{' '}
              &nbsp; {e.note}
            </p>
          ))}
          {!!commands.length && (
            <>
              <p>Review confirms a planning revision. Installation requires a separate change process.</p>
              <Input label="Review note · 10 characters minimum" value={note} set={write} />
              <div className="erow eactions">
                {commands.map((c) => (
                  <button
                    className="ego"
                    key={c}
                    disabled={busy || note.trim().length < 10}
                    onClick={() => act(c, note)}
                  >
                    {
                      {
                        submit: 'Submit for review',
                        withdraw: 'Withdraw',
                        approve: 'Approve design',
                        return: 'Return',
                      }[c]
                    }
                  </button>
                ))}
              </div>
            </>
          )}
        </article>
      )}
    </>
  )
}

export default function Enterprise() {
  const [dark, setDark] = useState(() => {
    try {
      return localStorage.getItem('na-theme') === 'dark'
    } catch {
      return false
    }
  })
  const [search, find] = useState('')
  function begin(draft, example = false) {
    if (unsaved && !confirm('Replace the unsaved draft? Export first to keep any changes.')) return
    setText('')
    create({
      draft,
      mode: example ? 'Fictional example' : 'Guided setup',
      facts: [],
      questions: [
        example
          ? 'Practice data only. Check the site assumptions before calculating.'
          : 'Review the WAN speed, power, growth, department access and DNS. Add branches if needed.',
      ],
    })
  }
  const [cfg, setup] = useState(null),
    [text, setText] = useState(''),
    [step, page] = useState(0),
    [busy, wait] = useState(false),
    [error, warn] = useState('')
  const [doc, update] = useState(null),
    [info, evidence] = useState(null),
    [plan, show] = useState(null),
    [record, revision] = useState(null)
  const [user, auth] = useState(null),
    [panel, popup] = useState(false),
    [list, projects] = useState([]),
    [parent, link] = useState(null)
  const [hint, guide] = useState('')
  const go = (n) => {
    page(n)
    guide('')
    warn('')
    window.scrollTo(0, 0)
  }
  function openStep(i) {
    if (cfg?.team && !user) return account()
    if (i === 0 || (i === 1 && doc) || (i > 1 && plan)) return go(i)
    if (i === 1) {
      if (!text.trim()) return create(null)
      return task(async () => create(await request('/read', { text })))
    }
    guide(
      doc
        ? 'Check your site and device counts, confirm the assumptions, then select Calculate design.'
        : 'Start with Requirements to review the brief. Calculate a design there to open Design and Review & export.',
    )
    window.scrollTo(0, 0)
  }
  const task = async (fn) => {
    wait(true)
    warn('')
    try {
      await fn()
    } catch (e) {
      warn(e.message)
      window.scrollTo(0, 0)
    } finally {
      wait(false)
    }
  }
  useEffect(() => {
    document.title = 'NetArchitect AI · Enterprise design'
    task(async () => {
      const c = await request('/start')
      setup(c)
      setText('')
    })
  }, [])
  function edit(fn, ack = false) {
    fn()
    update({ ...doc, acknowledged: ack && doc.acknowledged })
    revision(null)
    show(null)
  }
  function create(result) {
    const draft = structuredClone(result?.draft || base)
    draft.edition = 4
    if (!draft.sites.length) draft.sites = [office()]
    update({ catalog: { ...cfg.prices }, vendor: 'Cisco', dns: [...cfg.resolvers], ...draft })
    evidence(result)
    link(null)
    show(null)
    revision(null)
    go(1)
  }
  function view(r) {
    update(structuredClone(r.payload))
    setText(r.payload.brief)
    show(r.output)
    revision(r)
    link({ project_id: r.project_id, previous: r.number })
    evidence(null)
    popup(false)
    go(3)
  }
  function reset() {
    setText('')
    link(null)
    evidence(null)
    update(null)
    show(null)
    revision(null)
    go(0)
  }
  const open = (r) =>
    task(async () => {
      if (doc && !record && !confirm('Open another revision and discard the unsaved draft?')) return
      view(await request(pathOf(r), null, user))
    })
  const account = () => {
    find('')
    popup(true)
    warn('')
    if (user) task(async () => projects(await request('/projects', null, user)))
  }
  const signIn = (e) => {
    e.preventDefault()
    const data = Object.fromEntries(new FormData(e.currentTarget))
    task(async () => {
      const u = await request('/login', data)
      if (cfg.team) session = u
      auth(u)
      projects(await request('/projects', null, u))
    })
  }
  const signOut = () =>
    task(async () => {
      try {
        await request('/logout', {}, user)
      } finally {
        session = null
        auth(null)
        projects([])
        popup(false)
        reset()
      }
    })
  useEffect(() => {
    if (!user) return
    const id = setTimeout(
      () => {
        session = null
        auth(null)
        projects([])
        popup(false)
        reset()
        warn('Session expired. Sign in again to continue.')
        window.scrollTo(0, 0)
      },
      Math.max(0, user.expires * 1000 - Date.now()),
    )
    return () => clearTimeout(id)
  }, [user])
  const unsaved = isUnsaved({ doc, record, text, example: cfg?.example })
  useEffect(() => {
    if (!unsaved) return
    const hold = (e) => {
      e.preventDefault()
      e.returnValue = ''
    }
    window.addEventListener('beforeunload', hold)
    return () => window.removeEventListener('beforeunload', hold)
  }, [unsaved])
  const calculate = () =>
    task(async () => {
      const sites = doc.sites.map((s) => ({
        ...s,
        avoid_vlans: (s.avoid_vlans || [])
          .filter((v) => v !== '')
          .map((v) => {
            if (!/^\d{1,4}$/.test(v)) throw Error('Use whole VLAN numbers separated by spaces.')
            return Number(v)
          }),
      }))
      const draft = {
        ...doc,
        sites,
        edition: 4,
        reserved: (doc.reserved || []).filter(Boolean),
        reserved6: (doc.reserved6 || []).filter(Boolean),
        dhcp_servers: (doc.dhcp_servers || []).filter(Boolean),
        dns: (doc.dns || []).filter(Boolean),
      }
      const result = await request('/preview', draft)
      if (!record || record.payload.edition !== 4 || record.output.planner_version !== result.planner_version)
        revision(null)
      update(draft)
      show(result)
      go(2)
    })
  const place = (ix, changes) =>
    task(async () => {
      const draft = structuredClone(doc)
      Object.assign(draft.sites[ix], changes)
      const result = await request('/preview', draft)
      update(draft)
      show(result)
      revision(null)
    })
  const download = (customer = false) =>
    task(async () => {
      const suffix = customer ? '?customer=true' : ''
      const result = record
        ? await request(pathOf(record) + '/export' + suffix, null, user)
        : await request('/draft' + suffix, doc)
      const bytes = Uint8Array.from(atob(result.archive), (c) => c.charCodeAt(0))
      if (bytes.length !== result.size) throw Error('Incomplete file. Please download again.')
      const el = document.createElement('a')
      el.href = URL.createObjectURL(new Blob([bytes], { type: 'application/zip' }))
      el.download = result.name
      document.body.append(el)
      el.click()
      el.remove()
      setTimeout(() => URL.revokeObjectURL(el.href), 30000)
    })
  const loadCsv = (f) =>
    task(async () => {
      if (!f) return
      if (f.size > 200000) throw Error('Choose an inventory CSV under 200 KB.')
      const result = await request('/import', { text: await f.text() })
      if (doc && !record && !confirm('Replace the unsaved draft with this inventory?')) return
      setText('')
      create(result)
    })
  const importFile = async (f) =>
    task(async () => {
      if (!f) return
      if (f.size > 1000000) throw Error('Choose project.json from a design package.')
      const raw = JSON.parse(await f.text())
      raw.edition = 4
      const draft = { vendor: 'Cisco', backup: false, catalog: { ...cfg.prices }, ...raw, acknowledged: true }
      await request('/preview', draft)
      if (doc && !record && !confirm('Replace the unsaved draft with this project?')) return
      draft.acknowledged = false
      setText(draft.brief || '')
      create({
        draft,
        mode: 'Imported copy',
        facts: [],
        questions: ['Check imported settings before calculating a new version.'],
      })
    })
  if (!cfg)
    return (
      <div className="ent">
        <article>{error || 'Opening the company planner…'}</article>
      </div>
    )
  return (
    <div className={dark ? 'ent dusk' : 'ent'}>
      <header>
        <div className="ewrap erow">
          <b>
            <Network />
            NetArchitect <i>AI</i>
            <small>COMMUNITY</small>
          </b>
          <button
            disabled={busy}
            onClick={() => {
              if (
                !doc ||
                confirm('Start over and close this draft? Save or export first to keep your changes.')
              )
                reset()
            }}
          >
            <Plus />
            New project
          </button>
          <button
            aria-label={dark ? 'Switch to light mode' : 'Switch to dark mode'}
            onClick={() => {
              setDark(!dark)
              try {
                localStorage.setItem('na-theme', dark ? 'light' : 'dark')
              } catch {}
            }}
          >
            {dark ? <Sun /> : <Moon />}
          </button>
          <button disabled={busy} onClick={account}>
            <CircleUserRound />
            {user ? user.name + ' · Projects' : 'Team sign in'}
          </button>
        </div>
      </header>
      <div className="ewrap">
        <nav className="erow">
          {tabs.map((t, i) => {
            const Icon = icons[i]
            return (
              <button
                className={step === i ? 'eon' : ''}
                aria-current={step === i ? 'step' : undefined}
                disabled={busy}
                key={t}
                onClick={() => openStep(i)}
              >
                <Icon />
                {t}
              </button>
            )
          })}
          <span>{busy ? 'Working…' : 'Local workspace · ' + cfg.storage}</span>
        </nav>
        {hint && (
          <article className="enote erow" role="status">
            <span>{hint}</span>
            <button
              onClick={() => {
                guide('')
                openStep(1)
              }}
            >
              Open requirements <ArrowRight />
            </button>
            <button aria-label="Dismiss guidance" onClick={() => guide('')}>
              <X />
            </button>
          </article>
        )}
        {error && !panel && (
          <p className="eerror" role="alert">
            {error}
          </p>
        )}
        {panel && (
          <div className="eoverlay" onClick={() => popup(false)}>
            <article role="dialog" aria-modal="true" aria-label="Team" onClick={(e) => e.stopPropagation()}>
              <div className="erow">
                <h2>
                  <CircleUserRound />
                  {user ? user.name + ' · ' + user.role : 'Team sign in'}
                </h2>
                <button aria-label="Close" onClick={() => popup(false)}>
                  <X />
                </button>
              </div>
              {error && (
                <p role="alert" className="eerror">
                  {error}
                </p>
              )}
              {!user ? (
                <form onSubmit={signIn}>
                  <p>
                    Create engineer and reviewer accounts with the README.{' '}
                    {cfg.team
                      ? 'Sign in to use this workspace.'
                      : 'Guest mode supports design and draft downloads.'}
                  </p>
                  <label>
                    Username
                    <input name="name" autoComplete="username" required />
                  </label>
                  <label>
                    Passphrase
                    <input type="password" name="password" autoComplete="current-password" required />
                  </label>
                  <label>
                    Authenticator code if enrolled
                    <input
                      type="text"
                      name="code"
                      autoComplete="one-time-code"
                      inputMode="numeric"
                      pattern="[0-9]{6}"
                      maxLength={6}
                    />
                  </label>
                  <button className="ego" disabled={busy}>
                    Sign in
                  </button>
                </form>
              ) : (
                <>
                  <p>
                    {cfg.restricted ? 'Assigned projects' : 'Shared projects'} · Opening one replaces your
                    current draft.
                  </p>
                  {list.length > 0 && (
                    <>
                      <div className="erow">
                        <b>{list.length} projects</b>
                        <span>{list.filter((r) => r.status === 'IN REVIEW').length} in review</span>
                        <span>{list.filter((r) => r.status === 'APPROVED').length} approved</span>
                      </div>
                      <label>
                        <Search size={14} /> Find projects
                        <input
                          value={search}
                          onChange={(e) => find(e.target.value)}
                          placeholder="Company, project, status or ID"
                        />
                      </label>
                    </>
                  )}
                  {list
                    .filter((r) =>
                      [r.name, r.customer, r.status, 'P' + r.project_id]
                        .join(' ')
                        .toLowerCase()
                        .includes(search.trim().toLowerCase()),
                    )
                    .map((r) => (
                      <button className="elist" key={r.project_id} onClick={() => open(r)}>
                        P{r.project_id} · {r.customer} / {r.name} · R{r.number} · {r.status}
                      </button>
                    ))}
                  <div className="erow eactions">
                    <button className="ego" onClick={() => popup(false)}>
                      Continue
                    </button>
                    <button onClick={signOut} disabled={busy}>
                      Sign out and clear
                    </button>
                  </div>
                </>
              )}
            </article>
          </div>
        )}
        {cfg.team && !user ? (
          <article>
            <h2>Team workspace</h2>
            <p>Sign in to open the private designer.</p>
            <button className="ego" onClick={account}>
              Sign in
            </button>
          </article>
        ) : (
          <fieldset disabled={busy}>
            {step === 0 && (
              <>
                <Intro
                  {...{ loadCsv, importFile }}
                  start={(draft) => begin(draft)}
                  sample={(number) => task(async () => begin(await request('/scenarios/' + number), true))}
                  cfg={cfg}
                  text={text}
                  setText={setText}
                  busy={busy}
                  empty={() => create(null)}
                  canLive={cfg.cloud && user?.role === 'engineer'}
                  run={(live) =>
                    task(async () =>
                      create(
                        await request(
                          live ? '/gemini' : '/read',
                          { text, consent: live },
                          live ? user : null,
                        ),
                      ),
                    )
                  }
                />
              </>
            )}
            {step === 1 && <Inputs {...{ doc, edit, info, cfg, calculate, busy, task, user }} />}
            {step === 2 && (
              <>
                <Design {...{ doc, plan, place, busy, cfg, user }} />
                <div className="erow eactions">
                  <button onClick={() => go(1)}>Edit requirements</button>
                  <button className="ego" onClick={() => go(3)}>
                    Review & export <ArrowRight />
                  </button>
                </div>
              </>
            )}
            {step === 3 && (
              <Review
                key={record?.status || '-'}
                {...{ cfg, plan, user, record, open, busy }}
                exportPack={download}
                login={account}
                compare={(done) =>
                  task(async () => done(await request(pathOf(record) + '/changes', null, user)))
                }
                comment={(text, done) =>
                  task(async () => {
                    revision(await request(pathOf(record) + '/comments', { text }, user))
                    done()
                  })
                }
                save={() =>
                  task(async () =>
                    view(await request('/projects', { project: doc, ...(parent || { previous: 0 }) }, user)),
                  )
                }
                act={(action, note) =>
                  task(async () => view(await request(pathOf(record) + '/decision', { action, note }, user)))
                }
              />
            )}
          </fieldset>
        )}
        <footer>
          <ShieldCheck size={16} />
          Community {cfg.version} · Local planning · Check drafts on the target platform. This tool makes no
          device changes.
        </footer>
      </div>
    </div>
  )
}
