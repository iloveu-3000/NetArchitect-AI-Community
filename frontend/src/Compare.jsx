import { useState } from 'react'

function csv(text, name) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob(['\uFEFF', text], { type: 'text/csv;charset=utf-8' }))
  a.download = name + '.csv'
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 10000)
}

export default function Compare({ doc, which, Grid, request, money }) {
  const [choices, set] = useState(null),
    [offers, show] = useState([]),
    [error, warn] = useState(''),
    [busy, wait] = useState(false)
  async function run(fn) {
    wait(true)
    warn('')
    try {
      await fn()
    } catch (e) {
      warn(e.message)
    } finally {
      wait(false)
    }
  }
  async function read(files) {
    show([])
    if (files.length > 4 || files.some((f) => !f.size || f.size > 24000))
      throw Error('Choose up to four completed CSVs, each up to 24 KB.')
    const sheets = await Promise.all(files.map((f) => f.text()))
    const data = await request('/tenders', { project: doc, sheets })
    if (!files.length) csv(data.template, 'supplier-request')
    else show(data.offers)
  }
  return (
    <>
      <h3>Compare site layouts · {doc.sites[which].name}</h3>
      <p>
        Hold the remaining project fixed. Rank feasible designs by the fewest single links that can disconnect
        an access switch or split a VLAN, then price and rack space.
      </p>
      <button
        disabled={busy}
        onClick={() =>
          run(async () => set(await request('/alternatives', { site: which + 1, project: doc })))
        }
      >
        Compare architectures
      </button>
      {choices && (
        <>
          <p>
            <b>
              {choices.recommendation ? 'Suggested layout · ' + choices.recommendation : 'No feasible option'}
            </b>{' '}
            · Review all assumptions before changing Requirements.
          </p>
          <Grid
            cols={['Site layout', 'Site', 'Whole project', 'Rack', 'Critical links', 'Planning blockers']}
            rows={choices.options.map((o) => [
              o.mode,
              o.site_cost != null ? money(o.site_cost) : '—',
              o.cost != null ? money(o.cost) : '—',
              o.rack != null ? o.rack + 'U' : '—',
              o.outages,
              o.blockers.join(' · ') || 'None',
            ])}
          />
        </>
      )}
      <h3>Whole project · first-year supplier comparison</h3>
      <p>
        Send only the blank request to a trusted supplier after reviewing the listed items. Complete one CSV
        per offer. Keep the equipment, services and quantities intact. Enter available quantities, tax
        percentage, rate in SGD per currency unit and current dates on every row. Include zero for services
        with no fee.
      </p>
      <div className="erow">
        <button disabled={busy} onClick={() => run(() => read([]))}>
          Download supplier request
        </button>
        <label>
          Compare up to four supplier CSVs
          <input
            disabled={busy}
            multiple
            type="file"
            accept=".csv"
            onChange={(e) => {
              const files = Array.from(e.target.files)
              if (files.length) run(() => read(files))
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
      {!!offers.length && (
        <>
          <p>
            Complete reported stock first, then lowest total. The comparison stays separate from the design
            estimate and customer proposal. Verify availability, service terms and rates before purchase.
          </p>
          <Grid
            cols={[
              'Supplier',
              'Reference',
              'Expiry',
              'Currency',
              'Subtotal SGD',
              'Tax SGD',
              'Year 1 SGD',
              'Shortages',
              'Export',
            ]}
            rows={offers.map((o, i) => [
              o.supplier,
              o.reference,
              o.expires,
              o.currency,
              money(o.subtotal),
              money(o.tax),
              money(o.total),
              o.shortages.join(', ') || 'None',
              <button onClick={() => csv(o.csv, 'offer-' + (i + 1))}>Save CSV</button>,
            ])}
          />
        </>
      )}
    </>
  )
}
