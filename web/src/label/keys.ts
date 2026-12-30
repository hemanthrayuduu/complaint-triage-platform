export const PRODUCTS = [
  { id: 'card', name: 'Card' },
  { id: 'checking_savings', name: 'Checking or savings' },
  { id: 'credit_reporting', name: 'Credit reporting' },
  { id: 'debt_collection', name: 'Debt collection' },
  { id: 'money_transfer', name: 'Money transfer or crypto' },
  { id: 'mortgage', name: 'Mortgage' },
  { id: 'personal_loan', name: 'Personal loan' },
  { id: 'student_loan', name: 'Student loan' },
  { id: 'vehicle_loan', name: 'Vehicle loan' },
] as const

/** `undefined` means nothing is picked yet. `null` means the text does not say which product it is. */
export type Draft = { product: string | null | undefined; risky: boolean }
export type Suggestion = { product: string | null; risky: boolean }
export type Pressed = { draft: Draft; action?: 'save' | 'undo' }

export const start = (suggestion: Suggestion | null): Draft => suggestion ?? { product: undefined, risky: false }

export function press(draft: Draft, key: string): Pressed {
  if (key === '0') return { draft: { ...draft, product: null } }
  if (/^[1-9]$/.test(key)) return { draft: { ...draft, product: PRODUCTS[Number(key) - 1]!.id } }
  switch (key.toLowerCase()) {
    case 'r':
      return { draft: { ...draft, risky: !draft.risky } }
    case 'enter':
      return draft.product === undefined ? { draft } : { draft, action: 'save' }
    case 'u':
      return { draft, action: 'undo' }
  }
  return { draft }
}
