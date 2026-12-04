// Client HTTP minimal : jeton en sessionStorage, erreurs normalisées { code, params }.
const BASE: string = (import.meta as any).env?.VITE_API_URL ?? '/api/v1';
const KEY = 'fs_token';

let token: string | null = typeof sessionStorage !== 'undefined' ? sessionStorage.getItem(KEY) : null;
let onUnauthorized: (code: string) => void = () => {};

export const setToken = (t: string | null) => {
  token = t;
  if (t) sessionStorage.setItem(KEY, t);
  else sessionStorage.removeItem(KEY);
};
export const getToken = () => token;
export const setUnauthorizedHandler = (fn: (code: string) => void) => (onUnauthorized = fn);

export class ApiError extends Error {
  status: number;
  code: string;
  params: Record<string, any>;
  fields: { field: string; type: string }[];
  constructor(status: number, code: string, params: any = {}, fields: any[] = []) {
    super(code);
    this.status = status;
    this.code = code;
    this.params = params || {};
    this.fields = fields || [];
  }
}

type Opts = { method?: string; body?: any; params?: Record<string, any>; form?: FormData; silent401?: boolean };

export function qs(params?: Record<string, any>): string {
  if (!params) return '';
  const u = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v === undefined || v === null || v === '') return;
    if (Array.isArray(v)) v.forEach((x) => u.append(k, String(x)));
    else u.append(k, String(v));
  });
  const s = u.toString();
  return s ? `?${s}` : '';
}

async function request(path: string, o: Opts = {}): Promise<Response> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (token) headers.Authorization = `Bearer ${token}`;
  let body: BodyInit | undefined;
  if (o.form) body = o.form;
  else if (o.body !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(o.body);
  }
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}${qs(o.params)}`, { method: o.method ?? 'GET', headers, body });
  } catch {
    throw new ApiError(0, 'network_error');
  }
  if (!res.ok) {
    let err: any = {};
    try {
      err = (await res.json()).error ?? {};
    } catch {
      /* corps non JSON */
    }
    const e = new ApiError(res.status, err.code ?? 'http_error', err.params, err.fields);
    if (res.status === 401 && !o.silent401 && token) onUnauthorized(e.code);
    throw e;
  }
  return res;
}

export async function api<T = any>(path: string, o: Opts = {}): Promise<T> {
  const res = await request(path, o);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export async function download(path: string, params: Record<string, any>, filename: string) {
  const res = await request(path, { params });
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
