import { useState } from 'react'
import { Download, Radio, Server, Sparkles } from 'lucide-react'
import './studio.css'

const defaults = {
  rack_u: 18,
  rack_x: 0,
  rack_y: 0,
  drop: 3,
  band: '5',
  eirp: 17,
  exponent: 3,
  offset_db: 0,
  active_percent: 50,
  client_mbps: 0,
  ap_goodput: 0,
  threshold: -67,
  channels: [],
  noise: -92,
  min_sinr: 20,
  walls: [],
}
const codeOf = (doc) => doc.series || (doc.vendor === 'Juniper' ? 'EX3400' : '4G')

export function Supply({ doc, cfg, edit, request, task, user }) {
  const code = codeOf(doc),
    profile = cfg.profiles[code]
  const [message, set] = useState('')
  const [offerPreview, preview] = useState(null)
  function applyOffer({ offer, prices }) {
    edit(() => {
      doc.offer = offer
      Object.assign(doc.catalog, prices)
      doc.quote = offer.reference
      doc.quoted_on = offer.issued
      set('Imported five prices. Review the offer before calculating.')
      preview(null)
    })
  }
  const reset = (key) =>
    edit(() => {
      const p = cfg.profiles[key]
      preview(null)
      doc.series = key
      doc.vendor = p.vendor
      doc.offer = null
      doc.quote = null
      doc.quoted_on = ''
      Object.assign(doc.catalog, cfg.prices, { switch24: p.parts[0].price, switch48: p.parts[1].price })
      set('')
    })
  const template = () => {
    const roles = [
      ...profile.parts.map((x) => [x.slot, x.sku]),
      ['router500', ''],
      ['router1000', ''],
      ['ap', ''],
    ]
    const rows = roles.map(([slot, id]) => [...Array(4).fill(''), 'SGD', slot, id, ''])
    const a = document.createElement('a')
    a.href = URL.createObjectURL(
      new Blob([[cfg.columns, ...rows].map((row) => row.join(',')).join('\r\n')], { type: 'text/csv' }),
    )
    a.download = 'Quote-' + code + '.csv'
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 10000)
  }
  function load(file) {
    if (!file) return
    task(async () => {
      if (file.size > 16000) throw Error('Use the five-row CSV template, up to 16 KB.')
      applyOffer(await request('/quote', { text: await file.text(), code }))
    })
  }
  const change = (key, value) =>
    edit(() => {
      doc.catalog[key] = value
    })
  return (
    <>
      <div className="efields">
        <label>
          Switch catalogue
          <select value={code} onChange={(e) => reset(e.target.value)}>
            {Object.entries(cfg.profiles).map(([key, p]) => (
              <option key={key} value={key}>
                {p.vendor} · {p.name}
              </option>
            ))}
          </select>
        </label>
        {profile.parts.map((p) => (
          <label key={p.slot}>
            {p.sku} · SGD
            <input
              type="number"
              step=".01"
              value={doc.catalog[p.slot]}
              disabled={!!doc.offer}
              onChange={(e) => change(p.slot, +e.target.value)}
            />
            <span>
              {p.ports} ports · {p.poe} W PoE · {p.psu} PSU
            </span>
          </label>
        ))}
      </div>
      <p>
        <a href={profile.source} target="_blank" rel="noreferrer">
          Manufacturer power ratings ↗
        </a>{' '}
        · Changing family resets pricing and assumptions. Prices are examples until replaced.
      </p>
      <details open={!!doc.offer}>
        <summary>
          Supplier quote · {doc.offer?.supplier || doc.quote || 'Import a CSV or edit prices'}
        </summary>
        <p>
          Use one supplier, reference, issue and expiry date (YYYY-MM-DD) across all five rows. Fill in the
          edge and AP models and each SGD unit price. Verify speed and power against supplier specifications.
        </p>
        <div className="erow">
          <button onClick={template}>
            <Download />
            Quote template
          </button>
          <label>
            Import supplier CSV
            <input
              type="file"
              accept=".csv"
              onChange={(e) => {
                load(e.target.files[0])
                e.target.value = ''
              }}
            />
          </label>
        </div>
        {profile.module && (
          <p>
            Include {profile.module} with each quoted switch as a bundle. Confirm the part with the supplier.
          </p>
        )}
        {cfg.supplier && user?.role === 'engineer' && (
          <>
            <p>
              Fetch one current supplier offer for {code}. Only the catalogue code goes to the configured
              supplier.
            </p>
            <button
              onClick={() =>
                task(async () => {
                  preview(null)
                  preview({ code, ...(await request('/quote-live', { code, consent: true }, user)) })
                })
              }
            >
              Fetch supplier prices
            </button>
            {offerPreview?.code === code && (
              <>
                <p>
                  {offerPreview.offer.supplier} · {offerPreview.offer.reference} · through{' '}
                  {offerPreview.offer.expires}
                </p>
                {Object.entries(offerPreview.offer.lines).map(([slot, line]) => (
                  <p key={slot}>
                    {slot} · {line.sku} · SGD {(line.cents / 100).toFixed(2)}
                  </p>
                ))}
                <button onClick={() => applyOffer(offerPreview)}>Apply all five prices</button>
              </>
            )}
          </>
        )}
        {doc.offer ? (
          <>
            <p role="status">
              {message} {doc.quote} · {doc.quoted_on} to {doc.offer.expires}
            </p>
            <button onClick={() => reset(code)}>Detach and restore sample prices</button>
          </>
        ) : (
          <div className="efields">
            {['quote', 'quoted_on'].map((key) => (
              <label key={key}>
                {key === 'quote' ? 'Quote reference' : 'Quote date'}
                <input
                  type={key === 'quote' ? 'text' : 'date'}
                  value={doc[key] || ''}
                  onChange={(e) => edit(() => (doc[key] = e.target.value || (key === 'quote' ? null : '')))}
                />
              </label>
            ))}
          </div>
        )}
        <div className="efields">
          {[
            ['router500', '500 Mbps edge'],
            ['router1000', '1 Gbps edge'],
            ['ap', 'Wireless AP'],
          ].map(([key, label]) => (
            <label key={key}>
              {label} · SGD {doc.offer?.lines[key].sku}
              <input
                type="number"
                step=".01"
                value={doc.catalog[key]}
                disabled={!!doc.offer}
                onChange={(e) => change(key, +e.target.value)}
              />
            </label>
          ))}
        </div>
      </details>
      <div className="efields">
        {[
          ['clients_per_ap', 'Clients per AP'],
          ['ap_watts', 'Watts per AP'],
          ['reserve', 'PoE reserve %'],
        ].map(([key, label]) => (
          <label key={key}>
            {label}
            <input
              type="number"
              disabled={key === 'ap_watts' && !!doc.equipment?.ap}
              value={
                key === 'ap_watts' && doc.equipment?.ap
                  ? cfg.models[doc.equipment.ap].reserve
                  : doc.catalog[key]
              }
              onChange={(e) => change(key, +e.target.value)}
            />
          </label>
        ))}
      </div>
    </>
  )
}

