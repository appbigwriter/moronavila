import React, { useCallback, useEffect, useState } from 'react';
import { ShieldAlert, DoorOpen, MapPin, FileWarning, ScanFace, Loader2, Image as ImagemIcone, Check, X } from 'lucide-react';
import { supabase } from '../lib/supabase';
import { apiFetch } from '../lib/localApi';
import { Resident, Room } from '../types';

interface SegurancaViewProps {
    residents: Resident[];
    rooms: Room[];
    onRefresh: () => void;
}

type Aba = 'acessos' | 'presenca' | 'ocorrencias' | 'biometria';

interface EventoDeAcesso { id: string; door: string; direction: string; method: string; identified: boolean; snapshot_path: string | null; occurred_at: string; resident: { name: string } | null; visitor: { name: string } | null }
interface EventoDePresenca { id: string; identified: boolean; snapshot_path: string | null; occurred_at: string; area: { name: string } | null; resident: { name: string } | null; visitor: { name: string } | null }
interface Ocorrencia { id: string; room_id: string; description: string; rule_ref: string | null; status: string; occurred_at: string; evidence: { id: string; kind: string }[] }

const hora = (v: string) => new Date(v).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
const dataHora = (v: string) => new Date(v).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' });
const hojeLocal = () => new Date().toLocaleDateString('en-CA', { timeZone: 'America/Sao_Paulo' });
const nomeDe = (e: { resident: { name: string } | null; visitor: { name: string } | null }) =>
    e.resident?.name || (e.visitor ? `${e.visitor.name} (visitante)` : 'Não identificado');

async function chama(caminho: string, metodo: string, corpo?: Record<string, unknown>) {
    const resposta = await apiFetch(caminho, { method: metodo, headers: { 'Content-Type': 'application/json' }, body: corpo ? JSON.stringify(corpo) : undefined });
    const dados = await resposta.json().catch(() => ({}));
    if (!resposta.ok || dados.success === false) throw new Error(dados.error || `Erro ${resposta.status}`);
    return dados;
}

async function abreUrl(caminho: string) {
    const dados = await chama(caminho, 'GET');
    window.open(dados.url, '_blank', 'noopener');
}

