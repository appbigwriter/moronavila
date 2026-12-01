// Fila em disco do agente local (US-053). Cada evento e uma linha JSON no arquivo.
// Se a internet cair, os eventos ficam no disco e seguem na ordem quando ela voltar.

import fs from 'fs';
import path from 'path';

export interface EventoNaFila {
    rota: '/api/seguranca/acessos' | '/api/seguranca/presenca';
    corpo: Record<string, unknown>;
}

export class FilaEmDisco {
    constructor(private readonly arquivo: string) {
        fs.mkdirSync(path.dirname(arquivo), { recursive: true });
    }

    adiciona(evento: EventoNaFila): void {
        fs.appendFileSync(this.arquivo, JSON.stringify(evento) + '\n', 'utf-8');
    }

    pendentes(): EventoNaFila[] {
        if (!fs.existsSync(this.arquivo)) return [];
        const eventos: EventoNaFila[] = [];
        for (const linha of fs.readFileSync(this.arquivo, 'utf-8').split('\n')) {
            if (!linha.trim()) continue;
            try { eventos.push(JSON.parse(linha)); } catch { /* linha quebrada por queda de energia: ignora */ }
        }
        return eventos;
    }

    // Reescreve a fila com o que sobrou depois do envio
    substitui(restantes: EventoNaFila[]): void {
        const temporario = `${this.arquivo}.tmp`;
        fs.writeFileSync(temporario, restantes.map((e) => JSON.stringify(e)).join('\n') + (restantes.length ? '\n' : ''), 'utf-8');
        fs.renameSync(temporario, this.arquivo);
    }
}

// Envia na ordem. Para no primeiro erro (rede caiu ou servidor recusou por erro 5xx) e devolve o
// que ficou. Recusa 4xx (evento invalido) descarta o evento, senao ele travaria a fila para sempre.
export async function enviaFila(
    fila: FilaEmDisco,
    envia: (evento: EventoNaFila) => Promise<{ ok: boolean; status: number }>,
    limite = 200
): Promise<{ enviados: number; descartados: number; restantes: number }> {
    const todos = fila.pendentes();
    let enviados = 0;
    let descartados = 0;
    let i = 0;
    for (; i < todos.length && i < limite; i++) {
        let resposta: { ok: boolean; status: number };
        try { resposta = await envia(todos[i]); } catch { break; }
        if (resposta.ok) enviados++;
        else if (resposta.status >= 400 && resposta.status < 500 && resposta.status !== 429) descartados++;
        else break;
    }
    fila.substitui(todos.slice(i));
    return { enviados, descartados, restantes: todos.length - i };
}
