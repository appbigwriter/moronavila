import React, { useState } from 'react';
import { Building2, Save, CheckCircle2, AlertTriangle } from 'lucide-react';
import { supabase } from '../lib/supabase';
import { Room } from '../types';
import { PRECOS_DO_SITE, confereComOSite } from '../lib/regras/precos';

interface UnidadesViewProps {
    rooms: Room[];
    onRefresh: () => void;
}

interface Edicao { price_one: string; price_two: string; ramal: string }

const reais = (v: number | null) => (v == null ? '-' : v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL', minimumFractionDigits: 0 }));
const numero = (v: string) => (v.trim() === '' ? null : Number(v.replace(',', '.')));

// Administrador: tipo, preco para 1 e para 2 moradores e ramal de cada unidade (US-028)
export function UnidadesView({ rooms, onRefresh }: UnidadesViewProps) {
    const unidades = rooms.filter(r => !r.is_common_area);
    const [edicoes, setEdicoes] = useState<Record<string, Edicao>>({});
    const [salvando, setSalvando] = useState<string | null>(null);
    const [erro, setErro] = useState('');
    const [aviso, setAviso] = useState('');

    const valorDe = (r: Room): Edicao => edicoes[r.id] || {
        price_one: r.price_one == null ? '' : String(r.price_one),
        price_two: r.price_two == null ? '' : String(r.price_two),
        ramal: r.ramal || ''
    };

    async function salva(r: Room) {
        const e = valorDe(r);
        const um = numero(e.price_one);
        const dois = numero(e.price_two);
        if ((um != null && (!Number.isFinite(um) || um <= 0)) || (dois != null && (!Number.isFinite(dois) || dois <= 0))) {
            setErro('Os preços precisam ser números maiores que zero.');
            return;
        }
        setSalvando(r.id); setErro(''); setAviso('');
        const { error } = await supabase.from('rooms').update({ price_one: um, price_two: dois, ramal: e.ramal.trim() || null }).eq('id', r.id);
        setSalvando(null);
        if (error) {
            setErro(error.code === '23505' ? 'Este ramal já é de outra unidade.' : /ramal/.test(error.message) ? 'O ramal ainda não está disponível neste ambiente (migração 12 não aplicada).' : error.message);
            return;
        }
        setEdicoes(({ [r.id]: _, ...resto }) => resto);
        setAviso(`${r.name} atualizada.`);
        onRefresh();
    }

    return (
        <div className="space-y-6 max-w-5xl mx-auto">
            <div className="flex items-center gap-3">
                <Building2 className="text-rose-500" size={28} />
                <div>
                    <h2 className="text-2xl font-black text-white uppercase tracking-tight">Unidades e valores</h2>
                    <p className="text-xs text-slate-500 font-bold uppercase tracking-widest">A cobrança mensal usa estes valores</p>
                </div>
            </div>

            <div className="bg-slate-900/60 border border-slate-800 rounded-3xl p-5">
                <p className="text-[10px] font-black uppercase tracking-widest text-slate-500 mb-2">Valores publicados no site</p>
                <div className="grid sm:grid-cols-4 gap-3 text-sm">
                    {PRECOS_DO_SITE.map(p => (
                        <div key={p.tipo} className="bg-slate-950 rounded-2xl p-3">
                            <p className="text-slate-300 font-bold text-xs">{p.tipo}</p>
                            <p className="text-white font-black">{reais(p.um)}{p.dois ? ` / ${reais(p.dois)}` : ' (até 2 pessoas)'}</p>
                        </div>
                    ))}
                </div>
            </div>

            {erro && <div className="p-4 bg-rose-500/10 border border-rose-500/30 text-rose-300 rounded-2xl text-sm font-bold">{erro}</div>}
            {aviso && <div className="p-4 bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 rounded-2xl text-sm font-bold">{aviso}</div>}

            <div className="space-y-3">
                {unidades.map(r => {
                    const e = valorDe(r);
                    const conferencia = confereComOSite(numero(e.price_one), numero(e.price_two));
                    return (
                        <div key={r.id} className="bg-slate-900/60 border border-slate-800 rounded-3xl p-5 flex flex-wrap items-end gap-4">
                            <div className="min-w-[160px] flex-1">
                                <p className="text-white font-black">{r.name}</p>
                                <p className="text-xs text-slate-500">{r.type}</p>
                            </div>
                            <label className="text-[10px] font-black uppercase tracking-widest text-slate-500">1 morador
                                <input inputMode="decimal" value={e.price_one} onChange={ev => setEdicoes({ ...edicoes, [r.id]: { ...e, price_one: ev.target.value } })} className="block mt-1 w-28 bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm text-white" />
                            </label>
                            <label className="text-[10px] font-black uppercase tracking-widest text-slate-500">2 moradores
                                <input inputMode="decimal" value={e.price_two} onChange={ev => setEdicoes({ ...edicoes, [r.id]: { ...e, price_two: ev.target.value } })} className="block mt-1 w-28 bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm text-white" />
                            </label>
                            <label className="text-[10px] font-black uppercase tracking-widest text-slate-500">Ramal
                                <input value={e.ramal} onChange={ev => setEdicoes({ ...edicoes, [r.id]: { ...e, ramal: ev.target.value } })} className="block mt-1 w-24 bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm text-white" />
                            </label>
                            <div className="text-[11px] font-bold w-44">
                                {conferencia.confere
                                    ? <span className="text-emerald-400 flex items-center gap-1"><CheckCircle2 size={13} />Confere: {conferencia.tipo}</span>
                                    : <span className="text-amber-400 flex items-center gap-1"><AlertTriangle size={13} />Diferente do site</span>}
                            </div>
                            <button disabled={salvando === r.id || !edicoes[r.id]} onClick={() => salva(r)} className="px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 disabled:opacity-30 text-white text-xs font-black uppercase tracking-widest flex items-center gap-2"><Save size={14} />Salvar</button>
                        </div>
                    );
                })}
                {unidades.length === 0 && <p className="text-slate-500 text-sm">Nenhuma unidade cadastrada.</p>}
            </div>
        </div>
    );
}
