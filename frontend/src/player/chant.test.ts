import { describe, expect, it } from 'vitest'
import { PackError } from '../data/errors'
import { alignmentProblem, errorText } from './chantErrors'
import { shortcutAllowed } from './helpers'

describe('chant errors', () => {
  it('names the data file once', () => {
    const named = new PackError('PACK_MISSING', 'Data file FIXTURE.slpk is missing.', { file: 'FIXTURE.slpk' })
    expect(errorText(named)).toBe('Data file FIXTURE.slpk is missing.')
    const unnamed = new PackError('IO', 'read failed', { file: 'FIXTURE.slpk' })
    expect(errorText(unnamed)).toBe('read failed (file: FIXTURE.slpk)')
    expect(errorText(new Error('x'))).toBe('x')
    expect(errorText('y')).toBe('y')
  })
  it('reports a broken alignment but not an absent one', () => {
    expect(alignmentProblem(new PackError('NOT_IN_DATA', 'no'))).toBeNull()
    expect(alignmentProblem(new Error('404 Not Found'))).toBeNull()
    expect(alignmentProblem(new PackError('PACK_CORRUPT', 'bad', { file: 'FIXTURE.slpk' }))).toContain('FIXTURE.slpk')
  })
})

describe('player shortcuts', () => {
  it('stays out of text fields', () => {
    expect(shortcutAllowed('r', { tagName: 'TEXTAREA' })).toBe(false)
    expect(shortcutAllowed(' ', { tagName: 'INPUT', type: 'text' })).toBe(false)
    expect(shortcutAllowed('r', { tagName: 'DIV', isContentEditable: true })).toBe(false)
    expect(shortcutAllowed(' ', { tagName: 'INPUT', type: 'range' })).toBe(true)
    expect(shortcutAllowed(' ', null)).toBe(true)
  })
  it('leaves Space to buttons and links outside the player', () => {
    for (const tagName of ['BUTTON', 'A', 'SUMMARY']) {
      expect(shortcutAllowed(' ', { tagName })).toBe(false)
      expect(shortcutAllowed(' ', { tagName, inPlayer: true })).toBe(true)
      expect(shortcutAllowed('ArrowLeft', { tagName })).toBe(true)
    }
  })
})
