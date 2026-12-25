export function matchEvidence(report, plan, branch) {
  if (
    !report ||
    report.design !== plan.simulation.design ||
    report.branch !== branch ||
    !plan.simulation.lab_branches.includes(branch) ||
    report.topology !== 'hub-to-branch'
  )
    throw Error('Choose the report for this design, software version and branch.')
  const [main, backup] = plan.links.filter((l) => l.spoke === branch)
  const ip = plan.sites[0].transit.split('/')[0].split('.')
  ip[3] = String(Number(ip[3]) + 2)
  const checks = report.checks
  const bird = report.engine === 'BIRD'
  const found = (state, family, field, value) =>
    checks.some((c) => c?.passed === true && c.state === state && c.family === family && c[field] === value)
  if (
    (!bird && report.engine !== 'FRRouting') ||
    !Array.isArray(checks) ||
    checks.length !== (bird ? 8 : 5) ||
    ![main, backup].every((l) => found('peer', 6, 'network', l.v6.prefix)) ||
    !['primary', 'withdrawn', 'restored'].every(
      (state) =>
        found(state, 4, 'via', state === 'withdrawn' ? ip.join('.') : main.right) &&
        (!bird || found(state, 6, 'device', state === 'withdrawn' ? 'localpair' : 'officewan')),
    )
  )
    throw Error('The lab report is incomplete or its forwarding paths differ.')
  return true
}
