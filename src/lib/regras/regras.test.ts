import test from 'node:test';
import assert from 'node:assert/strict';

import { quintoDiaUtil, somaDias, diasNoMes, mesAnterior, mesSeguinte } from './datas';
import {
    ajusteDoSegundoMorador, calculaFaturaDeEntrada, calculaFaturaMensal,
    calculaQuitacaoDeSaida, valorDaUnidade
} from './faturas';
import { estadoDeRede, normalizaMac } from './rede';

// Precos de exemplo do PRD (unidade individual 800, dupla 1.100)
const unidade = { price_one: 800, price_two: 1100 };

test('normalizaMac aceita os formatos do roteador e do celular', () => {
    assert.equal(normalizaMac('AA-BB-CC-DD-EE-FF'), 'aa:bb:cc:dd:ee:ff');
    assert.equal(normalizaMac('AABB.CCDD.EEFF'), 'aa:bb:cc:dd:ee:ff');
    assert.equal(normalizaMac('aabbccddeeff'), 'aa:bb:cc:dd:ee:ff');
    assert.equal(normalizaMac('aa:bb:cc:dd:ee'), null);
    assert.equal(normalizaMac(''), null);
    assert.equal(normalizaMac(undefined), null);
});

test('estadoDeRede: bloqueado vence suspenso e liberado', () => {
    assert.equal(estadoDeRede({ status: 'Ativo' }, { habilitado: true, internet_active: true }), 'liberados');
    assert.equal(estadoDeRede({ status: 'Ativo' }, { habilitado: true, internet_active: false }), 'suspensos');
    assert.equal(estadoDeRede({ status: 'Bloqueado' }, { habilitado: true, internet_active: true }), 'bloqueados');
    assert.equal(estadoDeRede({ status: 'Ativo' }, { habilitado: false, internet_active: true }), 'bloqueados');
    assert.equal(estadoDeRede({ status: 'Pendente' }, { habilitado: true, internet_active: true }), null);
    assert.equal(estadoDeRede({ status: 'Ativo' }, undefined), null);
});

test('datas: soma de dias, dias do mes e meses vizinhos', () => {
    assert.equal(somaDias('2026-12-25', 10), '2027-01-04');
    assert.equal(diasNoMes(2028, 2), 29);
    assert.equal(diasNoMes(2026, 11), 30);
    assert.equal(mesAnterior('2027-01-01'), '2026-12-01');
    assert.equal(mesSeguinte('2026-12-01'), '2027-01-01');
});

test('quinto dia util pula sabado, domingo e feriado', () => {
    // Dezembro de 2026 comeca numa terca: 1, 2, 3, 4 e 7 (segunda) sao os cinco primeiros
    assert.equal(quintoDiaUtil('2026-12-01'), '2026-12-07');
    // Com feriado na quarta dia 2, o quinto passa para o dia 8
    assert.equal(quintoDiaUtil('2026-12-01', ['2026-12-02']), '2026-12-08');
    // Junho de 2026 comeca numa segunda: quinto dia util e sexta, dia 5
    assert.equal(quintoDiaUtil('2026-06-01'), '2026-06-05');
});

test('valor da unidade segue o numero de moradores ativos', () => {
    assert.equal(valorDaUnidade(unidade, 1), 800);
    assert.equal(valorDaUnidade(unidade, 2), 1100);
    assert.throws(() => valorDaUnidade({ price_one: 800, price_two: null }, 2));
    assert.throws(() => valorDaUnidade({ price_one: null, price_two: null }, 1));
});

test('fatura mensal: 2 moradores no dia 1 saem com price_two e itens discriminados', () => {
    const f = calculaFaturaMensal({ competencia: '2027-01-01', unidade, nomeDaUnidade: 'Suite 3', moradoresAtivos: 2 });
    assert.equal(f.total, 1100);
    assert.equal(f.itens.length, 1);
    assert.equal(f.itens[0].tipo, 'aluguel');
    assert.equal(f.competencia, '2027-01-01');
    // 1 de janeiro de 2027 e sexta (feriado, mas a lista de feriados vem de fora): sexta, seg, ter, qua, qui = dia 7
    assert.equal(f.vencimento, '2027-01-07');
});

test('fatura mensal e deterministica: repetir o calculo da o mesmo resultado', () => {
    const a = calculaFaturaMensal({ competencia: '2027-02-15', unidade, nomeDaUnidade: 'Suite 3', moradoresAtivos: 1 });
    const b = calculaFaturaMensal({ competencia: '2027-02-01', unidade, nomeDaUnidade: 'Suite 3', moradoresAtivos: 1 });
    assert.deepEqual(a, b);
});

