import { useRef, useState } from 'react'
import { Download, RotateCcw } from 'lucide-react'
import './topology.css'

function save(text, filename, media) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([text], { type: media }))
  a.download = filename
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 10000)
}

function drawio(site, points, view) {
  const doc = document.implementation.createDocument(null, 'mxfile')
  const append = (parent, type, values = {}) => {
    const node = doc.createElement(type)
    for (const [name, value] of Object.entries(values)) node.setAttribute(name, String(value))
    parent.append(node)
    return node
  }
  const diagram = append(doc.documentElement, 'diagram', { name: site.name + ' · ' + view.key })
  const root = append(append(diagram, 'mxGraphModel', { grid: 1 }), 'root')
  append(root, 'mxCell', { id: 0 })
  append(root, 'mxCell', { id: 1, parent: 0 })
  for (const [key, n] of Object.entries(site.fabric.nodes)) {
    const [x, y] = points[key]
    const vertex = append(root, 'mxCell', {
      id: key,
      parent: 1,
      vertex: 1,
      value: key + ' · ' + n.model,
      style:
        'rounded=1;whiteSpace=wrap;html=0;fontColor=#FFFFFF;fillColor=' +
        (view.key === key ? '#AD4132' : '#12464C') +
        ';',
    })
    append(vertex, 'mxGeometry', { x: x - 81, y: y - 30, width: 162, height: 60, as: 'geometry' })
  }
  for (const l of site.fabric.links) {
    const failed = [l.a, l.b, l.id].includes(view.key)
    const edge = append(root, 'mxCell', {
      id: l.id,
      parent: 1,
      edge: 1,
      source: l.a,
      target: l.b,
      value: [l.id, l.left, l.right, l.gbps + 'G', l.bundle].join(' '),
      style: 'endArrow=none;html=0;strokeColor=' + (failed ? '#C23932;dashed=1' : '#147B73') + ';',
    })
    const geom = append(edge, 'mxGeometry', { relative: 1, as: 'geometry' })
    if (l.bundle) {
      const [x, y] = points[l.a],
        [xx, yy] = points[l.b]
      const arr = append(geom, 'Array', { as: 'points' })
      append(arr, 'mxPoint', {
        x: (x + xx) / 2,
        y: (y + yy) / 2 + (site.fabric.links.find((e) => e.bundle === l.bundle).id === l.id ? -24 : 24),
      })
    }
  }
  return new XMLSerializer().serializeToString(doc)
}

const tiers = ['Edge', 'Core', 'Distribution', 'Access']

