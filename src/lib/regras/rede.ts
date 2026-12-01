// Regras de rede compartilhadas entre o servidor e os testes (US-036, US-085).

export function normalizaMac(valor: unknown): string | null {
    const limpo = String(valor || '').toLowerCase().replace(/[^0-9a-f]/g, '');
    if (limpo.length !== 12) return null;
    return limpo.match(/.{2}/g)!.join(':');
}

export type ListaDeRede = 'liberados' | 'suspensos' | 'bloqueados' | 'visitantes';

// Estado do aparelho na rede, a partir do aparelho e do dono (US-036).
// Ainda sem carencia: depende de P-2 e P-9.
export function estadoDeRede(
    dispositivo: { status?: string | null },
    morador: { habilitado?: boolean | null; internet_active?: boolean | null } | undefined
): Exclude<ListaDeRede, 'visitantes'> | null {
    if (!morador) return null;
    if (dispositivo.status === 'Bloqueado') return 'bloqueados';
    if (morador.habilitado === false) return 'bloqueados';
    if (dispositivo.status !== 'Ativo') return null;
    return morador.internet_active === true ? 'liberados' : 'suspensos';
}