export function SiteSettings({ office, edit }) {
  const p = { ...defaults, ...office.physical }
  const set = (key, value) =>
    edit(() => {
      office.physical = { ...p, [key]: value }
    })
  return (
    <>
      <div className="efields">
        <label>
          Band in GHz
          <select
            value={p.band}
            onChange={(e) => edit(() => (office.physical = { ...p, band: e.target.value, channels: [] }))}
          >
            {['2.4', '5', '6'].map((b) => (
              <option key={b}>{b}</option>
            ))}
          </select>
        </label>
        {[
          ['eirp', 'Transmit EIRP · dBm'],
          ['threshold', 'Signal goal · dBm'],
          ['noise', 'Noise floor · dBm'],
          ['min_sinr', 'Minimum SINR · dB'],
          ['exponent', 'Path loss exponent'],
          ['offset_db', 'Survey correction · dB'],
          ['active_percent', 'Concurrent clients · %'],
          ['client_mbps', 'Peak Mbps per active client'],
          ['ap_goodput', 'Tested Mbps per AP'],
          ['rack_u', 'Rack size · U'],
          ['drop', 'Vertical drop · m'],
        ].map(([key, label]) => (
          <label key={key}>
            {label}
            <input type="number" step="any" value={p[key]} onChange={(e) => set(key, +e.target.value)} />
          </label>
        ))}
      </div>
      <div className="erow">
        <label>
          20 MHz channel candidates · blank uses defaults
          <input
            key={p.band}
            defaultValue={p.channels.join(' ')}
            placeholder={p.band === '5' ? '36 40 44 48' : p.band === '6' ? '5 21 37 53' : '1 6 11'}
            onChange={(e) =>
              set(
                'channels',
                e.target.value
                  .trim()
                  .split(/[,\s]+/)
                  .filter(Boolean)
                  .map(Number),
              )
            }
          />
        </label>
      </div>
      <p>
        For load sizing, enter both client Mbps and measured AP goodput. A survey correction of 0 leaves the
        prediction unchanged. Use an independently measured offset for calibration. Add a floor image and
        trace walls in Design → Wi-Fi. Rack and wall coordinates use the entire rectangle.
      </p>
      <button
        onClick={() =>
          edit(() => {
            office.positions = null
            office.physical = { ...p, rack_x: 0, rack_y: 0, walls: [] }
          })
        }
      >
        Reset APs, rack position and walls
      </button>
    </>
  )
}

