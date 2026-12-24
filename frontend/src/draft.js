export function isUnsaved({ doc, record, text = '', example }) {
  return doc ? !record : !!text.trim() && text !== example
}

export function reviewActions(role, status, own) {
  if (role === 'reviewer' && status === 'IN REVIEW' && !own) return ['approve', 'return']
  if (role !== 'engineer') return []
  if (status === 'DRAFT') return ['submit']
  return status === 'IN REVIEW' && own ? ['withdraw'] : []
}
