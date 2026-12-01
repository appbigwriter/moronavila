// Calculo das faturas (US-017, US-018, US-023, US-033). Funcoes puras: o
// servidor passa os dados lidos do banco e grava o resultado. Nenhum valor e
// definido aqui: precos, caucao e taxas chegam como entrada.

import { diasNoMes, primeiroDiaDoMes, quintoDiaUtil } from './datas';

export type TipoDeItem =
    | 'aluguel' | 'caucao' | 'ajuste' | 'multa' | 'dano'
    | 'energia' | 'agua' | 'rateio_areas' | 'limpeza';

export interface ItemDeFatura {
    tipo: TipoDeItem;
    descricao: string;
    quantidade: number;
    valor_unitario: number | null;
    valor: number;
    detalhes: Record<string, unknown>;
}

export function arredonda(valor: number): number {
    return Math.round((valor + Number.EPSILON) * 100) / 100;
}

export function somaItens(itens: ItemDeFatura[]): number {
    return arredonda(itens.reduce((total, item) => total + item.valor, 0));
}

export interface PrecosDaUnidade {
    price_one: number | null;
    price_two: number | null;
}

// RF-23: o valor depende de quantos moradores ativos a unidade tem no dia da emissao
export function valorDaUnidade(unidade: PrecosDaUnidade, moradoresAtivos: number): number {
    const preco = moradoresAtivos >= 2 ? unidade.price_two : unidade.price_one;
    if (preco == null || !Number.isFinite(Number(preco)) || Number(preco) <= 0) {
        throw new Error(moradoresAtivos >= 2 ? 'Unidade sem price_two.' : 'Unidade sem price_one.');
    }
    return arredonda(Number(preco));
}

// RF-24: o segundo entra no meio do mes e paga a diferenca (price_two - price_one)
// proporcional aos dias que faltam, com minimo de 15 dias (base do mes real).
export function ajusteDoSegundoMorador(
    unidade: PrecosDaUnidade,
    dataEntrada: string,
    minimoDeDias = 15
): { valor: number; diasCobrados: number; diasDoMes: number } {
    const um = valorDaUnidade(unidade, 1);
    const dois = valorDaUnidade(unidade, 2);
    const [ano, mes, dia] = dataEntrada.split('-').map(Number);
    const diasDoMes = diasNoMes(ano, mes);
    const restantes = Math.max(1, diasDoMes - dia + 1);
    const diasCobrados = Math.min(Math.max(restantes, minimoDeDias), diasDoMes);
    const diferenca = Math.max(0, dois - um);
    return { valor: arredonda((diferenca * diasCobrados) / diasDoMes), diasCobrados, diasDoMes };
}

export interface EntradaDoSegundo {
    residentId: string;
    nome: string;
    dataEntrada: string; // dentro do mes anterior ao da fatura
}

export interface FaturaCalculada {
    competencia: string; // AAAA-MM-01
    vencimento: string;
    itens: ItemDeFatura[];
    total: number;
}

// RF-22/RF-23: uma fatura por unidade, em nome do principal.
// Saida: quem sai durante o mes continua contando no dia 1, entao o mes da
// saida sai cheio (RF-25); do mes seguinte em diante vale price_one.
export function calculaFaturaMensal(params: {
    competencia: string;
    unidade: PrecosDaUnidade;
    nomeDaUnidade: string;
    moradoresAtivos: number;
    entradasDoSegundo?: EntradaDoSegundo[];
    feriados?: Iterable<string>;
}): FaturaCalculada {
    const competencia = primeiroDiaDoMes(params.competencia);
    const valor = valorDaUnidade(params.unidade, params.moradoresAtivos);
    const itens: ItemDeFatura[] = [{
        tipo: 'aluguel',
        descricao: `Aluguel ${params.nomeDaUnidade} (${params.moradoresAtivos >= 2 ? '2 moradores' : '1 morador'})`,
        quantidade: 1,
        valor_unitario: valor,
        valor,
        detalhes: { moradores: params.moradoresAtivos >= 2 ? 2 : 1 }
    }];

    for (const entrada of params.entradasDoSegundo || []) {
        const ajuste = ajusteDoSegundoMorador(params.unidade, entrada.dataEntrada);
        if (ajuste.valor <= 0) continue;
        itens.push({
            tipo: 'ajuste',
            descricao: `Ajuste proporcional: entrada de ${entrada.nome} em ${entrada.dataEntrada}`,
            quantidade: 1,
            valor_unitario: ajuste.valor,
            valor: ajuste.valor,
            detalhes: { resident_id: entrada.residentId, data_entrada: entrada.dataEntrada, dias_cobrados: ajuste.diasCobrados, dias_do_mes: ajuste.diasDoMes }
        });
    }

    return {
        competencia,
        vencimento: quintoDiaUtil(competencia, params.feriados),
        itens,
        total: somaItens(itens)
    };
}

