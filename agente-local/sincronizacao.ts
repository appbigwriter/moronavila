// Logica pura do agente local (US-053): o que fazer para a biblioteca de rostos
// ficar igual a lista do sistema. Sem rede e sem disco, para testar.

export interface PessoaRemota {
    id: string;
    tipo: 'morador' | 'visitante';
    nome: string;
    atualizadoEm?: string | null;
    foto: string;
}

export interface PessoaLocal {
    atualizadoEm: string | null;
}

export interface PlanoDeSincronizacao {
    adicionar: PessoaRemota[];
    atualizar: PessoaRemota[];
    remover: string[];
}

// Visitante nao tem data de atualizacao: a foto vale pelo dia (lista traz so quem visita hoje).
export function calculaSincronizacao(remotas: PessoaRemota[], locais: Record<string, PessoaLocal>): PlanoDeSincronizacao {
    const plano: PlanoDeSincronizacao = { adicionar: [], atualizar: [], remover: [] };
    const idsRemotos = new Set<string>();
    for (const pessoa of remotas) {
        idsRemotos.add(pessoa.id);
        const local = locais[pessoa.id];
        if (!local) plano.adicionar.push(pessoa);
        else if ((pessoa.atualizadoEm || null) !== local.atualizadoEm) plano.atualizar.push(pessoa);
    }
    for (const id of Object.keys(locais)) {
        if (!idsRemotos.has(id)) plano.remover.push(id);
    }
    return plano;
}

// Resposta vazia ou quebrada nunca apaga a biblioteca inteira: o agente so aplica
// remocoes se a lista veio valida (campo "pessoas" e um array).
export function listaRemotaValida(corpo: unknown): corpo is { pessoas: PessoaRemota[] } {
    return !!corpo && typeof corpo === 'object' && Array.isArray((corpo as any).pessoas);
}
