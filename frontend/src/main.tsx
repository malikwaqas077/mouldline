import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createHashRouter, Navigate, RouterProvider } from 'react-router-dom'
import { Layout } from './components/Layout'
import './index.css'
import { CameraPage } from './pages/Camera'
import { ControlPage } from './pages/Control'
import { LimitsPage } from './pages/Limits'
import { LinePage } from './pages/Line'
import { PaintPage } from './pages/Paint'
import { StackingPage } from './pages/Stacking'

const qc = new QueryClient({ defaultOptions: { queries: { staleTime: 5_000, refetchOnWindowFocus: false, retry: false } } })
const router = createHashRouter([{
  element: <Layout />,
  children: [
    { path: '/paint', element: <PaintPage /> },
    { path: '/camera', element: <CameraPage /> },
    { path: '/control', element: <ControlPage /> },
    { path: '/stacking', element: <StackingPage /> },
    { path: '/line', element: <LinePage /> },
    { path: '/limits', element: <LimitsPage /> },
    { path: '*', element: <Navigate to="/paint" replace /> },
  ],
}])

createRoot(document.getElementById('root')!).render(<StrictMode><QueryClientProvider client={qc}><RouterProvider router={router} /></QueryClientProvider></StrictMode>)
