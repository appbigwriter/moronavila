import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'fs';
import os from 'os';
import path from 'path';

import { calculaSincronizacao, listaRemotaValida, type PessoaRemota } from './sincronizacao';
import { FilaEmDisco, enviaFila } from './fila';

const pessoa = (id: string, atualizadoEm: string | null = null): PessoaRemota =>
    ({ id, tipo: 'morador', nome: id, atualizadoEm, foto: `/api/seguranca/fotos/${id}` });

test('sincronizacao: cadastra, atualiza e remove', () => {
    const plano = calculaSincronizacao(
        [pessoa('a', '2027-01-01'), pessoa('b', '2027-02-01'), pessoa('c', '2027-01-01')],
        { b: { atualizadoEm: '2027-01-01' }, c: { atualizadoEm: '2027-01-01' }, d: { atualizadoEm: null } }
    );
    assert.deepEqual(plano.adicionar.map(p => p.id), ['a']);
    assert.deepEqual(plano.atualizar.map(p => p.id), ['b']);
    assert.deepEqual(plano.remover, ['d']);
});

test('lista remota quebrada nao e valida (nunca apaga a biblioteca)', () => {
    assert.equal(listaRemotaValida({ pessoas: [] }), true);
    assert.equal(listaRemotaValida({ erro: 'x' }), false);
    assert.equal(listaRemotaValida(null), false);
});

function filaTemporaria() {
    const pasta = fs.mkdtempSync(path.join(os.tmpdir(), 'agente-'));
    return new FilaEmDisco(path.join(pasta, 'fila.jsonl'));
}
const evento = (n: number) => ({ rota: '/api/seguranca/acessos' as const, corpo: { eventId: `e${n}` } });

test('fila em disco guarda a ordem e sobrevive a queda da internet', async () => {
    const fila = filaTemporaria();
    [1, 2, 3].forEach(n => fila.adiciona(evento(n)));

    // internet fora: nada sai e nada se perde
    const fora = await enviaFila(fila, async () => { throw new Error('sem rede'); });
    assert.deepEqual(fora, { enviados: 0, descartados: 0, restantes: 3 });
    assert.equal(fila.pendentes().length, 3);

    // volta no segundo evento: o primeiro sai, o resto espera
    let chamadas = 0;
    const parcial = await enviaFila(fila, async () => (++chamadas === 1 ? { ok: true, status: 201 } : { ok: false, status: 503 }));
    assert.deepEqual(parcial, { enviados: 1, descartados: 0, restantes: 2 });
    assert.deepEqual(fila.pendentes().map(e => e.corpo.eventId), ['e2', 'e3']);

    const tudo = await enviaFila(fila, async () => ({ ok: true, status: 201 }));
    assert.deepEqual(tudo, { enviados: 2, descartados: 0, restantes: 0 });
    assert.equal(fila.pendentes().length, 0);
});

test('evento recusado como invalido (4xx) sai da fila para nao travar os outros', async () => {
    const fila = filaTemporaria();
    [1, 2].forEach(n => fila.adiciona(evento(n)));
    const respostas = [{ ok: false, status: 400 }, { ok: true, status: 201 }];
    const r = await enviaFila(fila, async () => respostas.shift()!);
    assert.deepEqual(r, { enviados: 1, descartados: 1, restantes: 0 });
});

test('fila ignora linha quebrada por queda de energia', () => {
    const fila = filaTemporaria();
    fila.adiciona(evento(1));
    fs.appendFileSync((fila as any).arquivo, '{"rota":"/api/seg');
    assert.equal(fila.pendentes().length, 1);
});
