import React, { useCallback, useEffect, useState } from 'react';
import { Zap, Droplets, AlertTriangle, Loader2, Gauge } from 'lucide-react';
import { supabase } from '../lib/supabase';
import { apiFetch } from '../lib/localApi';
import { Resident, Room } from '../types';
import { avisoDeConsumo, valorDoConsumo } from '../lib/regras/consumo';

interface ConsumoViewProps {
    currentUser: Resident;
    rooms: Room[];
    isAdmin: boolean;
}

interface Ponto { id: string; room_id: string; kind: 'energia' | 'agua'; label: string; unit: string; active: boolean }
interface DiaDeConsumo { point_id: string; dia: string; consumo: number }
interface Fechamento { id: string; point_id: string; reference_month: string; consumo: number; estimado: boolean; tarifa_usada: number; valor: number }
interface Tarifa { id: string; kind: 'energia' | 'agua'; valor_unit: number; valid_from: string }
interface UltimaLeitura { point_id: string; read_at: string; acumulado: number }

const rotulo = { energia: 'Energia', agua: 'Água' } as const;
const reais = (v: number) => v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
const num = (v: number) => v.toLocaleString('pt-BR', { maximumFractionDigits: 1 });
const mesBr = (v: string) => `${v.slice(5, 7)}/${v.slice(0, 4)}`;
const mesAtual = () => new Date().toLocaleDateString('en-CA', { timeZone: 'America/Sao_Paulo' }).slice(0, 7);
const mesDeslocado = (mes: string, delta: number) => { const [a, m] = mes.split('-').map(Number); return new Date(Date.UTC(a, m - 1 + delta, 1)).toISOString().slice(0, 7); };

