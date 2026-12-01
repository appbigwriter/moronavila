import { supabase } from './supabase';

export function getLocalApiBase() {
  if (typeof window === 'undefined') return '';
  // Mesma origem. No desenvolvimento o Vite repassa /api ao servidor (vite.config.ts).
  return '';
}

// Chamada ao servidor da propria aplicacao, com o token do usuario logado.
// As rotas administrativas do servidor exigem esse token (fase 1).
export async function apiFetch(path: string, init: RequestInit = {}, accessToken?: string) {
  let token = accessToken;
  if (!token) {
    const { data: { session } } = await supabase.auth.getSession();
    token = session?.access_token;
  }
  const headers = new Headers(init.headers || {});
  if (token) headers.set('Authorization', `Bearer ${token}`);
  return fetch(path, { ...init, headers });
}

export async function localApiFetch(path: string, init: RequestInit = {}) {
  const {
    data: { session },
  } = await supabase.auth.getSession();

  const headers = new Headers(init.headers || {});
  if (session?.access_token) {
    headers.set('Authorization', `Bearer ${session.access_token}`);
  }

  return fetch(`${getLocalApiBase()}${path}`, {
    ...init,
    headers,
  });
}
