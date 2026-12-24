import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import App from './App'

describe('App M0 shell', () => {
  it('renders the Harf tagline and accessible heading', () => {
    render(<App />)
    expect(
      screen.getByRole('heading', { name: 'One language. Three scripts.' }),
    ).toBeInTheDocument()
  })

  it('preserves Urdu, Devanagari, and Roman script marks with proper directionality', () => {
    render(<App />)

    const urdu = screen.getByText('حرف')
    const devanagari = screen.getByText('हर्फ़')
    const roman = screen.getByText('Harf')

    expect(urdu).toHaveAttribute('dir', 'rtl')
    expect(urdu).toHaveAttribute('lang', 'ur')
    expect(devanagari).toHaveAttribute('dir', 'ltr')
    expect(roman).toHaveAttribute('dir', 'ltr')
  })
})
