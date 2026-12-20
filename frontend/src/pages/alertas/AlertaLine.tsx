import type { UnfulfillableLine } from '../../api/types'
import { Button } from '../../ui/Button'

const labelStyle = { fontSize: 12, lineHeight: '16px', color: 'var(--window-ink-muted)' } as const
const valueStyle = { font: '500 26px/32px var(--font-display)' } as const

export function AlertaLine({ line }: { line: UnfulfillableLine }) {
  return (
    <div
      style={{
        display: 'flex',
        flexWrap: 'wrap',
        alignItems: 'center',
        gap: '16px 28px',
        padding: '16px 18px',
        borderRadius: 12,
        background: 'var(--window-row)',
      }}
    >
      <div style={{ flex: '999 1 260px' }}>
        <b style={{ display: 'block', fontWeight: 600 }}>{line.title ?? line.sku}</b>
        <span style={{ fontSize: 13, lineHeight: '18px', color: 'var(--window-ink-muted)' }}>
          SKU {line.sku}
        </span>
      </div>
      <dl style={{ display: 'flex', gap: 28 }}>
        <div>
          <dt style={labelStyle}>Vendidas</dt>
          <dd style={valueStyle}>{line.requested}</dd>
        </div>
        <div>
          <dt style={labelStyle}>En depósito</dt>
          <dd style={valueStyle}>{line.available}</dd>
        </div>
      </dl>
      {/* The hidden suffix tells apart the links when an order has several lines. */}
      <Button variant="line" size="sm" to="/stock">
        Ver stock <span className="visually-hidden">de {line.sku}</span>
      </Button>
    </div>
  )
}
