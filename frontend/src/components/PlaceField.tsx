import { useEffect, useRef, useState } from 'react'
import { SearchBox } from '@mapbox/search-js-react'
import type { Place } from '../api/types'

export interface PlaceInput {
  text: string
  place?: Place
}

const token = import.meta.env.VITE_MAPBOX_TOKEN ?? ''
const options = { country: 'us', limit: 5, language: 'en' }
const theme = {
  variables: {
    fontFamily: 'var(--font-sans)', unit: 'var(--text-body)', colorText: '#fff',
    colorPrimary: 'var(--color-action)', colorSecondary: '#c5d4da',
    colorBackground: 'var(--color-menu)', colorBackgroundHover: '#20545f',
    colorBackgroundActive: '#20545f', borderRadius: 'var(--radius-panel)',
    boxShadow: 'var(--shadow-menu)', curve: 'var(--ease-out)',
  },
  cssText: `
    .SearchBox { height: 2.75rem; background: transparent; box-shadow: none; border: 0; }
    .SearchIcon { display: none; }
    .Input, .Input:focus { height: 2.75rem; padding-left: 0.75rem; color: white; font: inherit; font-size: 1rem; border: 0; outline: none; background: transparent; }
    .SearchBox button { min-width: 2.75rem; min-height: 2.75rem; }
    .Input::placeholder { color: rgb(255 255 255 / 58%); }
    .Results { padding: 0.25rem; border: 1px solid var(--color-field-border); }
    .Suggestion { min-height: 2.75rem; border-radius: var(--radius-option); }
    .SuggestionName, .SuggestionDesc { display: inline; }
    .SuggestionName { color: var(--color-action); font-weight: 800; }
    .SuggestionDesc:not(:empty)::before { content: ', '; }
  `,
}

interface Props {
  label: 'Origin' | 'Destination'
  value: PlaceInput
  onChange(value: PlaceInput): void
}

export function PlaceField({ label, value, onChange }: Props) {
  const wrapper = useRef<HTMLDivElement>(null)
  const [touched, setTouched] = useState(false)
  const [searchFailed, setSearchFailed] = useState(false)
  const id = label.toLowerCase()
  const invalid = touched && !value.place
  let message = invalid ? `Choose ${label === 'Origin' ? 'an origin' : 'a destination'} from the list` : ''
  if (value.text && !value.place && (searchFailed || !token)) message = 'Address search is unavailable.'

  // SearchBox exposes its native input on the custom element, outside React's label props.
  useEffect(() => {
    const box = wrapper.current?.querySelector<HTMLElement & { input: HTMLInputElement }>('mapbox-search-box')
    if (!box?.input) return
    box.input.id = id
    box.input.setAttribute('aria-labelledby', `${id}-label`)
    box.input.setAttribute('aria-invalid', String(invalid))
    box.input.setAttribute('aria-describedby', `${id}-message`)
  }, [id, label, invalid])

  return (
    <div className="trip-field" ref={wrapper}>
      <label id={`${id}-label`} className="field-label" htmlFor={id}>{label}</label>
      <div className="place-control" data-invalid={invalid}>
        <SearchBox accessToken={token} options={options} theme={theme}
          value={value.text} placeholder="City, state or address"
          interceptSearch={text => token ? text : ''}
          onBlur={() => setTouched(true)}
          onChange={text => { setSearchFailed(false); onChange({ text }) }}
          onClear={() => { setSearchFailed(false); onChange({ text: '' }) }}
          onSuggestError={() => setSearchFailed(true)}
          onRetrieve={({ features }) => {
            const feature = features[0]
            if (!feature) return
            const [lon, lat] = feature.geometry.coordinates
            const { name, full_address, context } = feature.properties
            const text = full_address || [name, context.region?.region_code].filter(Boolean).join(', ')
            setSearchFailed(false)
            onChange({ text, place: { lon, lat, label: text } })
          }}
        />
      </div>
      <div id={`${id}-message`} className="field-message" aria-live="polite">{message}</div>
    </div>
  )
}
