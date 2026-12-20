import { Link, NavLink } from 'react-router'

import { useDispatchQueue } from '../api/dispatch'
import { useUnfulfillableOrders } from '../api/unfulfillable'
import logo from '../assets/samurai-logo-fondo-claro.png'
import { cx } from './cx'

/** Navegación con la cantidad real de la cola y de alertas. Sin fecha ni hora. */
export function AppNav() {
  const queue = useDispatchQueue()
  const alerts = useUnfulfillableOrders()
  const alertCount = alerts.data?.total

  return (
    <header className="sa-nav">
      <Link className="sa-nav__logo" to="/">
        <img src={logo} alt="SamurAI" />
      </Link>
      <nav aria-label="Secciones" style={{ flex: '1 1 auto' }}>
        <NavLink to="/" end>
          Cola <span className="count">{queue.data?.total ?? '–'}</span>
        </NavLink>
        <NavLink to="/stock">Stock</NavLink>
        <NavLink to="/ordenes">Órdenes</NavLink>
        <NavLink to="/alertas">
          Alertas{' '}
          <span className={cx('count', alertCount !== undefined && alertCount > 0 && 'count--bad')}>
            {alertCount ?? '–'}
          </span>
        </NavLink>
      </nav>
    </header>
  )
}
