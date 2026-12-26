import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { api } from '../api/client'

export const useMeta = () => useQuery({ queryKey: ['meta'], queryFn: api.meta, staleTime: Infinity })
/** The value once it has stopped changing, so that dragging a slider asks the server only once. */
export function useSettled<T>(value: T, ms = 450): T {
  const [v, set] = useState(value)
  const key = JSON.stringify(value)
  useEffect(() => { const t = setTimeout(() => set(value), ms); return () => clearTimeout(t) }, [key, ms]) // eslint-disable-line react-hooks/exhaustive-deps
  return v
}
export const pct = (x: number, d = 0) => `${(100 * x).toFixed(d)}%`