test('saida: o mes da saida sai cheio e o mes seguinte volta a price_one', () => {
    // Dois moradores no dia 1; um sai no meio do mes. A fatura do mes conta 2.
    const mesDaSaida = calculaFaturaMensal({ competencia: '2027-03-01', unidade, nomeDaUnidade: 'Suite 3', moradoresAtivos: 2 });
    assert.equal(mesDaSaida.total, 1100);
    // No mes seguinte so resta 1 ativo
    const seguinte = calculaFaturaMensal({ competencia: '2027-04-01', unidade, nomeDaUnidade: 'Suite 3', moradoresAtivos: 1 });
    assert.equal(seguinte.total, 800);
});

test('ajuste do segundo: exemplo do PRD, entrada dia 25 de mes de 30 dias = R$ 150', () => {
    const ajuste = ajusteDoSegundoMorador(unidade, '2026-11-25');
    assert.equal(ajuste.diasCobrados, 15);
    assert.equal(ajuste.diasDoMes, 30);
    assert.equal(ajuste.valor, 150);
});

test('ajuste do segundo: entrada no dia 1 cobra o mes inteiro da diferenca; dia 10 cobra 21 dias', () => {
    assert.equal(ajusteDoSegundoMorador(unidade, '2026-11-01').valor, 300);
    // dia 10 de novembro: restam 21 dias de 30 => 300 * 21 / 30 = 210
    assert.equal(ajusteDoSegundoMorador(unidade, '2026-11-10').valor, 210);
});

test('fatura mensal inclui o ajuste do segundo que entrou no mes anterior', () => {
    const f = calculaFaturaMensal({
        competencia: '2026-12-01', unidade, nomeDaUnidade: 'Suite 3', moradoresAtivos: 2,
        entradasDoSegundo: [{ residentId: 'r2', nome: 'Ana', dataEntrada: '2026-11-25' }]
    });
    assert.equal(f.itens.map(i => i.tipo).join(','), 'aluguel,ajuste');
    assert.equal(f.total, 1250);
});

test('fatura de entrada: caucao de 1 mes, 185 de chaves e danos e mes corrente proporcional', () => {
    // Entrada dia 10 de novembro (30 dias): restam 21 dias de 800 => 560
    const f = calculaFaturaDeEntrada({ aluguel: 800, dataEntrada: '2026-11-10', mesesDeCaucao: 1, chavesEDanos: 185 });
    assert.equal(f.itens[0].valor, 560);
    assert.equal(f.itens[1].valor, 800);
    assert.equal(f.itens[2].valor, 185);
    assert.equal(f.total, 1545);
});

test('fatura de entrada depois do dia 15 cobra meio mes, como o simulador do site', () => {
    const f = calculaFaturaDeEntrada({ aluguel: 800, dataEntrada: '2026-11-20', mesesDeCaucao: 1, chavesEDanos: 185 });
    assert.equal(f.itens[0].valor, 400);
    assert.equal(f.total, 1385);
});

test('fatura de entrada sem pro rata cobra o mes inteiro', () => {
    const f = calculaFaturaDeEntrada({ aluguel: 800, dataEntrada: '2026-11-10', mesesDeCaucao: 1, chavesEDanos: 0, proRataHabilitado: false });
    assert.equal(f.itens[0].valor, 800);
    assert.equal(f.total, 1600);
});

test('quitacao da saida: caucao paga o ultimo periodo e o resto volta', () => {
    const q = calculaQuitacaoDeSaida({ caucao: 800, chavesEDanos: 185, ultimoPeriodo: 800, danos: 0 });
    assert.equal(q.total, 0);
    assert.equal(q.devolucao, 185);
});

test('quitacao da saida: danos descontam e o excedente e cobrado', () => {
    const q = calculaQuitacaoDeSaida({ caucao: 800, chavesEDanos: 185, ultimoPeriodo: 800, danos: 500 });
    assert.equal(q.devolucao, 0);
    assert.equal(q.total, 315);
    const sem = calculaQuitacaoDeSaida({ caucao: 800, chavesEDanos: 0, ultimoPeriodo: 800, danos: 900 });
    assert.equal(sem.total, 900);
});

import { avisoDeConsumo, consumoDasLeituras, consumoPorDia, valorDoConsumo } from './consumo';