// Administrador: entradas e saidas, presenca por area, ocorrencias e revisao de fotos (US-050, US-054, US-056, US-059)
export function SegurancaView({ residents, rooms, onRefresh }: SegurancaViewProps) {
    const [aba, setAba] = useState<Aba>('acessos');
    const [dia, setDia] = useState(hojeLocal());
    const [acessos, setAcessos] = useState<EventoDeAcesso[]>([]);
    const [presencas, setPresencas] = useState<EventoDePresenca[]>([]);
    const [ocorrencias, setOcorrencias] = useState<Ocorrencia[]>([]);
    const [carregando, setCarregando] = useState(false);
    const [erro, setErro] = useState('');
    const [aviso, setAviso] = useState('');
    const [filtroPessoa, setFiltroPessoa] = useState('');
    const [novaOcorrencia, setNovaOcorrencia] = useState<{ tipo: 'acesso' | 'presenca'; id: string } | null>(null);
    const [descricao, setDescricao] = useState('');
    const [regra, setRegra] = useState('');

    const carrega = useCallback(async () => {
        setCarregando(true); setErro('');
        const inicio = `${dia}T00:00:00-03:00`;
        const fim = `${dia}T23:59:59.999-03:00`;
        try {
            if (aba === 'acessos') {
                const { data, error } = await supabase.from('access_events').select('*, resident:residents(name), visitor:visitors(name)').gte('occurred_at', inicio).lte('occurred_at', fim).order('occurred_at', { ascending: false });
                if (error) throw error;
                setAcessos((data || []) as any);
            } else if (aba === 'presenca') {
                const { data, error } = await supabase.from('presence_events').select('*, area:security_areas(name), resident:residents(name), visitor:visitors(name)').gte('occurred_at', inicio).lte('occurred_at', fim).order('occurred_at', { ascending: false });
                if (error) throw error;
                setPresencas((data || []) as any);
            } else if (aba === 'ocorrencias') {
                const { data, error } = await supabase.from('incidents').select('*, evidence:incident_evidence(id, kind)').order('occurred_at', { ascending: false }).limit(100);
                if (error) throw error;
                setOcorrencias((data || []) as any);
            }
        } catch (e: any) {
            setErro(/42P01|access_events|presence_events|incidents/.test(`${e.code} ${e.message}`) ? 'Os dados de segurança ainda não existem neste ambiente (migrações 08 e 14 não aplicadas).' : e.message);
        } finally {
            setCarregando(false);
        }
    }, [aba, dia]);

    useEffect(() => { carrega(); }, [carrega]);

    async function executa(acao: () => Promise<string | void>) {
        setErro(''); setAviso('');
        try { const m = await acao(); if (m) setAviso(m); await carrega(); onRefresh(); } catch (e: any) { setErro(e.message); }
    }

    const abrirOcorrencia = () => executa(async () => {
        if (!novaOcorrencia) return;
        await chama('/api/ocorrencias', 'POST', { eventoId: novaOcorrencia.id, eventoTipo: novaOcorrencia.tipo, descricao, regra: regra || undefined });
        setNovaOcorrencia(null); setDescricao(''); setRegra('');
        return 'Ocorrência aberta com a imagem do evento.';
    });

    const pendentes = residents.filter(r => r.role === 'Morador' && r.biometria_status === 'pendente');
    const abas: { id: Aba; rotulo: string; icone: React.ReactNode }[] = [
        { id: 'acessos', rotulo: 'Entradas e saídas', icone: <DoorOpen size={14} /> },
        { id: 'presenca', rotulo: 'Presença por área', icone: <MapPin size={14} /> },
        { id: 'ocorrencias', rotulo: 'Ocorrências', icone: <FileWarning size={14} /> },
        { id: 'biometria', rotulo: `Fotos (${pendentes.length})`, icone: <ScanFace size={14} /> }
    ];

    const formularioDeOcorrencia = novaOcorrencia && (
        <div className="bg-slate-900 border border-rose-500/30 rounded-2xl p-4 space-y-3 my-3">
            <p className="text-xs font-black uppercase tracking-widest text-rose-400">Abrir ocorrência a partir deste evento</p>
            <textarea value={descricao} onChange={e => setDescricao(e.target.value)} rows={2} placeholder="O que aconteceu" className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm text-white" />
            <input value={regra} onChange={e => setRegra(e.target.value)} placeholder="Regra do regulamento (opcional)" className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm text-white" />
            <div className="flex gap-2">
                <button disabled={!descricao.trim()} onClick={abrirOcorrencia} className="px-4 py-2 rounded-xl bg-rose-600 disabled:opacity-40 text-white text-xs font-black uppercase tracking-widest">Abrir</button>
                <button onClick={() => setNovaOcorrencia(null)} className="px-4 py-2 rounded-xl bg-slate-800 text-white text-xs font-black uppercase tracking-widest">Cancelar</button>
            </div>
            <p className="text-[11px] text-slate-500">A unidade, a pessoa e o horário vêm do evento. Não há multa: o valor depende da tabela do regulamento ainda não definida.</p>
        </div>
    );

    const botaoImagem = (caminho: string) => (
        <button title="Ver imagem (60 s, fica registrado)" onClick={() => executa(() => abreUrl(caminho))} className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300"><ImagemIcone size={14} /></button>
    );

    return (
        <div className="space-y-6 max-w-5xl mx-auto">
            <div className="flex items-center gap-3">
                <ShieldAlert className="text-rose-500" size={28} />
                <div>
                    <h2 className="text-2xl font-black text-white uppercase tracking-tight">Segurança</h2>
                    <p className="text-xs text-slate-500 font-bold uppercase tracking-widest">Dados enviados pelo agente local</p>
                </div>
            </div>

            <div className="flex flex-wrap gap-2">
                {abas.map(a => (
                    <button key={a.id} onClick={() => setAba(a.id)} className={`px-4 py-2 rounded-xl text-xs font-black uppercase tracking-widest flex items-center gap-2 ${aba === a.id ? 'bg-rose-600 text-white' : 'bg-slate-900 text-slate-400 hover:text-white border border-slate-800'}`}>{a.icone}{a.rotulo}</button>
                ))}
                {(aba === 'acessos' || aba === 'presenca') && <input type="date" value={dia} onChange={e => setDia(e.target.value)} className="ml-auto bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm text-white" />}
            </div>

            {erro && <div className="p-4 bg-rose-500/10 border border-rose-500/30 text-rose-300 rounded-2xl text-sm font-bold">{erro}</div>}
            {aviso && <div className="p-4 bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 rounded-2xl text-sm font-bold">{aviso}</div>}
            {carregando && <div className="flex justify-center py-8"><Loader2 className="animate-spin text-rose-500" size={28} /></div>}

            {aba === 'acessos' && !carregando && (
                <div className="bg-slate-900/60 border border-slate-800 rounded-3xl overflow-x-auto">
                    <table className="w-full text-sm min-w-[620px]">
                        <thead><tr className="text-left text-[10px] font-black uppercase tracking-widest text-slate-500"><th className="p-4">Hora</th><th className="p-4">Pessoa</th><th className="p-4">Porta</th><th className="p-4">Sentido</th><th className="p-4">Como</th><th className="p-4" /></tr></thead>
                        <tbody>
                            {acessos.map(e => (
                                <React.Fragment key={e.id}>
                                    <tr className={`border-t border-slate-800/60 ${e.identified ? '' : 'bg-rose-500/5'}`}>
                                        <td className="p-4 text-slate-300">{hora(e.occurred_at)}</td>
                                        <td className={`p-4 font-bold ${e.identified ? 'text-white' : 'text-rose-400'}`}>{nomeDe(e)}</td>
                                        <td className="p-4 text-slate-300">{e.door}</td>
                                        <td className="p-4"><span className={`text-[10px] font-black uppercase px-2 py-1 rounded-lg ${e.direction === 'entrada' ? 'bg-emerald-500/10 text-emerald-400' : 'bg-slate-700/40 text-slate-300'}`}>{e.direction}</span></td>
                                        <td className="p-4 text-slate-400">{e.method}</td>
                                        <td className="p-4 flex gap-2 justify-end">
                                            {e.snapshot_path && botaoImagem(`/api/seguranca/eventos/acesso/${e.id}/url`)}
                                            <button title="Abrir ocorrência" onClick={() => setNovaOcorrencia({ tipo: 'acesso', id: e.id })} className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300"><FileWarning size={14} /></button>
                                        </td>
                                    </tr>
                                    {novaOcorrencia?.id === e.id && <tr><td colSpan={6} className="px-4">{formularioDeOcorrencia}</td></tr>}
                                </React.Fragment>
                            ))}
                            {acessos.length === 0 && <tr><td colSpan={6} className="p-8 text-center text-slate-500 text-xs font-bold uppercase tracking-widest">Nenhum acesso neste dia</td></tr>}
                        </tbody>
                    </table>
                </div>
            )}

            {aba === 'presenca' && !carregando && (
                <div className="space-y-4">
                    <input value={filtroPessoa} onChange={e => setFiltroPessoa(e.target.value)} placeholder="Filtrar por pessoa" className="w-full max-w-xs bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm text-white" />
                    {Object.entries(
                        presencas.filter(p => nomeDe(p).toLowerCase().includes(filtroPessoa.toLowerCase())).reduce<Record<string, EventoDePresenca[]>>((acc, p) => { const k = p.area?.name || 'Sem área'; (acc[k] ||= []).push(p); return acc; }, {})
                    ).map(([area, eventos]) => (
                        <div key={area} className="bg-slate-900/60 border border-slate-800 rounded-3xl p-5">
                            <h3 className="text-sm font-black text-white uppercase tracking-widest mb-3 flex items-center gap-2"><MapPin size={14} className="text-rose-500" />{area}</h3>
                            <ul className="space-y-1">
                                {eventos.map(p => (
                                    <li key={p.id}>
                                        <div className="flex items-center gap-3 text-sm">
                                            <span className="text-slate-500 w-12">{hora(p.occurred_at)}</span>
                                            <span className={p.identified ? 'text-slate-200' : 'text-rose-400 font-bold'}>{nomeDe(p)}</span>
                                            <span className="ml-auto flex gap-2">
                                                {p.snapshot_path && botaoImagem(`/api/seguranca/eventos/presenca/${p.id}/url`)}
                                                <button title="Abrir ocorrência" onClick={() => setNovaOcorrencia({ tipo: 'presenca', id: p.id })} className="p-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300"><FileWarning size={13} /></button>
                                            </span>
                                        </div>
                                        {novaOcorrencia?.id === p.id && formularioDeOcorrencia}
                                    </li>
                                ))}
                            </ul>
                        </div>
                    ))}
                    {presencas.length === 0 && <p className="text-center text-slate-500 text-xs font-bold uppercase tracking-widest py-8">Nenhuma presença neste dia</p>}
                </div>
            )}

            {aba === 'ocorrencias' && !carregando && (
                <div className="space-y-3">
                    {ocorrencias.map(o => (
                        <div key={o.id} className="bg-slate-900/60 border border-slate-800 rounded-3xl p-5 space-y-2">
                            <div className="flex flex-wrap justify-between gap-2">
                                <p className="text-white font-bold text-sm">{rooms.find(r => r.id === o.room_id)?.name || 'Unidade'} - {dataHora(o.occurred_at)}</p>
                                <span className="text-[10px] font-black uppercase px-2 py-1 rounded-lg border border-slate-700 text-slate-300">{o.status}</span>
                            </div>
                            <p className="text-sm text-slate-300">{o.description}</p>
                            {o.rule_ref && <p className="text-xs text-slate-500">Regra: {o.rule_ref}</p>}
                            <div className="flex gap-2">
                                {(o.evidence || []).map((ev, i) => (
                                    <button key={ev.id} onClick={() => executa(() => abreUrl(`/api/ocorrencias/evidencias/${ev.id}/url`))} className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-[11px] font-black uppercase tracking-widest flex items-center gap-2"><ImagemIcone size={12} />{ev.kind === 'video' ? 'Vídeo' : 'Imagem'} {i + 1}</button>
                                ))}
                            </div>
                        </div>
                    ))}
                    {ocorrencias.length === 0 && <p className="text-center text-slate-500 text-xs font-bold uppercase tracking-widest py-8">Nenhuma ocorrência</p>}
                </div>
            )}

            {aba === 'biometria' && (
                <div className="space-y-3">
                    <p className="text-xs text-slate-500">Fotos enviadas pelos moradores esperando revisão. Só entra no reconhecimento a foto aprovada.</p>
                    {pendentes.map(m => (
                        <div key={m.id} className="bg-slate-900/60 border border-slate-800 rounded-3xl p-5 flex flex-wrap items-center gap-3">
                            <p className="text-white font-bold flex-1 min-w-[160px]">{m.name}</p>
                            <button onClick={() => executa(() => abreUrl(`/api/biometria/${m.id}/url`))} className="px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-white text-[11px] font-black uppercase tracking-widest flex items-center gap-2"><ImagemIcone size={13} />Ver foto</button>
                            <button onClick={() => executa(async () => { await chama(`/api/biometria/${m.id}/revisao`, 'POST', { aprovada: true }); return `Foto de ${m.name} aprovada.`; })} className="px-3 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-[11px] font-black uppercase tracking-widest flex items-center gap-2"><Check size={13} />Aprovar</button>
                            <button onClick={() => executa(async () => { await chama(`/api/biometria/${m.id}/revisao`, 'POST', { aprovada: false }); return `Foto de ${m.name} reprovada. Ele vai enviar outra.`; })} className="px-3 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-[11px] font-black uppercase tracking-widest flex items-center gap-2"><X size={13} />Reprovar</button>
                        </div>
                    ))}
                    {pendentes.length === 0 && <p className="text-center text-slate-500 text-xs font-bold uppercase tracking-widest py-8">Nenhuma foto esperando revisão</p>}
                </div>
            )}
        </div>
    );
}