export interface CondicoesDeEntrada {
    aluguel: number;           // valor mensal do principal sozinho
    dataEntrada: string;
    mesesDeCaucao: number;     // regra: 1
    chavesEDanos: number;      // regra do simulador: 185, reembolsavel
    proRataHabilitado?: boolean;
}

// US-017: mesma regra do simulador do site. Depois do dia 15 cobra meio mes;
// do dia 1 ao 15 cobra os dias que restam. Taxa de limpeza fica de fora (P-10).
export function calculaFaturaDeEntrada(c: CondicoesDeEntrada): FaturaCalculada {
    const [ano, mes, dia] = c.dataEntrada.split('-').map(Number);
    const diasDoMes = diasNoMes(ano, mes);
    const restantes = Math.max(1, diasDoMes - dia + 1);
    let mesCorrente = c.aluguel;
    let criterio = 'mes inteiro';
    if (dia > 15) {
        mesCorrente = c.aluguel * 0.5;
        criterio = 'entrada depois do dia 15: meio mes';
    } else if (c.proRataHabilitado !== false) {
        mesCorrente = (c.aluguel / diasDoMes) * restantes;
        criterio = `${restantes} de ${diasDoMes} dias`;
    }
    const caucao = arredonda(c.aluguel * c.mesesDeCaucao);
    const itens: ItemDeFatura[] = [
        { tipo: 'aluguel', descricao: `Mes corrente (${criterio})`, quantidade: 1, valor_unitario: arredonda(mesCorrente), valor: arredonda(mesCorrente), detalhes: { dias_restantes: restantes, dias_do_mes: diasDoMes } },
        { tipo: 'caucao', descricao: `Caucao (${c.mesesDeCaucao} mes de aluguel)`, quantidade: c.mesesDeCaucao, valor_unitario: arredonda(c.aluguel), valor: caucao, detalhes: { reembolsavel: true } }
    ];
    if (c.chavesEDanos > 0) {
        itens.push({ tipo: 'caucao', descricao: 'Chaves e danos (reembolsavel)', quantidade: 1, valor_unitario: arredonda(c.chavesEDanos), valor: arredonda(c.chavesEDanos), detalhes: { reembolsavel: true, finalidade: 'chaves_e_danos' } });
    }
    return {
        competencia: primeiroDiaDoMes(c.dataEntrada),
        vencimento: c.dataEntrada,
        itens,
        total: somaItens(itens)
    };
}

export interface QuitacaoDeSaida {
    itens: ItemDeFatura[];
    total: number;      // o que o morador ainda paga
    devolucao: number;  // o que a casa devolve
}

// US-023: a caucao de 1 mes quita o ultimo periodo. Danos descontam da caucao;
// chaves e danos (reembolsavel) volta se nao houver dano. Valores chegam prontos.
export function calculaQuitacaoDeSaida(p: {
    caucao: number;
    chavesEDanos: number;
    ultimoPeriodo: number;      // aluguel do mes da saida ainda em aberto (0 se ja pago)
    danos: number;
}): QuitacaoDeSaida {
    const itens: ItemDeFatura[] = [];
    if (p.ultimoPeriodo > 0) {
        itens.push({ tipo: 'aluguel', descricao: 'Ultimo periodo de permanencia', quantidade: 1, valor_unitario: arredonda(p.ultimoPeriodo), valor: arredonda(p.ultimoPeriodo), detalhes: {} });
    }
    if (p.danos > 0) {
        itens.push({ tipo: 'dano', descricao: 'Danos apurados na saida', quantidade: 1, valor_unitario: arredonda(p.danos), valor: arredonda(p.danos), detalhes: {} });
    }
    const credito = arredonda(p.caucao + p.chavesEDanos);
    if (credito > 0) {
        itens.push({ tipo: 'caucao', descricao: 'Caucao e chaves e danos devolvidos', quantidade: 1, valor_unitario: -credito, valor: -credito, detalhes: { credito: true } });
    }
    const saldo = somaItens(itens);
    return { itens, total: Math.max(0, saldo), devolucao: saldo < 0 ? arredonda(-saldo) : 0 };
}
