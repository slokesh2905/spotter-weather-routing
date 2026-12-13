import type { LevelName } from '../api/types'
import { LEVEL_COLORS } from '../lib/risk'

const bands = [
  ['Wind mph', '<25', '25–34', '35–44', '45–54', '≥55'],
  ['Rain in/hr', '<0.10', '0.10–0.25', '0.25–0.50', '0.50–1.00', '>1.00'],
  ['Snow in/hr', '<0.5', '0.5–1.0', '1.0–2.0', '2.0–3.0', '>3.0'],
]
const headings: [LevelName, string][] = [
  ['low', 'Low'], ['moderate', 'Mod.'], ['high', 'High'], ['severe', 'Severe'], ['no_travel', 'No Travel'],
]

export function RiskGuide() {
  return (
    <details className="risk-guide">
      <summary className="press">How risk is scored</summary>
      <div className="px-3.5 pt-1 pb-3.5 text-label text-white/85">
        <table>
          <thead><tr><th />{headings.map(([level, label]) => (
            <th key={level} scope="col" style={{ borderTopColor: LEVEL_COLORS[level] }}>{label}</th>
          ))}</tr></thead>
          <tbody>{bands.map(([name, ...values]) => (
            <tr key={name}><th scope="row">{name}</th>{values.map(value => <td key={value}>{value}</td>)}</tr>
          ))}</tbody>
        </table>
        <h2 className="text-caption tracking-section font-bold uppercase mb-2">Load rules</h2>
        <ul className="list-disc pl-4 space-y-1">
          <li>Wind ≥55 mph → No Travel for any load</li>
          <li>Wind 45–54 mph with load &gt;30,000 lb → No Travel</li>
          <li>Wind 35–44 mph with load &gt;40,000 lb → Severe</li>
        </ul>
      </div>
    </details>
  )
}
