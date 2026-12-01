// Agente local de seguranca (US-053). Roda no servidor de seguranca da casa.
//
// - Busca a lista de quem pode entrar (/api/seguranca/pessoas.json) e deixa a
//   biblioteca de rostos igual a ela: cadastra, atualiza e remove.
// - Cumpre os comandos de remocao e confirma (ack).
// - Recebe eventos do reconhecimento em http://127.0.0.1:PORTA_LOCAL/evento,
//   guarda numa fila em disco e envia ao sistema. Sem internet, a fila espera.
// So faz conexoes de saida para o sistema. A porta local escuta apenas em 127.0.0.1.
//
// Variaveis: SISTEMA_URL, SECURITY_AGENT_TOKEN, PASTA_ROSTOS, PASTA_DADOS, PORTA_LOCAL (opcional).
// Uso: npx tsx agente-local/agente.ts

import fs from 'fs';
import http from 'http';
import path from 'path';
import { calculaSincronizacao, listaRemotaValida, type PessoaLocal, type PessoaRemota } from './sincronizacao';
import { FilaEmDisco, enviaFila, type EventoNaFila } from './fila';

const SISTEMA_URL = (process.env.SISTEMA_URL || '').replace(/\/$/, '');
const TOKEN = process.env.SECURITY_AGENT_TOKEN || '';
const PASTA_ROSTOS = process.env.PASTA_ROSTOS || path.resolve('dados-agente/rostos');
const PASTA_DADOS = process.env.PASTA_DADOS || path.resolve('dados-agente');
const PORTA_LOCAL = Number(process.env.PORTA_LOCAL || 8765);

if (!SISTEMA_URL || !TOKEN) {
    console.error('Defina SISTEMA_URL e SECURITY_AGENT_TOKEN.');
    process.exit(1);
}

const ARQUIVO_BIBLIOTECA = path.join(PASTA_DADOS, 'biblioteca.json');
const fila = new FilaEmDisco(path.join(PASTA_DADOS, 'fila.jsonl'));
fs.mkdirSync(PASTA_ROSTOS, { recursive: true });

const cabecalhos = { Authorization: `Bearer ${TOKEN}`, 'Content-Type': 'application/json' };

function leBiblioteca(): Record<string, PessoaLocal> {
    try { return JSON.parse(fs.readFileSync(ARQUIVO_BIBLIOTECA, 'utf-8')); } catch { return {}; }
}
function gravaBiblioteca(b: Record<string, PessoaLocal>) {
    fs.mkdirSync(PASTA_DADOS, { recursive: true });
    fs.writeFileSync(ARQUIVO_BIBLIOTECA, JSON.stringify(b, null, 2), 'utf-8');
}

// Cada pessoa vira uma pasta com o id; o sistema de reconhecimento le dali.
// Se o seu Frigate usa outra estrutura, e so trocar estas tres funcoes.
function caminhoDaPessoa(id: string) { return path.join(PASTA_ROSTOS, id); }
function gravaRosto(pessoa: PessoaRemota, imagem: Buffer) {
    fs.mkdirSync(caminhoDaPessoa(pessoa.id), { recursive: true });
    fs.writeFileSync(path.join(caminhoDaPessoa(pessoa.id), 'rosto.jpg'), imagem);
    fs.writeFileSync(path.join(caminhoDaPessoa(pessoa.id), 'pessoa.json'), JSON.stringify({ id: pessoa.id, tipo: pessoa.tipo, nome: pessoa.nome }), 'utf-8');
}
function removeRosto(id: string) { fs.rmSync(caminhoDaPessoa(id), { recursive: true, force: true }); }

async function baixaFoto(pessoa: PessoaRemota): Promise<Buffer | null> {
    const r = await fetch(`${SISTEMA_URL}${pessoa.foto}`, { headers: { Authorization: cabecalhos.Authorization } });
    if (!r.ok) { console.warn(`Foto de ${pessoa.id} indisponivel (${r.status}).`); return null; }
    return Buffer.from(await r.arrayBuffer());
}

async function sincronizaPessoas() {
    const r = await fetch(`${SISTEMA_URL}/api/seguranca/pessoas.json`, { headers: cabecalhos });
    if (!r.ok) throw new Error(`pessoas.json respondeu ${r.status}`);
    const corpo = await r.json();
    // Lista quebrada nunca apaga a biblioteca
    if (!listaRemotaValida(corpo)) throw new Error('pessoas.json em formato inesperado');

    const biblioteca = leBiblioteca();
    const plano = calculaSincronizacao(corpo.pessoas, biblioteca);
    for (const pessoa of [...plano.adicionar, ...plano.atualizar]) {
        const imagem = await baixaFoto(pessoa);
        if (!imagem) continue;
        gravaRosto(pessoa, imagem);
        biblioteca[pessoa.id] = { atualizadoEm: pessoa.atualizadoEm || null };
    }
    for (const id of plano.remover) {
        removeRosto(id);
        delete biblioteca[id];
    }
    gravaBiblioteca(biblioteca);
    console.log(`Sincronizado: +${plano.adicionar.length} ~${plano.atualizar.length} -${plano.remover.length}`);
}

async function cumpreComandos() {
    const r = await fetch(`${SISTEMA_URL}/api/seguranca/comandos`, { headers: cabecalhos });
    if (!r.ok) return;
    const corpo: any = await r.json();
    const biblioteca = leBiblioteca();
    for (const comando of corpo.comandos || []) {
        if (comando.kind === 'remover_pessoa') {
            removeRosto(comando.person_id);
            delete biblioteca[comando.person_id];
            await fetch(`${SISTEMA_URL}/api/seguranca/comandos/${comando.id}/ack`, { method: 'POST', headers: cabecalhos });
            console.log(`Pessoa ${comando.person_id} removida do reconhecimento.`);
        }
    }
    gravaBiblioteca(biblioteca);
}

async function enviaEventos() {
    const resultado = await enviaFila(fila, async (evento: EventoNaFila) => {
        const r = await fetch(`${SISTEMA_URL}${evento.rota}`, { method: 'POST', headers: cabecalhos, body: JSON.stringify(evento.corpo) });
        return { ok: r.ok, status: r.status };
    });
    if (resultado.enviados || resultado.descartados) console.log(`Fila: ${resultado.enviados} enviados, ${resultado.descartados} descartados, ${resultado.restantes} esperando.`);
}

// Porta local so em 127.0.0.1: o Frigate (ou um script dele) entrega os eventos aqui
http.createServer((req, res) => {
    if (req.method !== 'POST' || req.url !== '/evento') { res.writeHead(404).end(); return; }
    let corpo = '';
    req.on('data', (c) => { corpo += c; if (corpo.length > 8 * 1024 * 1024) req.destroy(); });
    req.on('end', () => {
        try {
            const evento = JSON.parse(corpo);
            if (evento?.rota !== '/api/seguranca/acessos' && evento?.rota !== '/api/seguranca/presenca') throw new Error('rota invalida');
            fila.adiciona({ rota: evento.rota, corpo: evento.corpo || {} });
            res.writeHead(202).end();
        } catch { res.writeHead(400).end(); }
    });
}).listen(PORTA_LOCAL, '127.0.0.1', () => console.log(`Agente ouvindo eventos em 127.0.0.1:${PORTA_LOCAL}`));

async function ciclo() {
    try { await sincronizaPessoas(); await cumpreComandos(); } catch (e: any) { console.warn('Sincronizacao adiada:', e?.message); }
    try { await enviaEventos(); } catch (e: any) { console.warn('Envio adiado:', e?.message); }
}
setInterval(ciclo, 60 * 1000);
ciclo();
