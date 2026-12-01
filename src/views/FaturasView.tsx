import React, { useCallback, useEffect, useState } from 'react';
import { Receipt, Copy, CheckCircle2, Loader2, AlertCircle, Send, FilePlus2 } from 'lucide-react';
import { supabase } from '../lib/supabase';
import { apiFetch } from '../lib/localApi';
import { Resident, Room } from '../types';

interface ItemDaFatura {
    id: string;
    tipo: string;
    descricao: string;
    quantidade: number;
    valor: number;
    detalhes?: Record<string, any>;
}

interface Fatura {
    id: string;
    room_id: string;
    resident_id: string;
    kind: 'entrada' | 'mensal' | 'saida';
    reference_month: string;
    due_date: string | null;
    status: 'rascunho' | 'emitida' | 'paga' | 'vencida' | 'cancelada';
    total: number;
    devolucao: number;
    pix_qr_code: string | null;
    pix_copy_paste: string | null;
    items: ItemDaFatura[];
}

interface FaturasViewProps {
    currentUser: Resident;
    residents: Resident[];
    rooms: Room[];
    isAdmin: boolean;
}

const rotuloDoTipo: Record<string, string> = { entrada: 'Entrada', mensal: 'Mensal', saida: 'Saída' };
const corDoStatus: Record<string, string> = {
    rascunho: 'bg-slate-500/10 text-slate-300 border-slate-500/30',
    emitida: 'bg-amber-500/10 text-amber-400 border-amber-500/30',
    paga: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30',
    vencida: 'bg-rose-500/10 text-rose-400 border-rose-500/30',
    cancelada: 'bg-slate-700/30 text-slate-500 border-slate-700'
};

const reais = (valor: number) => Number(valor || 0).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
const dataBr = (valor?: string | null) => (valor ? valor.slice(0, 10).split('-').reverse().join('/') : '-');
const mesBr = (valor: string) => `${valor.slice(5, 7)}/${valor.slice(0, 4)}`;

