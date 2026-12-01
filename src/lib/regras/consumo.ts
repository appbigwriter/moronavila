// Consumo de energia e agua (US-072, US-074, US-075, US-078). Funcoes puras.

// Consumo a partir de leituras acumuladas, em ordem de data. Acumulado que
// diminui (medidor trocado ou zerado) vira novo ponto de partida: o valor
// lido depois da queda conta como consumo desde zero.
export function consumoDasLeituras(leituras: number[]): number {
    let total = 0;
    for (let i = 1; i < leituras.length; i++) {
        total += leituras[i] >= leituras[i - 1] ? leituras[i] - leituras[i - 1] : leituras[i];
    }
    return Math.round(total * 1000) / 1000;
}

export interface LeituraDoDia {
    lidoEm: string;      // ISO
    acumulado: number;
}

// Consumo por dia (AAAA-MM-DD) a partir das leituras de um periodo. A primeira
// leitura do periodo so serve de ponto de partida, sem consumo proprio.
export function consumoPorDia(leituras: LeituraDoDia[], fusoEmHoras = -3): Record<string, number> {
    const ordenadas = [...leituras].sort((a, b) => a.lidoEm.localeCompare(b.lidoEm));
    const porDia: Record<string, number> = {};
    for (let i = 1; i < ordenadas.length; i++) {
        const anterior = ordenadas[i - 1].acumulado;
        const atual = ordenadas[i].acumulado;
        const delta = atual >= anterior ? atual - anterior : atual;
        const local = new Date(new Date(ordenadas[i].lidoEm).getTime() + fusoEmHoras * 3600 * 1000);
        const dia = local.toISOString().slice(0, 10);
        porDia[dia] = Math.round(((porDia[dia] || 0) + delta) * 1000) / 1000;
    }
    return porDia;
}

// Aviso de consumo fora do normal: o mes atual passa em mais de 50% a media
// dos meses fechados (minimo de 2 meses de historico). O fator e so um limite
// de alerta, nao um valor cobrado.
export function avisoDeConsumo(atual: number, historico: number[], fator = 1.5): { foraDoNormal: boolean; media: number | null } {
    const base = historico.filter((v) => Number.isFinite(v) && v > 0);
    if (base.length < 2) return { foraDoNormal: false, media: null };
    const media = base.reduce((soma, v) => soma + v, 0) / base.length;
    return { foraDoNormal: atual > media * fator, media: Math.round(media * 1000) / 1000 };
}

export function valorDoConsumo(consumo: number, tarifa: number): number {
    return Math.round((consumo * tarifa + Number.EPSILON) * 100) / 100;
}
