import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { Link } from 'react-router'

import { cx } from './cx'
import { Icon, type IconName } from './Icon'

/**
 * - primary: blanco, sobre la noche.
 * - secondary: con borde, sobre la noche.
 * - deep: la acción principal dentro de una ventana blanca.
 * - line: la acción secundaria dentro de una ventana blanca.
 */
export type ButtonVariant = 'primary' | 'secondary' | 'deep' | 'line'

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant
  size?: 'md' | 'sm'
  icon?: IconName
  block?: boolean
  /** Si está, se renderiza como enlace de React Router en lugar de botón. */
  to?: string
  children: ReactNode
}

export function Button({
  variant = 'primary',
  size = 'md',
  icon,
  block,
  to,
  className,
  children,
  ...props
}: ButtonProps) {
  const classes = cx(
    'sa-btn',
    variant === 'line' ? 'line' : `sa-btn--${variant}`,
    `sa-btn--${size}`,
    block && 'sa-btn--block',
    className,
  )
  const content = (
    <>
      {icon && <Icon name={icon} />}
      {children}
    </>
  )
  if (to !== undefined) {
    return (
      <Link to={to} className={classes}>
        {content}
      </Link>
    )
  }
  return (
    <button type="button" className={classes} {...props}>
      {content}
    </button>
  )
}