export function Floor({ site, office, apply, busy, images, attach, suggest }) {
  const [proposal, update] = useState(null),
    [working, calculating] = useState(false)
  async function search() {
    calculating(true)
    try {
      update({ site, ...(await suggest()) })
    } catch (e) {
      warn(e.message)
    } finally {
      calculating(false)
    }
  }
  const [quality, layer] = useState(false)
  const [tool, select] = useState('ap'),
    [ap, pick] = useState(1),
    [start, mark] = useState(null)
  const [loss, setLoss] = useState(6),
    [visible, toggle] = useState(true),
    [error, warn] = useState('')
  const p = { ...defaults, ...office.physical },
    rf = site.rf
  const useRatio = quality && rf?.sinr
  const target = useRatio ? rf.min_sinr : rf?.target
  const L = office.length,
    W = office.width
  function upload(file) {
    if (!file) return
    if (!['image/png', 'image/jpeg'].includes(file.type) || file.size > 8000000)
      return warn('Choose a PNG or JPEG below 8 MB.')
    const url = URL.createObjectURL(file),
      image = new Image()
    image.onload = () => {
      attach(site.index, url)
      warn(
        Math.abs(image.width / image.height / (L / W) - 1) > 0.04
          ? 'Image aspect ratio differs from the floor. Crop it to the measured rectangle before using results.'
          : '',
      )
    }
    image.onerror = () => {
      URL.revokeObjectURL(url)
      warn('Could not open the floor image.')
    }
    image.src = url
  }
  function click(e) {
    if (busy) return
    const b = e.currentTarget.getBoundingClientRect()
    const x = +Math.min(L, Math.max(0, ((e.clientX - b.left) / b.width) * L)).toFixed(1)
    const y = +Math.min(W, Math.max(0, ((e.clientY - b.top) / b.height) * W)).toFixed(1)
    if (tool === 'ap') apply({ positions: { ...office.positions, [ap]: [x, y] } })
    if (tool === 'rack') apply({ physical: { ...p, rack_x: x, rack_y: y } })
    if (tool === 'wall') {
      if (!start) return mark({ x, y })
      apply({ physical: { ...p, walls: [...p.walls, { ...start, end_x: x, end_y: y, loss }] } })
      mark(null)
    }
  }
  const at = (x, y) => ({ left: (x / L) * 100 + '%', top: (y / W) * 100 + '%' })
  if (!rf) return <p>Add length and width in Requirements → Floor area to enable the coverage model.</p>
  return (
    <div className="studio">
      {site.floor.length <= 12 && (
        <>
          <div className="erow">
            <button disabled={working || busy} onClick={search}>
              {working ? 'Comparing placements…' : 'Suggest an AP move'}
            </button>
            {proposal?.site === site && (
              <span role="status">
                Compared {proposal.tested} moves · {proposal.before}% → {proposal.after}% joint coverage
              </span>
            )}
          </div>
          {proposal?.site === site &&
            (proposal.move ? (
              <p>
                AP {proposal.move.ap} to ({proposal.move.x}, {proposal.move.y}) m · estimated cable{' '}
                {proposal.move.cable_m} m · dual coverage {proposal.before_overlap}% →{' '}
                {proposal.after_overlap}%. Check mounting and obstructions first.{' '}
                <button
                  disabled={busy}
                  onClick={() =>
                    apply({
                      positions: {
                        ...office.positions,
                        [proposal.move.ap]: [proposal.move.x, proposal.move.y],
                      },
                    })
                  }
                >
                  Apply suggested position
                </button>
              </p>
            ) : (
              <p>No shortlisted move improved the full grid. Try another layout or a higher AP minimum.</p>
            ))}
        </>
      )}
      {rf.channels && (
        <>
          <div className="efields">
            <label>
              Coverage map
              <select value={quality ? 'sinr' : 'signal'} onChange={(e) => layer(e.target.value === 'sinr')}>
                <option value="signal">Strongest signal · dBm</option>
                <option value="sinr">Co-channel SINR · dB</option>
              </select>
            </label>
            <p>
              <strong>{rf.usable}%</strong> meet both goals · {rf.overlap}% have two APs at or above the
              signal goal.
            </p>
          </div>
          <details>
            <summary>20 MHz channel plan · {rf.channels.length} APs</summary>
            <p>{rf.channels.map((c, i) => 'AP ' + (i + 1) + ' → ' + c).join(' · ')}</p>
            <p>
              Noise {rf.noise} dBm · SINR goal {rf.min_sinr} dB. This estimate assumes simultaneous
              transmissions on the same channel. Check local rules and survey the floor.
            </p>
          </details>
        </>
      )}
      <div className="smetric">
        <Radio />
        <div>
          <strong>{rf.coverage}%</strong> of samples reach {rf.target} dBm
        </div>
        <span>
          {rf.band} GHz · {rf.eirp} dBm EIRP · weakest {rf.weakest} dBm
        </span>
      </div>
      <div className="erow">
        <label>
          Floor plan · PNG or JPEG
          <input
            type="file"
            accept="image/png,image/jpeg"
            onChange={(e) => {
              upload(e.target.files[0])
              e.target.value = ''
            }}
          />
        </label>
        {images[site.index] && <button onClick={() => attach(site.index, null)}>Remove image</button>}
        <label className="etick">
          <input type="checkbox" checked={visible} onChange={(e) => toggle(e.target.checked)} />
          Coverage
        </label>
      </div>
      <p>
        Use a cropped plan of the entire {L} × {W} m rectangle. The image stays in this view only.
        Measurements and walls go into the design.
      </p>
      {error && (
        <p role="alert" className="eerror">
          {error}
        </p>
      )}
      <div className="erow enav">
        {[
          ['ap', 'Move AP'],
          ['wall', 'Draw wall'],
          ['rack', 'Move rack'],
        ].map(([k, t]) => (
          <button
            key={k}
            className={tool === k ? 'eon' : ''}
            onClick={() => {
              select(k)
              mark(null)
            }}
          >
            {t}
          </button>
        ))}
        {tool === 'ap' && (
          <label>
            Access point
            <select value={ap} onChange={(e) => pick(+e.target.value)}>
              {site.floor.map((a) => (
                <option key={a.ap} value={a.ap}>
                  AP {a.ap} · {a.x}, {a.y} m
                </option>
              ))}
            </select>
          </label>
        )}
        {tool === 'wall' && (
          <label>
            Wall loss
            <select value={loss} onChange={(e) => setLoss(+e.target.value)}>
              {[3, 6, 12, 20, 30].map((n) => (
                <option value={n} key={n}>
                  {n} dB
                </option>
              ))}
            </select>
          </label>
        )}
        {!!p.walls.length && (
          <button
            onClick={() => {
              mark(null)
              apply({ physical: { ...p, walls: p.walls.slice(0, -1) } })
            }}
          >
            Undo wall
          </button>
        )}
      </div>
      <p>
        {tool === 'wall'
          ? start
            ? 'Click the wall end.'
            : 'Click two points to add a wall.'
          : 'Click on the plan to move the selected item.'}{' '}
        {p.walls.length} / 16 walls
      </p>
      <div
        className="smap"
        style={{ aspectRatio: L / W, width: 'min(100%,' + Math.max(320, (520 * L) / W) + 'px)' }}
        onClick={click}
      >
        {images[site.index] && <img alt="Office floor" src={images[site.index]} />}
        <svg aria-label="Predicted coverage" viewBox={'0 0 ' + L + ' ' + W} preserveAspectRatio="none">
          {visible &&
            (useRatio ? rf.sinr : rf.cells).map((row, j) =>
              row.map((v, i) => (
                <rect
                  key={i + '-' + j}
                  x={(i * L) / row.length}
                  y={(j * W) / rf.cells.length}
                  width={L / row.length}
                  height={W / rf.cells.length}
                  fill={v >= target ? '#169988' : v >= target - 6 ? '#ecad44' : '#de5848'}
                  fillOpacity={v >= target ? Math.min(0.7, 0.28 + (v - target) / 48) : 0.59}
                >
                  <title>
                    {v} {useRatio ? 'dB' : 'dBm'}
                  </title>
                </rect>
              )),
            )}
          {p.walls.map((w, i) => (
            <line
              key={i}
              x1={w.x}
              x2={w.end_x}
              y1={w.y}
              y2={w.end_y}
              stroke="#152f47"
              strokeWidth="4"
              vectorEffect="non-scaling-stroke"
            >
              <title>{w.loss} dB</title>
            </line>
          ))}
        </svg>
        {site.floor.map((a) => (
          <b className={tool === 'ap' && ap === a.ap ? 'picked' : ''} key={a.ap} style={at(a.x, a.y)}>
            {a.ap}
          </b>
        ))}
        <b className="srack" style={at(p.rack_x, p.rack_y)}>
          R
        </b>
        {start && (
          <b className="picked" style={at(start.x, start.y)}>
            +
          </b>
        )}
      </div>
      <div className="slegend">
        <span>Meets target</span>
        <span>Up to 6 dB below</span>
        <span>More than 6 dB below</span>
      </div>
      <p>
        {useRatio
          ? 'Predicted signal to interference plus noise ratio.'
          : 'Estimated strongest signal using log-distance loss and traced walls.'}{' '}
        Confirm interference, channel choice, roaming and actual coverage by survey.
      </p>
    </div>
  )
}

