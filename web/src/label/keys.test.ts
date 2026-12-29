import { describe, expect, it } from 'vitest'
import { press, start, type Draft } from './keys'

const empty: Draft = { product: undefined, risky: false }

describe('labeling with the keyboard', () => {
  it('picks a product by its number', () => {
    expect(press(empty, '6')).toEqual({ draft: { product: 'mortgage', risky: false } })
  })

  it('has 0 for "the text does not say"', () => {
    expect(press(empty, '0')).toEqual({ draft: { product: null, risky: false } })
  })

  it('switches risky on and off with R', () => {
    const on = press(empty, 'r').draft
    expect(on.risky).toBe(true)
    expect(press(on, 'R').draft.risky).toBe(false)
  })

  it('saves with Enter once a product is picked', () => {
    expect(press({ product: 'card', risky: true }, 'Enter')).toEqual({
      draft: { product: 'card', risky: true },
      action: 'save',
    })
  })

  it('does not save before a product is picked', () => {
    expect(press(empty, 'Enter')).toEqual({ draft: empty })
  })

  it('goes back with U', () => {
    expect(press(empty, 'u').action).toBe('undo')
  })

  it('leaves everything alone for any other key', () => {
    expect(press(empty, 'x')).toEqual({ draft: empty })
  })
})

describe('a new complaint', () => {
  it('starts empty when it is blind', () => {
    expect(start(null)).toEqual(empty)
  })

  it('starts with the suggestion when there is one', () => {
    expect(start({ product: 'card', risky: true })).toEqual({ product: 'card', risky: true })
  })
})
