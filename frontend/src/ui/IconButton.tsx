import type { ButtonHTMLAttributes } from 'react'

import { cx } from './cx'
import { Icon, type IconName } from './Icon'

interface IconButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  icon: IconName
  /** Nombre accesible. Obligatorio: el botón no tiene texto. */
  label: string
  shape?: 'circle' | 'square'
  tone?: 'ghost' | 'solid'
  /** Lado en px. 44 como mínimo, por el objetivo táctil. */
  size?: number
}

export function IconButton({
  icon,
  label,
  shape = 'circle',
  tone = 'ghost',
  size = 44,
  className,
  ...props
}: IconButtonProps) {
  return (
    <button
      type="button"
      aria-label={label}
      className={cx('sa-iconbtn', `sa-iconbtn--${shape}`, `sa-iconbtn--${tone}`, className)}
      style={{ width: size, height: size }}
      {...props}
    >
      <Icon name={icon} size={18} />
    </button>
  )
}