export function Rack({ site, Grid }) {
  const r = site.rack
  return (
    <div className="studio">
      <div className="smetric">
        <Server />
        <strong>
          {r.used} / {r.units} U
        </strong>
        <span>
          {r.metres} m estimated AP cable · {r.missing} runs to measure
        </span>
      </div>
      <div className="srackgrid">
        <ol className="srail">
          {Array.from({ length: Math.max(r.units, r.used) }, (_, i) => {
            const n = Math.max(r.units, r.used) - i
            return (
              <li key={n} className={n > r.units ? 'over' : r.items[n - 1] ? 'installed' : ''}>
                <b>U{n}</b>
                {r.items[n - 1] || 'Free'}
              </li>
            )
          })}
        </ol>
        <div>
          <h3>Wiring schedule</h3>
          <p>
            Each AP estimate follows the horizontal and vertical floor axes to rack R, plus the drop and 10%
            slack. Measure other drops on site. Allow for UPS, ventilation, cable management and uplinks
            separately.
          </p>
          <Grid
            cols={['Run', 'Port', 'Panel', 'Endpoint', 'Metres']}
            rows={r.cables.map((c) => [
              c.id,
              c.switch,
              c.panel,
              c.destination + (c.future ? ' · reserve' : ''),
              c.metres ?? 'Measure',
            ])}
          />
        </div>
      </div>
    </div>
  )
}