// Morador: consumo do mes, grafico diario, comparacao e historico. Admin: por unidade, tarifas e estado dos medidores
// (US-073, US-078).
export function ConsumoView({ currentUser, rooms, isAdmin }: ConsumoViewProps) {
    const [pontos, setPontos] = useState<Ponto[]>([]);
    const [dias, setDias] = useState<DiaDeConsumo[]>([]);
    const [fechamentos, setFechamentos] = useState<Fechamento[]>([]);
    const [tarifas, setTarifas] = useState<Tarifa[]>([]);
    const [leituras, setLeituras] = useState<UltimaLeitura[]>([]);
    const [carregando, setCarregando] = useState(true);
    const [erro, setErro] = useState('');
    const [aviso, setAviso] = useState('');
    const [unidadeId, setUnidadeId] = useState(currentUser.room_id || '');
    const [novaTarifa, setNovaTarifa] = useState({ tipo: 'energia', valor: '', desde: new Date().toISOString().slice(0, 10) });
    const [mesParaFechar, setMesParaFechar] = useState(mesDeslocado(mesAtual(), -1));

    const mes = mesAtual();
    const mesAnterior = mesDeslocado(mes, -1);

    const carrega = useCallback(async () => {
        setCarregando(true); setErro('');
        const desde = `${mesDeslocado(mes, -1)}-01`;
        const [p, d, f, t] = await Promise.all([
            supabase.from('iot_meter_points').select('id, room_id, kind, label, unit, active').order('label'),
            supabase.from('iot_consumo_diario').select('point_id, dia, consumo').gte('dia', desde),
            supabase.from('utility_closings').select('id, point_id, reference_month, consumo, estimado, tarifa_usada, valor').order('reference_month', { ascending: false }).limit(200),
            supabase.from('utility_tariffs').select('id, kind, valor_unit, valid_from').order('valid_from', { ascending: false })
        ]);
        const falha = p.error || d.error || f.error || t.error;
        if (falha) {
            setErro(/42P01|iot_|utility_/.test(`${falha.code} ${falha.message}`) ? 'O consumo ainda não está disponível neste ambiente (migrações 09 e 15 não aplicadas).' : falha.message);
        }
        const listaDePontos = (p.data || []) as Ponto[];
        setPontos(listaDePontos);
        setDias((d.data || []) as DiaDeConsumo[]);
        setFechamentos((f.data || []) as Fechamento[]);
        setTarifas((t.data || []) as Tarifa[]);

        if (isAdmin && listaDePontos.length > 0) {
            const ultimas = await Promise.all(listaDePontos.map(async (ponto) => {
                const { data } = await supabase.from('iot_readings').select('point_id, read_at, acumulado').eq('point_id', ponto.id).order('read_at', { ascending: false }).limit(1).maybeSingle();
                return data as UltimaLeitura | null;
            }));
            setLeituras(ultimas.filter(Boolean) as UltimaLeitura[]);
        }
        setCarregando(false);
    }, [isAdmin, mes]);

    useEffect(() => { carrega(); }, [carrega]);

    async function chama(caminho: string, corpo: Record<string, unknown>, mensagem: string | ((d: any) => string)) {
        setErro(''); setAviso('');
        try {
            const r = await apiFetch(caminho, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corpo) });
            const dados = await r.json().catch(() => ({}));
            if (!r.ok || dados.success === false) throw new Error(dados.error || `Erro ${r.status}`);
            setAviso(typeof mensagem === 'function' ? mensagem(dados) : mensagem);
            await carrega();
        } catch (e: any) { setErro(e.message); }
    }

    const tarifaVigente = (kind: string) => tarifas.find(t => t.kind === kind && t.valid_from <= new Date().toISOString().slice(0, 10));
    const pontosDaUnidade = pontos.filter(p => p.room_id === unidadeId && p.active);
    const nomeDaUnidade = rooms.find(r => r.id === unidadeId)?.name || '';

    function resumoDe(kind: 'energia' | 'agua') {
        const ids = pontosDaUnidade.filter(p => p.kind === kind).map(p => p.id);
        const somaDoMes = (m: string) => dias.filter(x => ids.includes(x.point_id) && x.dia.startsWith(m)).reduce((s, x) => s + Number(x.consumo), 0);
        const atual = somaDoMes(mes);
        const anterior = somaDoMes(mesAnterior);
        const historico = fechamentos.filter(f => ids.includes(f.point_id)).map(f => Number(f.consumo));
        const tarifa = tarifaVigente(kind);
        const porDia: Record<string, number> = {};
        dias.filter(x => ids.includes(x.point_id) && x.dia.startsWith(mes)).forEach(x => { porDia[x.dia] = (porDia[x.dia] || 0) + Number(x.consumo); });
        return { ids, atual, anterior, tarifa, estimado: tarifa ? valorDoConsumo(atual, Number(tarifa.valor_unit)) : null, aviso: avisoDeConsumo(atual, historico), porDia, unidade: pontosDaUnidade.find(p => p.kind === kind)?.unit || '' };
    }

    const cartao = 'bg-slate-900/60 border border-slate-800 rounded-3xl p-6';
    const campo = 'bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm text-white';

    return (
        <div className="space-y-6 max-w-5xl mx-auto">
            <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                    <Gauge className="text-rose-500" size={28} />
                    <div>
                        <h2 className="text-2xl font-black text-white uppercase tracking-tight">Consumo</h2>
                        <p className="text-xs text-slate-500 font-bold uppercase tracking-widest">{isAdmin ? 'Por unidade, tarifas e medidores' : `Energia e água de ${nomeDaUnidade || 'sua unidade'}`}</p>
                    </div>
                </div>
                {isAdmin && (
                    <select value={unidadeId} onChange={e => setUnidadeId(e.target.value)} className={campo}>
                        <option value="">Escolha a unidade</option>
                        {rooms.filter(r => pontos.some(p => p.room_id === r.id)).map(r => <option key={r.id} value={r.id}>{r.name}</option>)}
                    </select>
                )}
            </div>

            {erro && <div className="p-4 bg-rose-500/10 border border-rose-500/30 text-rose-300 rounded-2xl text-sm font-bold">{erro}</div>}
            {aviso && <div className="p-4 bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 rounded-2xl text-sm font-bold">{aviso}</div>}
            {carregando && <div className="flex justify-center py-10"><Loader2 className="animate-spin text-rose-500" size={30} /></div>}

            {!carregando && unidadeId && pontosDaUnidade.length === 0 && (
                <p className="text-center text-slate-500 text-xs font-bold uppercase tracking-widest py-10">Esta unidade ainda não tem medidor cadastrado</p>
            )}

            {!carregando && pontosDaUnidade.length > 0 && (['energia', 'agua'] as const).map(kind => {
                const r = resumoDe(kind);
                if (r.ids.length === 0) return null;
                const maior = Math.max(1, ...Object.values(r.porDia));
                const diasDoMes = new Date(Number(mes.slice(0, 4)), Number(mes.slice(5, 7)), 0).getDate();
                const variacao = r.anterior > 0 ? Math.round(((r.atual - r.anterior) / r.anterior) * 100) : null;
                return (
                    <section key={kind} className={`${cartao} space-y-4`}>
                        <div className="flex items-center justify-between">
                            <h3 className="text-sm font-black text-white uppercase tracking-widest flex items-center gap-2">{kind === 'energia' ? <Zap size={16} className="text-amber-400" /> : <Droplets size={16} className="text-sky-400" />}{rotulo[kind]} em {mesBr(mes)}</h3>
                            {r.aviso.foraDoNormal && <span className="text-[11px] font-black uppercase text-amber-400 flex items-center gap-1"><AlertTriangle size={13} />Acima do normal</span>}
                        </div>
                        <div className="grid grid-cols-3 gap-3 text-center">
                            <div className="bg-slate-950 rounded-2xl p-3"><p className="text-[10px] text-slate-500 uppercase font-black">Até agora</p><p className="text-white font-black">{num(r.atual)} {r.unidade}</p></div>
                            <div className="bg-slate-950 rounded-2xl p-3"><p className="text-[10px] text-slate-500 uppercase font-black">Mês passado</p><p className="text-white font-black">{num(r.anterior)} {r.unidade}</p>{variacao !== null && <p className={`text-[11px] font-bold ${variacao > 0 ? 'text-amber-400' : 'text-emerald-400'}`}>{variacao > 0 ? '+' : ''}{variacao}%</p>}</div>
                            <div className="bg-slate-950 rounded-2xl p-3"><p className="text-[10px] text-slate-500 uppercase font-black">Valor estimado</p><p className="text-white font-black">{r.estimado == null ? 'sem tarifa' : reais(r.estimado)}</p></div>
                        </div>
                        {r.aviso.foraDoNormal && r.aviso.media != null && <p className="text-xs text-amber-300">O consumo deste mês já passa em mais de 50% a média dos meses fechados ({num(r.aviso.media)} {r.unidade}). Vale conferir torneiras, ar-condicionado e aparelhos ligados.</p>}
                        <div>
                            <p className="text-[10px] text-slate-500 uppercase font-black mb-2">Por dia</p>
                            <div className="flex items-end gap-[2px] h-28">
                                {Array.from({ length: diasDoMes }, (_, i) => {
                                    const dia = `${mes}-${String(i + 1).padStart(2, '0')}`;
                                    const v = r.porDia[dia] || 0;
                                    return <div key={dia} title={`${String(i + 1).padStart(2, '0')}: ${num(v)} ${r.unidade}`} className={`flex-1 rounded-t ${kind === 'energia' ? 'bg-amber-500/70' : 'bg-sky-500/70'}`} style={{ height: `${Math.max(2, (v / maior) * 100)}%`, opacity: v ? 1 : 0.2 }} />;
                                })}
                            </div>
                        </div>
                        <div>
                            <p className="text-[10px] text-slate-500 uppercase font-black mb-2">Meses fechados</p>
                            <ul className="text-sm divide-y divide-slate-800">
                                {fechamentos.filter(f => r.ids.includes(f.point_id)).slice(0, 6).map(f => (
                                    <li key={f.id} className="py-1.5 flex justify-between text-slate-300"><span>{mesBr(f.reference_month)}{f.estimado ? ' (estimado)' : ''}</span><span>{num(Number(f.consumo))} {r.unidade} - {reais(Number(f.valor))}</span></li>
                                ))}
                                {!fechamentos.some(f => r.ids.includes(f.point_id)) && <li className="py-1.5 text-slate-500 text-xs">Nenhum mês fechado ainda.</li>}
                            </ul>
                        </div>
                    </section>
                );
            })}

            {isAdmin && (
                <>
                    <section className={`${cartao} space-y-3`}>
                        <h3 className="text-sm font-black text-white uppercase tracking-widest">Tarifa vigente</h3>
                        <p className="text-xs text-slate-500">Você digita o valor. Mudar a tarifa vale daqui para frente: mês fechado guarda a tarifa que usou.</p>
                        <form className="flex flex-wrap items-end gap-3" onSubmit={e => { e.preventDefault(); chama('/api/consumo/tarifas', { tipo: novaTarifa.tipo, valorUnitario: Number(novaTarifa.valor.replace(',', '.')), vigenteDesde: novaTarifa.desde }, 'Tarifa cadastrada.'); }}>
                            <select value={novaTarifa.tipo} onChange={e => setNovaTarifa({ ...novaTarifa, tipo: e.target.value })} className={campo}><option value="energia">Energia (R$/kWh)</option><option value="agua">Água (R$/m³)</option></select>
                            <input required inputMode="decimal" placeholder="Valor" value={novaTarifa.valor} onChange={e => setNovaTarifa({ ...novaTarifa, valor: e.target.value })} className={`${campo} w-28`} />
                            <input type="date" required value={novaTarifa.desde} onChange={e => setNovaTarifa({ ...novaTarifa, desde: e.target.value })} className={campo} />
                            <button className="px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-black uppercase tracking-widest">Cadastrar</button>
                        </form>
                        <ul className="text-sm divide-y divide-slate-800">
                            {tarifas.slice(0, 6).map(t => <li key={t.id} className="py-1.5 flex justify-between text-slate-300"><span>{rotulo[t.kind]} desde {t.valid_from.split('-').reverse().join('/')}</span><span>{Number(t.valor_unit).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 4 })}</span></li>)}
                            {tarifas.length === 0 && <li className="py-1.5 text-slate-500 text-xs">Nenhuma tarifa cadastrada: sem ela o fechamento pula os medidores.</li>}
                        </ul>
                    </section>

                    <section className={`${cartao} space-y-3`}>
                        <h3 className="text-sm font-black text-white uppercase tracking-widest">Fechamento do mês</h3>
                        <p className="text-xs text-slate-500">Roda sozinho no dia 1 quando as rotinas estão ligadas. Aqui você fecha na mão (não repete mês já fechado) e os itens vão para as faturas em rascunho do mês seguinte.</p>
                        <div className="flex flex-wrap gap-3 items-center">
                            <input type="month" value={mesParaFechar} onChange={e => setMesParaFechar(e.target.value)} className={campo} />
                            <button onClick={() => chama('/api/consumo/fechamento', { mes: mesParaFechar }, (d) => `Fechados ${d.fechados}; pulados ${d.pulados?.length || 0}; itens anexados nas faturas ${d.itensAnexados || 0}.`)} className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-white text-xs font-black uppercase tracking-widest">Fechar mês</button>
                        </div>
                    </section>

                    <section className={`${cartao} space-y-3`}>
                        <h3 className="text-sm font-black text-white uppercase tracking-widest">Estado dos medidores</h3>
                        <table className="w-full text-sm">
                            <thead><tr className="text-left text-[10px] font-black uppercase tracking-widest text-slate-500"><th className="py-2">Unidade</th><th>Medidor</th><th>Última leitura</th><th>Leitura</th><th /></tr></thead>
                            <tbody>
                                {pontos.map(p => {
                                    const l = leituras.find(x => x.point_id === p.id);
                                    const atrasada = !l || Date.now() - new Date(l.read_at).getTime() > 6 * 3600 * 1000;
                                    return (
                                        <tr key={p.id} className="border-t border-slate-800/60">
                                            <td className="py-2 text-slate-300">{rooms.find(r => r.id === p.room_id)?.name || '-'}</td>
                                            <td className="text-slate-300">{rotulo[p.kind]} - {p.label}</td>
                                            <td className={atrasada ? 'text-amber-400 font-bold' : 'text-slate-300'}>{l ? new Date(l.read_at).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' }) : 'sem leitura'}</td>
                                            <td className="text-slate-300">{l ? `${num(Number(l.acumulado))} ${p.unit}` : '-'}</td>
                                            <td className="text-right"><button onClick={() => chama('/api/iot/comandos', { pointId: p.id }, 'Leitura pedida ao agente.')} className="text-[11px] font-black uppercase tracking-widest text-rose-400 hover:text-rose-300">Ler agora</button></td>
                                        </tr>
                                    );
                                })}
                                {pontos.length === 0 && <tr><td colSpan={5} className="py-6 text-center text-slate-500 text-xs">Nenhum medidor cadastrado.</td></tr>}
                            </tbody>
                        </table>
                    </section>
                </>
            )}
        </div>
    );
}
