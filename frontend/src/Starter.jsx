import { useState } from 'react'
import { ArrowRight, BookOpen, Layers, ListChecks } from 'lucide-react'

const industries = [
  ['Small office', 1, 20],
  ['Regional office', 21, 40],
  ['Branch network', 41, 55],
  ['School', 56, 65],
  ['Hotel', 66, 75],
  ['Warehouse', 76, 85],
  ['Clinic', 86, 90],
  ['Campus', 91, 100],
]
export default function Starter({ start, sample }) {
  const [step, go] = useState(0),
    [sector, setSector] = useState(0),
    [number, setNumber] = useState(1)
  const [values, set] = useState({
    company: '',
    name: '',
    block: '',
    dns: '',
    department: '',
    wired: 0,
    wireless: 0,
    phones: 0,
    printers: 0,
    growth: 25,
  })
  const [, first, last] = industries[sector]
  function input(k, title, placeholder = '', numeric = false) {
    return (
      <label>
        {title}
        <input
          required
          type={numeric ? 'number' : 'text'}
          min={numeric ? 0 : undefined}
          max={k === 'growth' ? 300 : numeric ? 5000 : undefined}
          maxLength={numeric ? undefined : 70}
          placeholder={placeholder}
          value={values[k]}
          onChange={(e) =>
            set({
              ...values,
              [k]: numeric && e.target.value !== '' ? Number(e.target.value) : e.target.value,
            })
          }
        />
      </label>
    )
  }
  const items = [
    ['wired', 'wired', 'Workstations'],
    ['wireless', 'wireless', 'Wireless clients'],
    ['phones', 'phone', 'IP phones'],
    ['printers', 'printer', 'Printers'],
  ]
    .map(([key, kind, name]) => ({ kind, name, count: values[key], watts: key === 'phones' ? 7 : 0 }))
    .filter((x) => x.count > 0)
  function submit(e) {
    e.preventDefault()
    if (step === 1) return go(2)
    if (!items.length) return
    start({
      name: values.name,
      customer: values.company,
      brief: '',
      block: values.block,
      dns: [values.dns],
      acknowledged: false,
      sites: [
        {
          name: 'Head office',
          mbps: 300,
          growth: values.growth,
          departments: [{ name: values.department, items, isolated: false }],
        },
      ],
    })
  }
  return (
    <section className="starter">
      <div className="erow">
        <button
          className={step === 1 || step === 2 ? 'eon' : 'ego'}
          onClick={() => go(step === 1 || step === 2 ? 0 : 1)}
        >
          <ListChecks />
          Guided setup
        </button>
        <button className={step === 3 ? 'eon' : ''} onClick={() => go(step === 3 ? 0 : 3)}>
          <Layers />
          Explore 100 examples
        </button>
        <button className={step === 4 ? 'eon' : ''} onClick={() => go(step === 4 ? 0 : 4)}>
          <BookOpen />
          How to use
        </button>
      </div>
      {(step === 1 || step === 2) && (
        <article>
          <form onSubmit={submit}>
            {step === 1 ? (
              <>
                <h2>1 / 2 · Office and addressing</h2>
                <p>Start with one office. Add branches and exclusions on the next review screen.</p>
                <div className="efields">
                  {input('company', 'Company name', 'Meridian Freight')}
                  {input('name', 'Design name', 'Office expansion')}
                  {input('block', 'Private network', '10.42.0.0/16')}
                  {input('dns', 'Approved DNS server', '10.42.255.53')}
                </div>
              </>
            ) : (
              <>
                <h2>2 / 2 · First department</h2>
                <p>
                  Count each connected device. Start with dedicated desk and phone ports. Review the proposed
                  7 W phone allowance and 300 Mbps WAN before calculating.
                </p>
                <div className="efields">
                  {input('department', 'Department name', 'Sales')}
                  {input('wired', 'Wired computers', '', true)}
                  {input('wireless', 'Wi-Fi devices', '', true)}
                  {input('phones', 'IP phone count', '', true)}
                  {input('printers', 'Printer count', '', true)}
                  {input('growth', 'Growth allowance %', '', true)}
                </div>
                <p>
                  {items.length
                    ? items.reduce((n, g) => n + g.count, 0) + ' devices today'
                    : 'Enter at least one device.'}
                </p>
              </>
            )}
            <div className="erow eactions">
              {step === 2 && (
                <button type="button" onClick={() => go(1)}>
                  Back
                </button>
              )}
              <button className="ego" disabled={step === 2 && !items.length}>
                {step === 1 ? 'Next · devices' : 'Review inventory'} <ArrowRight />
              </button>
            </div>
          </form>
        </article>
      )}
      {step === 3 && (
        <article>
          <h2>Practice with a fictional company</h2>
          <div className="efields">
            <label>
              Office type
              <select
                value={sector}
                onChange={(e) => {
                  const i = Number(e.target.value)
                  setSector(i)
                  setNumber(industries[i][1])
                }}
              >
                {industries.map(([title], i) => (
                  <option key={title} value={i}>
                    {title}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Example plan
              <select value={number} onChange={(e) => setNumber(Number(e.target.value))}>
                {Array.from({ length: last - first + 1 }, (_, i) => (
                  <option key={i} value={first + i}>
                    Example {first + i}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="erow eactions">
            <button className="ego" onClick={() => sample(number)}>
              Open example <ArrowRight />
            </button>
          </div>
        </article>
      )}
      {step === 4 && (
        <article>
          <h2>From a brief to a checked design</h2>
          <ol>
            <li>Use guided setup, a brief, an inventory CSV or a fictional example.</li>
            <li>
              Check endpoints, growth, subnets, DNS, available VLANs, power and rack space at every site.
            </li>
            <li>
              Calculate, resolve blockers and examine the Virtual lab, Topology and Compare tabs. Review
              assumptions separately.
            </li>
            <li>
              Export the engineering ZIP for private review. The customer proposal is a separate, smaller
              download.
            </li>
            <li>
              For independent approval, save as an engineer. Ask a reviewer to assess the revision. Field
              acceptance requires actual evidence.
            </li>
          </ol>
          <p>
            Keep private files outside Git. The web service has no direct device deployment or Docker access.
          </p>
        </article>
      )}
    </section>
  )
}