test('consumo: acumulado que diminui vira novo ponto de partida', () => {
    assert.equal(consumoDasLeituras([100, 130, 160]), 60);
    // medidor trocado: 160 -> 5 conta 5 desde zero
    assert.equal(consumoDasLeituras([100, 160, 5, 25]), 85);
    assert.equal(consumoDasLeituras([100]), 0);
    assert.equal(consumoDasLeituras([]), 0);
});

test('consumo por dia usa o fuso de Brasilia e a primeira leitura so de partida', () => {
    const porDia = consumoPorDia([
        { lidoEm: '2027-01-01T03:00:00Z', acumulado: 100 },   // 00:00 do dia 1 em Brasilia
        { lidoEm: '2027-01-02T02:59:00Z', acumulado: 110 },   // ainda dia 1 (23:59)
        { lidoEm: '2027-01-02T15:00:00Z', acumulado: 118 }    // dia 2
    ]);
    assert.deepEqual(porDia, { '2027-01-01': 10, '2027-01-02': 8 });
});

test('aviso de consumo fora do normal exige historico e passa de 50% da media', () => {
    assert.deepEqual(avisoDeConsumo(500, [100]), { foraDoNormal: false, media: null });
    assert.equal(avisoDeConsumo(151, [100, 100, 100]).foraDoNormal, true);
    assert.equal(avisoDeConsumo(149, [100, 100, 100]).foraDoNormal, false);
});

test('valor do consumo arredonda em centavos', () => {
    assert.equal(valorDoConsumo(120.5, 0.9), 108.45);
    assert.equal(valorDoConsumo(0, 0.9), 0);
});

import { avaliaQualidade, luminanciaMedia, nitidez, paraCinza } from './qualidadeFoto';

test('qualidade da foto: luminancia media e nitidez', () => {
    const cinza128 = new Array(16 * 4).fill(0).flatMap(() => [128, 128, 128, 255]);
    assert.ok(Math.abs(luminanciaMedia(cinza128) - 128) < 0.5);
    // imagem lisa nao tem borda: nitidez zero
    assert.equal(nitidez(paraCinza(cinza128), 8, 8), 0);
    // xadrez tem muita borda
    const xadrez = Array.from({ length: 64 }, (_, i) => ((i % 8) + Math.floor(i / 8)) % 2 === 0 ? 255 : 0);
    assert.ok(nitidez(xadrez, 8, 8) > 1000);
});

test('qualidade da foto: aprova foto boa e explica cada problema', () => {
    const boa = { luminancia: 130, nitidez: 120, largura: 720, altura: 960, rostos: [{ x: 230, y: 250, largura: 260, altura: 320 }] };
    assert.deepEqual(avaliaQualidade(boa), { ok: true, problemas: [] });
    assert.match(avaliaQualidade({ ...boa, luminancia: 30 }).problemas.join(' '), /Pouca luz/);
    assert.match(avaliaQualidade({ ...boa, luminancia: 230 }).problemas.join(' '), /Luz demais/);
    assert.match(avaliaQualidade({ ...boa, nitidez: 5 }).problemas.join(' '), /fora de foco/);
    assert.match(avaliaQualidade({ ...boa, largura: 300, altura: 400 }).problemas.join(' '), /pequena/);
    assert.match(avaliaQualidade({ ...boa, rostos: [] }).problemas.join(' '), /Nao encontramos/);
    assert.match(avaliaQualidade({ ...boa, rostos: [boa.rostos[0], boa.rostos[0]] }).problemas.join(' '), /mais de um rosto/);
    assert.match(avaliaQualidade({ ...boa, rostos: [{ x: 600, y: 250, largura: 100, altura: 120 }] }).problemas.join(' '), /pequeno|Centralize/);
    // navegador sem detector de rosto: so as checagens de imagem
    assert.equal(avaliaQualidade({ ...boa, rostos: undefined }).ok, true);
});

import { confereComOSite } from './precos';

test('conferencia de precos com o site: as 4 faixas e um valor fora', () => {
    assert.deepEqual(confereComOSite(800, 1100), { confere: true, tipo: 'Quarto Individual' });
    assert.deepEqual(confereComOSite(900, 1200), { confere: true, tipo: 'Suíte Independente' });
    assert.deepEqual(confereComOSite(1000, 1350), { confere: true, tipo: 'Studio MoronaVila' });
    // Apartamento: 1.700 para ate 2 pessoas, price_two vazio ou igual
    assert.equal(confereComOSite(1700, null).confere, true);
    assert.equal(confereComOSite(1700, 1700).confere, true);
    assert.equal(confereComOSite(800, 1200).confere, false);
    assert.equal(confereComOSite(null, null).confere, false);
});