export default function Topology({ site }) {
  const graph = site.fabric
  const ref = useRef(),
    drag = useRef(null)
  const [layout, place] = useState({}),
    [choice, scenario] = useState(0),
    [selected, pick] = useState('SW1'),
    [tag, select] = useState(''),
    [inspect, show] = useState('')
  const items = Object.entries(graph.nodes)
  const rows = tiers.map((role) => items.filter(([, n]) => n.role === role)).filter((r) => r.length)
  const width = Math.max(910, Math.max(...rows.map((r) => r.length)) * (graph.mode === 'branch' ? 238 : 196)),
    height = rows.length * 139 + 90
  const points = {}
  rows.forEach((row, j) =>
    row.forEach(([key], i) => {
      const spread = row.length === 2 ? 0.6 : 1
      points[key] = layout[key] || [
        width * ((1 - spread) / 2 + (spread * (i + 0.5)) / row.length),
        98 + 139 * j,
      ]
    }),
  )
  const view = graph.cases[choice],
    path = view.paths[selected] || []
  const chosen = site.allocations.find((a) => String(a.vlan) === tag)
  const access = site.hardware.boxes.map((b) => ({
    name: 'SW' + b.id,
    number: b.ports.filter(
      (p) => !p.future && (!chosen || p.vlan === chosen.vlan || (p.kind === 'ap' && chosen.wifi)),
    ).length,
  }))
  const detail = graph.links.find((l) => l.id === inspect)
  const prefix = 'S' + site.index + '-' + view.key
  function coordinate(e) {
    const xy = ref.current.createSVGPoint()
    xy.x = e.clientX
    xy.y = e.clientY
    const q = xy.matrixTransform(ref.current.getScreenCTM().inverse())
    return [q.x, q.y]
  }
  return (
    <section className="topology">
      <div className="efields">
        <label>
          Failure scenario
          <select value={choice} onChange={(e) => scenario(+e.target.value)}>
            {graph.cases.map((c, i) => (
              <option key={i} value={i}>
                {i ? c.kind + ' ' + c.key + ' offline' : 'Normal operation'}
              </option>
            ))}
          </select>
        </label>
        <label>
          Trace access switch
          <select value={selected} onChange={(e) => pick(e.target.value)}>
            {access.map((a) => (
              <option key={a.name}>{a.name}</option>
            ))}
          </select>
        </label>
        <label>
          VLAN membership
          <select value={tag} onChange={(e) => select(e.target.value)}>
            <option value="">All active ports</option>
            {site.allocations.map((a) => (
              <option key={a.vlan} value={a.vlan}>
                {a.vlan} · {a.department}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="routebar" role="status">
        <strong>{path.length ? path.join(' → ') : selected + ' disconnected'}</strong>
        <span>
          {view.split
            ? 'VLAN partition · check both gateways'
            : view.unreachable.length
              ? 'Lost access · ' + view.unreachable.join(', ')
              : 'All access switches have a physical path'}
        </span>
      </div>
      <div className="drawing">
        <svg
          ref={ref}
          xmlns="http://www.w3.org/2000/svg"
          viewBox={'0 0 ' + width + ' ' + height}
          width={width}
          height={height}
          aria-label="Physical switching diagram"
          fontFamily="Arial, sans-serif"
          onPointerMove={(e) => {
            if (!drag.current) return
            const [x, y] = coordinate(e),
              d = drag.current
            place({
              ...layout,
              [d.key]: [
                Math.max(88, Math.min(width - 88, x - d.dx)),
                Math.max(84, Math.min(height - 39, y - d.dy)),
              ],
            })
          }}
          onPointerUp={() => (drag.current = null)}
          onPointerCancel={() => (drag.current = null)}
          onLostPointerCapture={() => (drag.current = null)}
        >
          <rect width="100%" height="100%" fill="#f5f9fa" />
          <text x="20" y="27" fontSize="14" fill="#193e46" fontWeight="700">
            {site.name} · {view.key} · {chosen ? 'VLAN ' + tag : 'All VLANs'}
          </text>
          <text x={width - 20} y="27" textAnchor="end" fontSize="12" fill="#4e6970">
            {path.join(' → ') || 'No path'} · Physical LAN only
          </text>
          {graph.links.map((l) => {
            const [x, y] = points[l.a],
              [xx, yy] = points[l.b]
            const broken = [l.a, l.b, l.id].includes(view.key)
            const active = path.some(
              (n, i) => (n === l.a && path[i + 1] === l.b) || (n === l.b && path[i + 1] === l.a),
            )
            const color = broken ? '#c63c33' : active ? '#008476' : '#849da6'
            const bend = l.bundle
              ? graph.links.find((e) => e.bundle === l.bundle).id === l.id
                ? -38
                : 38
              : 0
            const cx = (x + xx) / 2,
              cy = (y + yy) / 2
            const fraction =
              l.a.startsWith('SW') && !l.b.startsWith('SW')
                ? l.b.endsWith('1')
                  ? 0.39
                  : 0.61
                : l.a.startsWith('SW') && l.b.startsWith('SW')
                  ? 0.5
                  : l.a[0] === 'C' && l.b[0] === 'D' && l.a[1] !== l.b[1]
                    ? 0.32
                    : 0.5
            const labelX = x + (xx - x) * fraction,
              labelY = y + (yy - y) * fraction + bend / 2
            return (
              <g key={l.id} onClick={() => show(l.id)} style={{ cursor: 'pointer' }}>
                <title>
                  {l.id} · {l.a} {l.left} to {l.b} {l.right} · {l.media}
                </title>
                <path
                  d={['M', x, y, 'Q', cx, cy + bend, xx, yy].join(' ')}
                  fill="none"
                  stroke={color}
                  strokeWidth={active ? 4 : 2}
                  strokeDasharray={broken ? '5 5' : undefined}
                />
                <rect
                  x={labelX - 28}
                  y={labelY - 10}
                  width="56"
                  height="20"
                  rx="5"
                  fill="#fff"
                  stroke={color}
                />
                <text
                  x={labelX}
                  y={labelY + 4}
                  textAnchor="middle"
                  fontSize="11"
                  fill={broken ? '#a02c27' : '#173841'}
                >
                  {l.id} · {l.gbps}G
                </text>
              </g>
            )
          })}
          {items.map(([key, n]) => {
            const [x, y] = points[key],
              lost = view.key === key || view.unreachable.includes(key)
            const item = access.find((a) => a.name === key)
            return (
              <g
                key={key}
                transform={'translate(' + x + ' ' + y + ')'}
                style={{ cursor: 'grab', touchAction: 'none' }}
                onPointerDown={(e) => {
                  const [px, py] = coordinate(e)
                  drag.current = { key, dx: px - x, dy: py - y }
                  e.currentTarget.setPointerCapture(e.pointerId)
                  if (item) pick(key)
                }}
              >
                <title>
                  {n.model} · {n.ports} of {n.limit} planned uplink ports
                </title>
                <rect
                  x="-81"
                  y="-31"
                  width="162"
                  height="62"
                  rx="9"
                  fill={lost ? '#9f3a32' : path.includes(key) ? '#007467' : '#133c45'}
                  stroke={key === selected ? '#48d8bf' : 'none'}
                  strokeWidth="3"
                />
                <text x="-67" y="-10" fill="#fff" fontSize="15" fontWeight="700">
                  {key}
                </text>
                <text x="67" y="-10" fill="#def3ef" textAnchor="end" fontSize="11">
                  {lost ? 'OFFLINE' : n.role}
                </text>
                <text x="-67" y="8" fill="#fff" fontSize="11">
                  {n.model.slice(0, 24)}
                </text>
                {item ? (
                  <text x="-67" y="22" fontSize="10" fill="#dcf6f2">
                    {item.number} matching ports
                  </text>
                ) : (
                  <text x="-67" y="22" fontSize="10" fill="#dcf6f2">
                    {n.ports} LAN {n.ports === 1 ? 'link' : 'links'}
                  </text>
                )}
              </g>
            )
          })}
        </svg>
      </div>
      <p>
        {detail
          ? detail.id +
            ' · ' +
            detail.a +
            ' ' +
            detail.left +
            ' ↔ ' +
            detail.b +
            ' ' +
            detail.right +
            ' · ' +
            detail.media +
            ' ' +
            detail.bundle
          : 'Drag devices to rearrange. Select a link for port details. Green shows one possible gateway path. Red marks a failure.'}{' '}
        Port counts include AP trunks carrying the selected WLAN. The path follows physical connectivity.
      </p>
      <div className="erow">
        <button
          onClick={() =>
            save(new XMLSerializer().serializeToString(ref.current), prefix + '.svg', 'image/svg+xml')
          }
        >
          <Download />
          Save SVG
        </button>
        <button onClick={() => save(drawio(site, points, view), prefix + '.drawio', 'application/xml')}>
          <Download />
          Save draw.io
        </button>
        <button
          onClick={() => {
            place({})
            scenario(0)
            pick('SW1')
            select('')
            show('')
          }}
        >
          <RotateCcw />
          Reset diagram
        </button>
      </div>
    </section>
  )
}