export function Advice({ doc, which, user, cfg, request }) {
  const [question, set] = useState('What should I check before committing to this design?')
  const [result, show] = useState(null),
    [pending, wait] = useState(false),
    [consent, allow] = useState(false)
  const [error, warn] = useState('')
  async function rank(cloud) {
    show(null)
    wait(true)
    warn('')
    allow(false)
    try {
      show(
        await request(
          cloud ? '/advice-live' : '/advice',
          { project: doc, site: which + 1, question, consent: cloud },
          user,
        ),
      )
    } catch (e) {
      warn(e.message)
    } finally {
      wait(false)
    }
  }
  return (
    <article className="studio">
      <h2>
        <Sparkles />
        Architect review
      </h2>
      <p>
        Rank six engineering checks for {doc.sites[which].name}. The calculations stay local. A ranking cannot
        approve a change.
      </p>
      <input
        aria-label="Review question"
        maxLength={250}
        value={question}
        disabled={pending}
        onChange={(e) => {
          set(e.target.value)
          show(null)
          allow(false)
        }}
      />
      <div className="erow eactions">
        <button className="ego" disabled={pending || question.trim().length < 3} onClick={() => rank(false)}>
          Review locally
        </button>
        {cfg.cloud && user?.role === 'engineer' && (
          <>
            <label className="etick">
              <input type="checkbox" checked={consent} onChange={(e) => allow(e.target.checked)} />
              Send this question and six computed summaries to Gemini once. Charges may apply.
            </label>
            <button disabled={pending || !consent || question.trim().length < 3} onClick={() => rank(true)}>
              Rank with Gemini
            </button>
          </>
        )}
      </div>
      {pending && <p role="status">Reviewing findings…</p>}
      {error && <p className="eerror">{error}</p>}
      {result && (
        <>
          <p>{result.mode} · Resolve every blocking finding first.</p>
          <div className="scards">
            {result.findings.map((f) => (
              <section key={f.topic}>
                <strong>{f.topic}</strong>
                <p>{f.evidence}</p>
                <span>{f.action}</span>
              </section>
            ))}
          </div>
        </>
      )}
    </article>
  )
}

export function Discussion({ record, comment, compare, busy, Grid }) {
  const [text, set] = useState(''),
    [changes, show] = useState(null)
  return (
    <>
      <div className="erow">
        <h3>Team discussion</h3>
        {record.number > 1 && (
          <button onClick={() => compare(show)}>Compare with R{record.number - 1}</button>
        )}
      </div>
      {changes &&
        (changes.length ? (
          <Grid
            cols={['Metric or LAN', 'Previous', 'Current']}
            rows={changes.map((c) => [c.metric, c.previous, c.current])}
          />
        ) : (
          <p>No changes in summary totals, VLANs or subnet assignments.</p>
        ))}
      <p>Comments appear in the internal history. They leave approval status unchanged.</p>
      <div className="erow">
        <input
          aria-label="Revision comment"
          maxLength={600}
          value={text}
          onChange={(e) => set(e.target.value)}
          placeholder="Ask the team about this revision"
        />
        <button disabled={busy || text.trim().length < 3} onClick={() => comment(text, () => set(''))}>
          Post comment
        </button>
      </div>
    </>
  )
}
