// Valores publicados no site (landing, regra 4 e chat) em 01/12/2026. Servem so
// para o administrador conferir o que cadastrou em rooms.price_one e price_two.
// O sistema cobra o que esta no banco, nunca estes numeros.

export interface PrecoDoSite {
    tipo: string;
    um: number;
    dois: number | null; // Apartamento: 1.700 para ate 2 pessoas, sem segundo valor
}

export const PRECOS_DO_SITE: PrecoDoSite[] = [
    { tipo: 'Quarto Individual', um: 800, dois: 1100 },
    { tipo: 'Suíte Independente', um: 900, dois: 1200 },
    { tipo: 'Studio MoronaVila', um: 1000, dois: 1350 },
    { tipo: 'Apartamento MoronaVila', um: 1700, dois: null }
];

// Diz com qual faixa do site os valores da unidade batem (ou nenhuma)
export function confereComOSite(priceOne: number | null | undefined, priceTwo: number | null | undefined): { confere: boolean; tipo: string | null } {
    const um = priceOne == null ? null : Number(priceOne);
    const dois = priceTwo == null ? null : Number(priceTwo);
    for (const faixa of PRECOS_DO_SITE) {
        if (um !== faixa.um) continue;
        // Apartamento cobra o mesmo valor para 1 ou 2: aceita price_two vazio ou igual a price_one
        const doisEsperado = faixa.dois ?? faixa.um;
        if (dois === doisEsperado || (faixa.dois === null && dois === null)) return { confere: true, tipo: faixa.tipo };
    }
    return { confere: false, tipo: null };
}