export function FaturasView({ currentUser, residents, rooms, isAdmin }: FaturasViewProps) {
    const [faturas, setFaturas] = useState<Fatura[]>([]);
    const [carregando, setCarregando] = useState(true);
    const [erro, setErro] = useState('');
    const [aviso, setAviso] = useState('');
    const [copiada, setCopiada] = useState<string | null>(null);
    const [ocupada, setOcupada] = useState(false);

    const [competencia, setCompetencia] = useState(new Date().toISOString().slice(0, 7));
    const [emitirAoCriar, setEmitirAoCriar] = useState(false);
    const [saidaResidentId, setSaidaResidentId] = useState('');
    const [saidaDanos, setSaidaDanos] = useState('0');

    const souPrincipal = currentUser.unit_role === 'principal';

    const carrega = useCallback(async () => {
        setCarregando(true);
        setErro('');
        const { data, error } = await supabase
            .from('invoices')
            .select('*, items:invoice_items(*)')
            .order('reference_month', { ascending: false })
            .order('created_at', { ascending: false });
        if (error) {
            setErro(/invoices|42P01/.test(error.message)
                ? 'As faturas ainda não estão disponíveis neste ambiente (migração de cobrança não aplicada).'
                : error.message);
            setFaturas([]);
        } else {
            setFaturas((data || []) as Fatura[]);
        }
        setCarregando(false);
    }, []);

    useEffect(() => { carrega(); }, [carrega]);

    async function chama(caminho: string, corpo: Record<string, unknown>, sucesso: string | ((dados: any) => string)) {
        setOcupada(true);
        setErro('');
        setAviso('');
        try {
            const resposta = await apiFetch(caminho, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corpo) });
            const dados = await resposta.json().catch(() => ({}));
            if (!resposta.ok || dados.success === false) throw new Error(dados.error || `Erro ${resposta.status}`);
            setAviso(typeof sucesso === 'function' ? sucesso(dados) : sucesso);
            await carrega();
        } catch (e: any) {
            setErro(e.message || 'Falha na operação.');
        } finally {
            setOcupada(false);
        }
    }

    const copiar = (fatura: Fatura) => {
        if (!fatura.pix_copy_paste) return;
        navigator.clipboard.writeText(fatura.pix_copy_paste);
        setCopiada(fatura.id);
        setTimeout(() => setCopiada(null), 2000);
    };

    const nomeDaUnidade = (id: string) => rooms.find(r => r.id === id)?.name || 'Unidade';
    const principais = residents.filter(r => r.unit_role === 'principal' && r.data_saida);

    return (
        <div className="space-y-6 max-w-5xl mx-auto">
            <div className="flex items-center gap-3">
                <Receipt className="text-rose-500" size={28} />
                <div>
                    <h2 className="text-2xl font-black text-white uppercase tracking-tight">Faturas</h2>
                    <p className="text-xs text-slate-500 font-bold uppercase tracking-widest">
                        {isAdmin ? 'Todas as unidades' : souPrincipal ? 'Fatura da sua unidade, em seu nome' : 'Fatura da sua unidade (somente consulta)'}
                    </p>
                </div>
            </div>

            {erro && <div className="p-4 bg-rose-500/10 border border-rose-500/30 text-rose-300 rounded-2xl flex items-center gap-3 text-sm font-bold"><AlertCircle size={18} />{erro}</div>}
            {aviso && <div className="p-4 bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 rounded-2xl text-sm font-bold">{aviso}</div>}

            {isAdmin && (
                <div className="grid md:grid-cols-2 gap-4">
                    <div className="bg-slate-900/60 border border-slate-800 rounded-3xl p-6 space-y-3">
                        <h3 className="text-sm font-black text-white uppercase tracking-widest">Faturas mensais</h3>
                        <p className="text-xs text-slate-500">Cria uma fatura por unidade, em nome do principal, pelo número de moradores ativos. Repetir não duplica. Nasce como rascunho para você revisar.</p>
                        <div className="flex flex-wrap items-center gap-3">
                            <input type="month" value={competencia} onChange={e => setCompetencia(e.target.value)} className="bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm text-white" />
                            <label className="flex items-center gap-2 text-xs text-slate-400"><input type="checkbox" checked={emitirAoCriar} onChange={e => setEmitirAoCriar(e.target.checked)} />Emitir no Asaas ao criar</label>
                            <button disabled={ocupada} onClick={() => chama('/api/faturas/mensal', { competencia, emitir: emitirAoCriar }, (d: any) => `Criadas ${d.criadas}; já existiam ${d.jaExistiam}; puladas ${d.puladas?.length || 0}.`)}
                                className="px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-black uppercase tracking-widest flex items-center gap-2 disabled:opacity-50">
                                <FilePlus2 size={14} /> Gerar
                            </button>
                        </div>
                    </div>
                    <div className="bg-slate-900/60 border border-slate-800 rounded-3xl p-6 space-y-3">
                        <h3 className="text-sm font-black text-white uppercase tracking-widest">Fatura de saída</h3>
                        <p className="text-xs text-slate-500">A caução paga o último período; danos descontam; o que sobra volta ao morador.</p>
                        <div className="flex flex-wrap items-center gap-3">
                            <select value={saidaResidentId} onChange={e => setSaidaResidentId(e.target.value)} className="bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm text-white">
                                <option value="">Principal com saída avisada</option>
                                {principais.map(p => <option key={p.id} value={p.id}>{p.name} - saída {dataBr(p.data_saida)}</option>)}
                            </select>
                            <input type="number" min="0" step="0.01" value={saidaDanos} onChange={e => setSaidaDanos(e.target.value)} className="w-28 bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm text-white" title="Danos (R$)" />
                            <button disabled={ocupada || !saidaResidentId} onClick={() => chama('/api/faturas/saida', { residentId: saidaResidentId, danos: Number(saidaDanos) || 0 }, (d: any) => `Fatura de saída criada: cobrar ${reais(d.total)}, devolver ${reais(d.devolucao)}.`)}
                                className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-white text-xs font-black uppercase tracking-widest disabled:opacity-50">Criar</button>
                        </div>
                    </div>
                </div>
            )}

            {carregando ? (
                <div className="flex justify-center py-16"><Loader2 className="animate-spin text-rose-500" size={36} /></div>
            ) : faturas.length === 0 ? (
                <div className="py-20 text-center border-2 border-dashed border-slate-800 rounded-[2rem]">
                    <Receipt size={48} className="mx-auto text-slate-800 mb-4" />
                    <p className="text-slate-500 font-bold text-xs uppercase tracking-widest">Nenhuma fatura ainda</p>
                </div>
            ) : (
                <div className="space-y-4">
                    {faturas.map(f => {
                        const podePagar = (souPrincipal || isAdmin) && (f.status === 'emitida' || f.status === 'vencida') && f.pix_copy_paste;
                        return (
                            <div key={f.id} className="bg-slate-900/60 border border-slate-800 rounded-3xl p-6">
                                <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
                                    <div>
                                        <div className="flex items-center gap-2 flex-wrap">
                                            <span className="text-[10px] font-black uppercase tracking-widest text-slate-500">{rotuloDoTipo[f.kind] || f.kind}</span>
                                            <span className="text-lg font-black text-white">{mesBr(f.reference_month)}</span>
                                            {isAdmin && <span className="text-xs text-slate-500">{nomeDaUnidade(f.room_id)}</span>}
                                        </div>
                                        <p className="text-xs text-slate-500 mt-1">Vencimento {dataBr(f.due_date)}</p>
                                    </div>
                                    <div className="text-right">
                                        <span className={`text-[10px] font-black uppercase px-2 py-1 rounded-lg border ${corDoStatus[f.status]}`}>{f.status}</span>
                                        <div className="text-2xl font-black text-white mt-2">{reais(f.total)}</div>
                                        {Number(f.devolucao) > 0 && <div className="text-xs text-emerald-400 font-bold">Devolução de {reais(f.devolucao)}</div>}
                                    </div>
                                </div>

                                <table className="w-full text-sm">
                                    <tbody>
                                        {(f.items || []).map(item => (
                                            <tr key={item.id} className="border-t border-slate-800/60">
                                                <td className="py-2 text-slate-300">{item.descricao}</td>
                                                <td className={`py-2 text-right font-bold ${Number(item.valor) < 0 ? 'text-emerald-400' : 'text-white'}`}>{reais(item.valor)}</td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>

                                {podePagar && (
                                    <div className="mt-4 flex flex-col md:flex-row gap-4 items-start">
                                        {f.pix_qr_code && <img alt="QR Code PIX" className="w-36 h-36 bg-white p-2 rounded-xl" src={`data:image/png;base64,${f.pix_qr_code}`} />}
                                        <div className="flex-1 min-w-0">
                                            <p className="text-[10px] font-black text-slate-500 uppercase tracking-widest mb-1">PIX copia e cola</p>
                                            <p className="text-[11px] font-mono text-slate-400 break-all bg-slate-950 border border-slate-800 rounded-xl p-3">{f.pix_copy_paste}</p>
                                            <button onClick={() => copiar(f)} className="mt-2 px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-black uppercase tracking-widest flex items-center gap-2">
                                                {copiada === f.id ? <><CheckCircle2 size={14} /> Copiado</> : <><Copy size={14} /> Copiar código</>}
                                            </button>
                                        </div>
                                    </div>
                                )}
                                {!souPrincipal && !isAdmin && (f.status === 'emitida' || f.status === 'vencida') && (
                                    <p className="mt-4 text-xs text-slate-500">O pagamento é feito pelo morador principal da unidade.</p>
                                )}
                                {isAdmin && f.status === 'rascunho' && (
                                    <button disabled={ocupada} onClick={() => chama(`/api/faturas/${f.id}/emitir`, {}, 'Fatura emitida.')}
                                        className="mt-4 px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-black uppercase tracking-widest flex items-center gap-2 disabled:opacity-50">
                                        <Send size={14} /> Revisei, emitir
                                    </button>
                                )}
                            </div>
                        );
                    })}
                </div>
            )}
        </div>
    );
}
