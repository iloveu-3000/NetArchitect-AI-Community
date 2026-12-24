import test from 'node:test'
import assert from 'node:assert/strict'
import { reviewActions, isUnsaved } from './src/draft.js'

test('independent reviewer can approve only a submitted revision', () => {
  assert.deepEqual(reviewActions('reviewer', 'IN REVIEW', false), ['approve', 'return'])
  assert.deepEqual(reviewActions('reviewer', 'IN REVIEW', true), [])
  assert.deepEqual(reviewActions('engineer', 'IN REVIEW', true), ['withdraw'])
  assert.deepEqual(reviewActions('engineer', 'APPROVED', true), [])
})
test('unsaved work is protected while examples and saved records are safe', () => {
  assert.equal(isUnsaved({ doc: {} }), true)
  assert.equal(isUnsaved({ text: 'North office', example: 'Example' }), true)
  assert.equal(isUnsaved({ text: 'Example', example: 'Example' }), false)
  assert.equal(isUnsaved({ doc: {}, record: {} }), false)
})
