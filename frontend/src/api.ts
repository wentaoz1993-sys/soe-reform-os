import { useCallback, useEffect, useRef, useState } from 'react';
export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 20000);
  try {
    const response = await fetch(`/api${path}`, { method, headers: body === undefined ? undefined : {'Content-Type': 'application/json'}, body: body === undefined ? undefined : JSON.stringify(body), signal: controller.signal });
    if (response.status===401 && path!=="/auth/login") window.dispatchEvent(new Event("soe-session-expired"));
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(typeof error.detail === 'string' ? error.detail : `请求失败（${response.status}），请稍后重试`);
    }
    return response.status === 204 ? undefined as T : await response.json();
  } catch (e) {
    if (e instanceof Error && e.name === 'AbortError') throw new Error('请求超时，请检查后端服务并重试');
    if (e instanceof TypeError) throw new Error('无法连接后端服务，请确认 8000 端口服务已启动');
    throw e;
  } finally { window.clearTimeout(timeout); }
}
export function useApi<T>(path: string) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [version, setVersion] = useState(0);
  const request = useRef(0);
  const reload = useCallback(() => setVersion(v => v + 1), []);
  useEffect(() => {
    const id = ++request.current;
    setLoading(true); setError('');
    api<T>(path).then(value => { if (id === request.current) setData(value); }).catch(e => { if (id === request.current) setError(e.message); }).finally(() => { if (id === request.current) setLoading(false); });
    return () => { request.current++; };
  }, [path, version]);
  return { data, error, loading, reload };
}
export function query(values: Record<string, string | number>) { const p = new URLSearchParams(); Object.entries(values).forEach(([k,v]) => { if(v !== '') p.set(k,String(v)); }); return p.toString(); }
export function today() { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`; }
export function time(value: string) { return new Date(value).toLocaleString('zh-CN', {hour12: false}); }
export function number(value: number) { return value.toLocaleString('zh-CN', {maximumFractionDigits: 2}); }
export function pick<T extends object>(value: T, keys: (keyof T)[]) { return Object.fromEntries(keys.map(k => [k,value[k]])); }
