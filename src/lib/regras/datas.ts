// Datas em texto AAAA-MM-DD, sem fuso: o calculo roda sempre ao meio-dia UTC.

export function somaDias(data: string, dias: number): string {
    const d = new Date(`${data}T12:00:00Z`);
    d.setUTCDate(d.getUTCDate() + dias);
    return d.toISOString().slice(0, 10);
}

export function diasNoMes(ano: number, mes: number): number {
    return new Date(Date.UTC(ano, mes, 0)).getUTCDate();
}

export function primeiroDiaDoMes(data: string): string {
    return `${data.slice(0, 7)}-01`;
}

export function mesAnterior(data: string): string {
    const [ano, mes] = data.split('-').map(Number);
    return new Date(Date.UTC(ano, mes - 2, 1)).toISOString().slice(0, 10);
}

export function mesSeguinte(data: string): string {
    const [ano, mes] = data.split('-').map(Number);
    return new Date(Date.UTC(ano, mes, 1)).toISOString().slice(0, 10);
}

function ehDiaUtil(data: string, feriados: ReadonlySet<string>): boolean {
    const dia = new Date(`${data}T12:00:00Z`).getUTCDay();
    return dia !== 0 && dia !== 6 && !feriados.has(data);
}

// Quinto dia util do mes (AAAA-MM-01 de entrada). Sabado e domingo nao contam;
// feriados entram pela lista (variavel FERIADOS no servidor), porque o sistema
// nao define calendario de feriados.
export function quintoDiaUtil(primeiroDia: string, feriados: Iterable<string> = []): string {
    const lista = new Set(feriados);
    let atual = primeiroDia;
    let contados = 0;
    for (let i = 0; i < 40; i++) {
        if (ehDiaUtil(atual, lista)) {
            contados++;
            if (contados === 5) return atual;
        }
        atual = somaDias(atual, 1);
    }
    throw new Error('Nao foi possivel achar o quinto dia util.');
}
