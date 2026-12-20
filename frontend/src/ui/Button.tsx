import type { AnchorHTMLAttributes, ButtonHTMLAttributes, ReactNode } from 'react'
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

interface CommonProps {
  variant?: ButtonVariant
  size?: 'md' | 'sm'
  icon?: IconName
  block?: boolean
  children: ReactNode
}

/** Con `to` se renderiza como enlace de React Router; sin `to`, como botón. */
type ButtonProps = CommonProps &
  (
    | ({ to?: undefined } & ButtonHTMLAttributes<HTMLButtonElement>)
    | ({ to: string } & Omit<AnchorHTMLAttributes<HTMLAnchorElement>, 'href'>)
  )

export function Button({
  variant = 'primary',
  size = 'md',
  icon,
  block,
  className,
  children,
  ...rest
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
  if (rest.to !== undefined) {
    return (
      <Link {...rest} className={classes}>
        {content}
      </Link>
    )
  }
  return (
    <button type="button" {...rest} className={classes}>
      {content}
    </button>
  )
}
