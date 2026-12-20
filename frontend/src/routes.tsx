import type { RouteObject } from 'react-router'

import { Layout } from './Layout'
import { AlertasPage } from './pages/alertas/AlertasPage'
import { ColaPage } from './pages/cola/ColaPage'
import { OrdenesPage } from './pages/ordenes/OrdenesPage'
import { StockPage } from './pages/stock/StockPage'

export const routes: RouteObject[] = [
  {
    element: <Layout />,
    children: [
      { path: '/', element: <ColaPage /> },
      { path: '/stock', element: <StockPage /> },
      { path: '/ordenes', element: <OrdenesPage /> },
      { path: '/alertas', element: <AlertasPage /> },
    ],
  },
]
