import React, { useCallback, useEffect, useState } from 'react';
import { Home, Users, Mail, LogOut, UserPlus, Camera, CalendarPlus, X, ScanFace, Smartphone, Loader2, CheckCircle2, AlertCircle } from 'lucide-react';
import { supabase } from '../lib/supabase';
import { apiFetch } from '../lib/localApi';
import { Resident, Room } from '../types';
import { CapturaDeFoto } from '../components/CapturaDeFoto';

interface MinhaUnidadeViewProps {
    currentUser: Resident;
    residents: Resident[];
    rooms: Room[];
    onRefresh: () => void;
    onAbrirFaturas: () => void;
}

interface Convite { id: string; email: string; status: string; expires_at: string }
interface Visitante { id: string; name: string; document: string; phone: string | null; photo_path: string | null; status: string }
interface Visita { id: string; visitor_id: string; visit_date: string; status: string }

const reais = (v?: number | null) => (v == null ? '-' : Number(v).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' }));
const dataBr = (v?: string | null) => (v ? v.slice(0, 10).split('-').reverse().join('/') : '-');
const somaDias = (dias: number) => { const d = new Date(); d.setDate(d.getDate() + dias); return d.toISOString().slice(0, 10); };
const rotuloBiometria: Record<string, string> = {
    ausente: 'Sem foto enviada', pendente: 'Aguardando aprovação da administração', aprovada: 'Aprovada', reprovada: 'Reprovada: envie outra foto'
};

async function chama(caminho: string, metodo: string, corpo?: Record<string, unknown>) {
    const resposta = await apiFetch(caminho, { method: metodo, headers: { 'Content-Type': 'application/json' }, body: corpo ? JSON.stringify(corpo) : undefined });
    const dados = await resposta.json().catch(() => ({}));
    if (!resposta.ok || dados.success === false) throw new Error(dados.error || `Erro ${resposta.status}`);
    return dados;
}

export function MinhaUnidadeView({ currentUser, residents, rooms, onRefresh, onAbrirFaturas }: MinhaUnidadeViewProps) {
    const room = rooms.find(r => r.id === currentUser.room_id);
    const souPrincipal = currentUser.unit_role === 'principal';
    const moradores = residents.filter(r => r.room_id === currentUser.room_id && r.role === 'Morador' && !['Inativo', 'Candidato', 'Pendente', 'Saiu'].includes(r.status));

    const [convites, setConvites] = useState<Convite[]>([]);
    const [visitantes, setVisitantes] = useState<Visitante[]>([]);
    const [visitas, setVisitas] = useState<Visita[]>([]);
    const [erro, setErro] = useState('');
    const [aviso, setAviso] = useState('');
    const [ocupado, setOcupado] = useState(false);

    const [emailConvidado, setEmailConvidado] = useState('');
    const [dataSaida, setDataSaida] = useState(currentUser.data_saida || '');
    const [novoVisitante, setNovoVisitante] = useState({ name: '', document: '', phone: '' });
    const [diaDaVisita, setDiaDaVisita] = useState<Record<string, string>>({});
    const [macDoVisitante, setMacDoVisitante] = useState<Record<string, string>>({});
    const [fotoDe, setFotoDe] = useState<string | 'minha' | null>(null);

    const carrega = useCallback(async () => {
        if (!currentUser.room_id) return;
        const [c, v, vis] = await Promise.all([
            souPrincipal ? supabase.from('unit_invites').select('id, email, status, expires_at').eq('room_id', currentUser.room_id).order('created_at', { ascending: false }).limit(5) : Promise.resolve({ data: [], error: null }),
            supabase.from('visitors').select('id, name, document, phone, photo_path, status').eq('room_id', currentUser.room_id).eq('status', 'ativo'),
            supabase.from('visits').select('id, visitor_id, visit_date, status').eq('room_id', currentUser.room_id).gte('visit_date', new Date().toISOString().slice(0, 10)).neq('status', 'cancelada').order('visit_date')
        ]);
        setConvites((c.data || []) as Convite[]);
        setVisitantes((v.data || []) as Visitante[]);
        setVisitas((vis.data || []) as Visita[]);
    }, [currentUser.room_id, souPrincipal]);

    useEffect(() => { carrega(); }, [carrega]);

    async function executa(acao: () => Promise<string | void>) {
        setOcupado(true); setErro(''); setAviso('');
        try {
            const mensagem = await acao();
            if (mensagem) setAviso(mensagem);
            await carrega();
            onRefresh();
        } catch (e: any) {
            setErro(e.message || 'Falha na operação.');
        } finally {
            setOcupado(false);
        }
    }

    if (!currentUser.room_id || !room) {
        return (
            <div className="max-w-3xl mx-auto py-20 text-center">
                <Home size={48} className="mx-auto text-slate-700 mb-4" />
                <p className="text-slate-400 font-bold">Seu cadastro ainda não está ligado a uma unidade. Fale com a administração.</p>
            </div>
        );
    }

    const valorAtual = moradores.length >= 2 ? room.price_two : room.price_one;
    const cartao = 'bg-slate-900/60 border border-slate-800 rounded-3xl p-6 space-y-4';
    const campo = 'bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm text-white';
    const botao = 'px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 disabled:opacity-40 text-white text-xs font-black uppercase tracking-widest flex items-center gap-2';

    return (
        <div className="space-y-6 max-w-4xl mx-auto">
            <div className="flex items-center gap-3">
                <Home className="text-rose-500" size={28} />
                <div>
                    <h2 className="text-2xl font-black text-white uppercase tracking-tight">Minha unidade</h2>
                    <p className="text-xs text-slate-500 font-bold uppercase tracking-widest">{room.name}{room.ramal ? ` - ramal ${room.ramal}` : ''} - você é {souPrincipal ? 'o morador principal' : 'o segundo morador'}</p>
                </div>
            </div>

            {erro && <div className="p-4 bg-rose-500/10 border border-rose-500/30 text-rose-300 rounded-2xl flex items-center gap-3 text-sm font-bold"><AlertCircle size={18} />{erro}</div>}
            {aviso && <div className="p-4 bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 rounded-2xl text-sm font-bold">{aviso}</div>}

            <section className={cartao}>
                <h3 className="text-sm font-black text-white uppercase tracking-widest flex items-center gap-2"><Users size={16} />Moradores e valor</h3>
                <ul className="divide-y divide-slate-800">
                    {moradores.map(m => (
                        <li key={m.id} className="py-2 flex justify-between text-sm">
                            <span className="text-slate-200">{m.name}</span>
                            <span className="text-slate-500 uppercase text-[10px] font-black tracking-widest">{m.unit_role === 'principal' ? 'Principal' : 'Segundo'}</span>
                        </li>
                    ))}
                </ul>
                <div className="grid grid-cols-3 gap-3 text-center">
                    <div className="bg-slate-950 rounded-2xl p-3"><p className="text-[10px] text-slate-500 uppercase font-black">1 morador</p><p className="text-white font-black">{reais(room.price_one)}</p></div>
                    <div className="bg-slate-950 rounded-2xl p-3"><p className="text-[10px] text-slate-500 uppercase font-black">2 moradores</p><p className="text-white font-black">{reais(room.price_two)}</p></div>
                    <div className="bg-rose-950/30 border border-rose-500/20 rounded-2xl p-3"><p className="text-[10px] text-rose-400 uppercase font-black">Hoje</p><p className="text-white font-black">{reais(valorAtual)}</p></div>
                </div>
                <button onClick={onAbrirFaturas} className="text-xs font-black uppercase tracking-widest text-rose-400 hover:text-rose-300">Ver faturas da unidade</button>
            </section>

            {souPrincipal && (
                <section className={cartao}>
                    <h3 className="text-sm font-black text-white uppercase tracking-widest flex items-center gap-2"><Mail size={16} />Convidar o segundo morador</h3>
                    {moradores.length >= 2 ? (
                        <p className="text-sm text-slate-400">A unidade já tem 2 moradores.</p>
                    ) : (
                        <form className="flex flex-wrap gap-3" onSubmit={e => { e.preventDefault(); executa(async () => { await chama(`/api/units/${room.id}/convites`, 'POST', { email: emailConvidado }); setEmailConvidado(''); return 'Convite enviado por e-mail. O link vale 7 dias.'; }); }}>
                            <input type="email" required placeholder="E-mail do convidado" value={emailConvidado} onChange={e => setEmailConvidado(e.target.value)} className={`${campo} flex-1 min-w-[220px]`} />
                            <button disabled={ocupado} className={botao}><UserPlus size={14} />Convidar</button>
                        </form>
                    )}
                    {convites.length > 0 && (
                        <ul className="text-xs text-slate-400 space-y-1">
                            {convites.map(c => <li key={c.id}>{c.email} - {c.status}{c.status === 'pendente' ? ` (vale até ${dataBr(c.expires_at)})` : ''}</li>)}
                        </ul>
                    )}
                    <p className="text-xs text-slate-500">O convidado se cadastra pelo link, aceita as regras e envia a foto. A administração aprova.</p>
                </section>
            )}

            <section className={cartao}>
                <h3 className="text-sm font-black text-white uppercase tracking-widest flex items-center gap-2"><ScanFace size={16} />Minha foto de acesso</h3>
                <p className="text-sm text-slate-400">{rotuloBiometria[currentUser.biometria_status || 'ausente']}</p>
                {fotoDe === 'minha' ? (
                    <CapturaDeFoto
                        textoDoConsentimento="Autorizo o uso da minha imagem para o reconhecimento facial da porta, conforme o regulamento. A foto é apagada quando eu sair."
                        onConfirmar={async (imagem, consentimento) => { await chama('/api/biometria/foto', 'POST', { imagem, consentimento }); setFotoDe(null); setAviso('Foto enviada. A administração vai revisar.'); onRefresh(); }}
                    />
                ) : (
                    <button onClick={() => setFotoDe('minha')} className={botao}><Camera size={14} />{currentUser.biometria_status && currentUser.biometria_status !== 'ausente' ? 'Enviar outra foto' : 'Tirar minha foto'}</button>
                )}
            </section>

            <section className={cartao}>
                <h3 className="text-sm font-black text-white uppercase tracking-widest flex items-center gap-2"><Users size={16} />Visitantes da unidade</h3>
                <p className="text-xs text-slate-500">Até 2 visitantes cadastrados. Cada dia de visita tem um visitante, e a unidade tem até 2 dias por semana.</p>
                {visitantes.map(v => (
                    <div key={v.id} className="bg-slate-950 rounded-2xl p-4 space-y-3">
                        <div className="flex flex-wrap justify-between gap-2">
                            <div><p className="text-white font-bold text-sm">{v.name}</p><p className="text-xs text-slate-500">Doc. {v.document}{v.phone ? ` - ${v.phone}` : ''}</p></div>
                            <span className={`text-[10px] font-black uppercase px-2 py-1 rounded-lg border h-fit ${v.photo_path ? 'text-emerald-400 border-emerald-500/30' : 'text-amber-400 border-amber-500/30'}`}>{v.photo_path ? 'Com foto' : 'Sem foto'}</span>
                        </div>
                        {souPrincipal && (
                            <div className="flex flex-wrap gap-2 items-center">
                                <button onClick={() => setFotoDe(v.id)} className="px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-white text-[11px] font-black uppercase tracking-widest flex items-center gap-2"><Camera size={13} />Foto</button>
                                <input type="date" min={new Date().toISOString().slice(0, 10)} value={diaDaVisita[v.id] || ''} onChange={e => setDiaDaVisita({ ...diaDaVisita, [v.id]: e.target.value })} className={campo} />
                                <button disabled={ocupado || !diaDaVisita[v.id]} onClick={() => executa(async () => { await chama(`/api/units/${room.id}/visitas`, 'POST', { visitorId: v.id, date: diaDaVisita[v.id] }); return 'Visita agendada.'; })} className={botao}><CalendarPlus size={13} />Agendar</button>
                                <input placeholder="MAC do aparelho" value={macDoVisitante[v.id] || ''} onChange={e => setMacDoVisitante({ ...macDoVisitante, [v.id]: e.target.value })} className={`${campo} w-44`} />
                                <button disabled={ocupado || !macDoVisitante[v.id]} onClick={() => executa(async () => { await chama(`/api/units/${room.id}/visitantes/${v.id}/aparelhos`, 'POST', { mac: macDoVisitante[v.id] }); setMacDoVisitante({ ...macDoVisitante, [v.id]: '' }); return 'Aparelho do visitante cadastrado.'; })} className="px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-white text-[11px] font-black uppercase tracking-widest flex items-center gap-2"><Smartphone size={13} />Aparelho</button>
                            </div>
                        )}
                        {fotoDe === v.id && (
                            <CapturaDeFoto
                                textoDoConsentimento={`Confirmo que ${v.name} autorizou o uso da imagem para o reconhecimento facial na porta, apenas nos dias de visita.`}
                                onConfirmar={async (imagem, consentimento) => { await chama(`/api/units/${room.id}/visitantes/${v.id}/foto`, 'POST', { imagem, consentimento }); setFotoDe(null); setAviso('Foto do visitante enviada.'); await carrega(); }}
                            />
                        )}
                    </div>
                ))}
                {souPrincipal && visitantes.length < 2 && (
                    <form className="flex flex-wrap gap-3" onSubmit={e => { e.preventDefault(); executa(async () => { await chama(`/api/units/${room.id}/visitantes`, 'POST', novoVisitante); setNovoVisitante({ name: '', document: '', phone: '' }); return 'Visitante cadastrado. Envie a foto para liberar a entrada.'; }); }}>
                        <input required placeholder="Nome" value={novoVisitante.name} onChange={e => setNovoVisitante({ ...novoVisitante, name: e.target.value })} className={`${campo} flex-1 min-w-[150px]`} />
                        <input required placeholder="Documento" value={novoVisitante.document} onChange={e => setNovoVisitante({ ...novoVisitante, document: e.target.value })} className={`${campo} w-40`} />
                        <input placeholder="Telefone" value={novoVisitante.phone} onChange={e => setNovoVisitante({ ...novoVisitante, phone: e.target.value })} className={`${campo} w-40`} />
                        <button disabled={ocupado} className={botao}><UserPlus size={14} />Cadastrar</button>
                    </form>
                )}
                {visitas.length > 0 && (
                    <div>
                        <p className="text-[10px] font-black uppercase tracking-widest text-slate-500 mb-2">Próximas visitas</p>
                        <ul className="space-y-1 text-sm">
                            {visitas.map(v => (
                                <li key={v.id} className="flex items-center justify-between text-slate-300">
                                    <span>{dataBr(v.visit_date)} - {visitantes.find(x => x.id === v.visitor_id)?.name || 'Visitante'}</span>
                                    {souPrincipal && <button title="Cancelar visita" disabled={ocupado} onClick={() => executa(async () => { await chama(`/api/units/${room.id}/visitas/${v.id}`, 'DELETE'); return 'Visita cancelada.'; })} className="text-slate-500 hover:text-rose-400"><X size={14} /></button>}
                                </li>
                            ))}
                        </ul>
                    </div>
                )}
            </section>

            <section className={cartao}>
                <h3 className="text-sm font-black text-white uppercase tracking-widest flex items-center gap-2"><LogOut size={16} />Aviso de saída</h3>
                {currentUser.data_saida ? (
                    <p className="text-sm text-slate-300 flex items-center gap-2"><CheckCircle2 size={16} className="text-emerald-400" />Saída avisada para {dataBr(currentUser.data_saida)}. O mês da saída é cobrado inteiro.</p>
                ) : (
                    <form className="flex flex-wrap items-center gap-3" onSubmit={e => { e.preventDefault(); if (!window.confirm(`Avisar a saída para ${dataBr(dataSaida)}? O mês da saída é cobrado inteiro.`)) return; executa(async () => { await chama(`/api/residents/${currentUser.id}/saida`, 'POST', { dataSaida }); return 'Saída avisada.'; }); }}>
                        <input type="date" required min={somaDias(30)} value={dataSaida} onChange={e => setDataSaida(e.target.value)} className={campo} />
                        <button disabled={ocupado || !dataSaida} className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-white text-xs font-black uppercase tracking-widest">Avisar saída</button>
                        <span className="text-xs text-slate-500">Aviso mínimo de 30 dias. A caução quita o último mês.</span>
                    </form>
                )}
            </section>
            {ocupado && <div className="fixed bottom-6 right-6 bg-slate-900 border border-slate-700 rounded-full p-3"><Loader2 className="animate-spin text-rose-500" size={20} /></div>}
        </div>
    );
}
