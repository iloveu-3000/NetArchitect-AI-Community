import test from 'node:test'
import assert from 'node:assert/strict'
import { matchEvidence } from './src/evidence.js'

test('match both routes and reject stale, missing or contradictory probe evidence', () => {
  const plan = {
    simulation: { design: 'test', lab_branches: [2] },
    sites: [{ transit: '10.1.1.4/30' }],
    links: [
      { spoke: 2, right: '10.1.2.2', v6: { prefix: 'p' } },
      { spoke: 2, v6: { prefix: 'q' } },
    ],
  }
  const report = {
    engine: 'FRRouting',
    topology: 'hub-to-branch',
    branch: 2,
    design: 'test',
    checks: [
      ...['p', 'q'].map((network) => ({ state: 'peer', family: 6, network, passed: true })),
      ...['primary', 'withdrawn', 'restored'].map((state) => ({
        state,
        family: 4,
        via: state === 'withdrawn' ? '10.1.1.6' : '10.1.2.2',
        passed: true,
      })),
    ],
  }
  assert.ok(matchEvidence(report, plan, 2))
  for (const change of [
    { design: 'stale' },
    { engine: 'BIRD' },
    { branch: 3 },
    { checks: report.checks.slice(1) },
  ])
    assert.throws(() => matchEvidence({ ...report, ...change }, plan, 2))
  report.checks[3].via = '10.1.1.7'
  assert.throws(() => matchEvidence(report, plan, 2))
})
