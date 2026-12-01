import React, { useEffect, useState } from 'react';
import { Wifi, Router, AlertTriangle, ShieldCheck, Laptop, Smartphone, Trash2, Download, Ban, PauseCircle, PlayCircle, Tv, Tablet, Gamepad2, HelpCircle } from 'lucide-react';
import { Resident, Device, UserRole } from '../types';
import { deleteDevice } from '../lib/database';
import { supabase } from '../lib/supabase';
import { apiFetch } from '../lib/localApi';
import { estadoDeRede } from '../lib/regras/rede';

interface InternetViewProps {
    residents: Resident[];
    devices: Device[];
    currentUser: Resident;
    onUpdate: () => void;
    onAbrirFaturas?: () => void;
}

interface LinkDeRede { name: string; status: 'no_ar' | 'fora_do_ar'; changed_at: string }

const LIMITE_DE_APARELHOS = 3;

const iconeDoAparelho = (tipo: string, size = 16) => {
    if (tipo === 'Celular') return <Smartphone size={size} />;
    if (tipo === 'Tablet') return <Tablet size={size} />;
    if (tipo === 'TV') return <Tv size={size} />;
    if (tipo === 'Console') return <Gamepad2 size={size} />;
    if (tipo === 'Computador') return <Laptop size={size} />;
    return <HelpCircle size={size} />;
};

const trafego = (bytes?: number) => {
    const b = Number(bytes || 0);
    if (b <= 0) return '-';
    if (b >= 1024 ** 3) return `${(b / 1024 ** 3).toFixed(1)} GB`;
    return `${Math.round(b / 1024 ** 2)} MB`;
};
const contato = (valor?: string | null) => (valor ? new Date(valor).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' }) : 'nunca');

const rotuloDoEstado: Record<string, { texto: string; classe: string }> = {
    liberados: { texto: 'Liberado', classe: 'bg-emerald-100 text-emerald-700' },
    suspensos: { texto: 'Suspenso', classe: 'bg-amber-100 text-amber-700' },
    bloqueados: { texto: 'Bloqueado', classe: 'bg-rose-100 text-rose-700' },
    nenhum: { texto: 'Sem aparelho ativo', classe: 'bg-slate-100 text-slate-600' }
};

async function chama(caminho: string, corpo: Record<string, unknown>) {
    const resposta = await apiFetch(caminho, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corpo) });
    const dados = await resposta.json().catch(() => ({}));
    if (!resposta.ok || dados.success === false) throw new Error(dados.error || `Erro ${resposta.status}`);
    return dados;
}

export function InternetView({ residents, devices, currentUser, onUpdate, onAbrirFaturas }: InternetViewProps) {
    const isAdmin = currentUser.role === UserRole.ADMIN;
    const [erro, setErro] = useState('');
    const [aviso, setAviso] = useState('');
    const [links, setLinks] = useState<LinkDeRede[]>([]);

    useEffect(() => {
        if (!isAdmin) return;
        supabase.from('network_links').select('name, status, changed_at').then(({ data }) => setLinks((data || []) as LinkDeRede[]));
    }, [isAdmin]);

    const moradores = residents.filter(r => r.role === UserRole.RESIDENT && r.status === 'Ativo');
    const myDevices = devices.filter(d => d.resident_id === currentUser.id);
    const aparelhosDeMorador = devices.filter(d => d.resident_id);

    async function executa(acao: () => Promise<unknown>, mensagem: string) {
        setErro(''); setAviso('');
        try { await acao(); setAviso(mensagem); onUpdate(); } catch (e: any) { setErro(e.message || 'Falha na operação.'); }
    }

    const apagaAparelho = (id: string) => {
        if (!confirm('Remover este aparelho da rede?')) return;
        executa(() => deleteDevice(id), 'Aparelho removido.');
    };

    // ---- Morador ----
    if (!isAdmin) {
        const estadoDaConta = currentUser.habilitado === false ? 'bloqueados' : currentUser.internet_active ? 'liberados' : 'suspensos';
        return (
            <div className="space-y-6 max-w-4xl mx-auto mt-6">
                {erro && <div className="p-4 bg-rose-50 border border-rose-200 text-rose-700 rounded-xl text-sm font-bold">{erro}</div>}
                {aviso && <div className="p-4 bg-emerald-50 border border-emerald-200 text-emerald-700 rounded-xl text-sm font-bold">{aviso}</div>}

                <div className="bg-white p-6 md:p-8 rounded-3xl border border-slate-100 shadow-sm text-center">
                    <div className="w-16 h-16 bg-blue-50 text-blue-500 rounded-2xl flex items-center justify-center mx-auto mb-4"><Wifi size={32} /></div>
                    <h2 className="text-2xl font-bold text-slate-900 mb-2">Internet</h2>
                    <span className={`inline-block px-3 py-1 rounded-full text-xs font-bold uppercase ${rotuloDoEstado[estadoDaConta].classe}`}>{rotuloDoEstado[estadoDaConta].texto}</span>

                    {estadoDaConta === 'suspensos' && (
                        <div className="mx-auto mt-6 max-w-2xl rounded-2xl border border-amber-200 bg-amber-50 p-4 text-left text-amber-900">
                            <div className="text-sm font-bold">Internet suspensa</div>
                            <div className="mt-1 text-sm">A internet volta em até 1 minuto depois que a fatura da unidade for paga.</div>
                            {onAbrirFaturas && <button onClick={onAbrirFaturas} className="mt-3 px-4 py-2 rounded-xl bg-amber-600 hover:bg-amber-700 text-white text-xs font-black uppercase tracking-widest">Ver fatura e PIX</button>}
                        </div>
                    )}
                    {estadoDaConta === 'bloqueados' && (
                        <div className="mx-auto mt-6 max-w-2xl rounded-2xl border border-rose-200 bg-rose-50 p-4 text-left text-rose-800">
                            <div className="text-sm font-bold">Acesso desabilitado</div>
                            {currentUser.motivo_bloqueio?.trim() && <div className="mt-1 text-sm font-medium">Motivo: {currentUser.motivo_bloqueio}</div>}
                        </div>
                    )}
                </div>

                <div className="bg-white p-6 rounded-3xl border border-slate-100 shadow-sm">
                    <h3 className="font-bold text-slate-900 text-lg mb-4">Meus aparelhos ({myDevices.length}/{LIMITE_DE_APARELHOS})</h3>
                    {myDevices.length === 0 ? (
                        <p className="text-sm text-slate-500 italic">Nenhum aparelho cadastrado ainda.</p>
                    ) : (
                        <div className="space-y-3">
                            {myDevices.map(device => {
                                const estado = estadoDeRede(device, currentUser) || 'nenhum';
                                return (
                                    <div key={device.id} className="bg-slate-50 p-4 rounded-xl border border-slate-200 flex justify-between items-center">
                                        <div className="flex items-center gap-3">
                                            <div className="p-2 bg-white text-slate-600 rounded-lg border border-slate-200">{iconeDoAparelho(device.device_type, 18)}</div>
                                            <div>
                                                <p className="font-bold text-slate-900 text-sm">{device.device_type}</p>
                                                <p className="text-xs text-slate-500 font-mono">{device.mac_address}</p>
                                                <p className="text-[11px] text-slate-400">Último contato: {contato(device.ultimo_contato)}</p>
                                            </div>
                                        </div>
                                        <div className="flex items-center gap-3">
                                            <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${rotuloDoEstado[estado].classe}`}>{rotuloDoEstado[estado].texto}</span>
                                            <button onClick={() => apagaAparelho(device.id)} title="Remover aparelho" className="text-slate-400 hover:text-rose-600"><Trash2 size={16} /></button>
                                        </div>
                                    </div>
                                );
                            })}
                        </div>
                    )}
                </div>

                <div className="bg-slate-50 p-6 rounded-2xl border border-slate-200 text-left">
                    <h4 className="font-bold text-slate-900 mb-3 flex items-center gap-2"><ShieldCheck size={18} className="text-indigo-600" />Como liberar um aparelho</h4>
                    <ol className="text-sm text-slate-600 space-y-2 list-decimal pl-5">
                        <li>Conecte o aparelho ao Wi-Fi da casa. A página de cadastro abre sozinha.</li>
                        <li>Entre com o seu e-mail e a sua senha do aplicativo.</li>
                        <li>Toque em liberar. Pronto, em até 1 minuto o aparelho navega.</li>
                    </ol>
                    {currentUser.autocadastro_rede === false && (
                        <p className="mt-3 text-sm text-amber-700 font-medium">O cadastro de aparelhos novos está desligado para você. Fale com a administração.</p>
                    )}
                    <p className="mt-3 text-xs text-slate-500">Cada morador pode ter até {LIMITE_DE_APARELHOS} aparelhos. Para trocar um aparelho, remova um dos acima primeiro.</p>
                </div>
            </div>
        );
    }

    // ---- Administrador ----
    const exportaCsv = () => {
        const cabecalho = ['morador', 'quarto', 'tipo', 'mac', 'situacao', 'ultimo_contato', 'trafego_mes', 'cadastrado_em'];
        const linhas = aparelhosDeMorador.map(device => {
            const morador = residents.find(r => r.id === device.resident_id);
            const estado = estadoDeRede(device, morador) || 'nenhum';
            return [
                morador?.name || '', morador?.bed_identifier || '', device.device_type || '', device.mac_address || '',
                rotuloDoEstado[estado].texto, device.ultimo_contato || '', trafego(device.bytes_mes),
                device.created_at ? String(device.created_at).slice(0, 10) : ''
            ].map(v => `"${String(v).replace(/"/g, '""')}"`).join(',');
        });
        // BOM para o Excel abrir os acentos corretamente
        const blob = new Blob([String.fromCharCode(0xfeff) + [cabecalho.join(','), ...linhas].join(String.fromCharCode(10))], { type: 'text/csv;charset=utf-8;' });
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `aparelhos-${new Date().toISOString().slice(0, 10)}.csv`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        URL.revokeObjectURL(url);
    };

    const bloqueiaAparelho = (device: Device) => {
        if (device.status === 'Bloqueado') return executa(() => chama('/api/network/bloqueio', { deviceId: device.id, bloqueado: false }), 'Aparelho liberado. Volta em até 1 minuto.');
        const motivo = window.prompt('Motivo do bloqueio do aparelho:');
        if (!motivo?.trim()) return;
        return executa(() => chama('/api/network/bloqueio', { deviceId: device.id, bloqueado: true, motivo }), 'Aparelho bloqueado. Sai da rede em até 1 minuto.');
    };

    const bloqueiaMorador = (morador: Resident) => {
        if (morador.habilitado === false) return executa(() => chama('/api/network/bloqueio', { residentId: morador.id, bloqueado: false }), 'Morador liberado.');
        const motivo = window.prompt(`Motivo do bloqueio de ${morador.name}:`);
        if (!motivo?.trim()) return;
        return executa(() => chama('/api/network/bloqueio', { residentId: morador.id, bloqueado: true, motivo }), 'Morador bloqueado. Os aparelhos saem da rede em até 1 minuto.');
    };

    const ativos = devices.filter(d => d.status === 'Ativo').length;
    const pendentes = devices.filter(d => d.status === 'Pendente').length;
    const suspensos = moradores.filter(m => m.habilitado !== false && !m.internet_active).length;

    return (
        <div className="space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                    <h2 className="text-2xl font-bold text-slate-900">Controle de Internet</h2>
                    <p className="text-slate-500 text-sm">Moradores, aparelhos, suspensão e bloqueio. As listas do roteador atualizam em até 1 minuto.</p>
                </div>
                <button onClick={exportaCsv} disabled={aparelhosDeMorador.length === 0} className="flex items-center gap-2 text-sm font-bold text-indigo-600 hover:underline disabled:opacity-40"><Download size={16} />Exportar CSV</button>
            </div>

            {erro && <div className="p-4 bg-rose-50 border border-rose-200 text-rose-700 rounded-xl text-sm font-bold">{erro}</div>}
            {aviso && <div className="p-4 bg-emerald-50 border border-emerald-200 text-emerald-700 rounded-xl text-sm font-bold">{aviso}</div>}

            <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
                <div className="bg-white p-5 rounded-2xl border border-slate-100 shadow-sm"><div className="flex items-center gap-2 text-emerald-600 mb-2"><ShieldCheck size={18} /><span className="font-bold text-sm text-slate-900">Aparelhos ativos</span></div><p className="text-3xl font-bold text-slate-900">{ativos}</p></div>
                <div className="bg-white p-5 rounded-2xl border border-slate-100 shadow-sm"><div className="flex items-center gap-2 text-amber-600 mb-2"><AlertTriangle size={18} /><span className="font-bold text-sm text-slate-900">Pendentes</span></div><p className="text-3xl font-bold text-slate-900">{pendentes}</p></div>
                <div className="bg-white p-5 rounded-2xl border border-slate-100 shadow-sm"><div className="flex items-center gap-2 text-indigo-600 mb-2"><Wifi size={18} /><span className="font-bold text-sm text-slate-900">Moradores suspensos</span></div><p className="text-3xl font-bold text-slate-900">{suspensos}</p></div>
                <div className="bg-white p-5 rounded-2xl border border-slate-100 shadow-sm">
                    <div className="flex items-center gap-2 text-slate-600 mb-2"><Router size={18} /><span className="font-bold text-sm text-slate-900">Links</span></div>
                    {links.length === 0 ? <p className="text-xs text-slate-500">Sem alerta registrado.</p> : links.map(l => (
                        <p key={l.name} className="text-xs flex justify-between"><span className="font-bold text-slate-700">{l.name}</span><span className={l.status === 'no_ar' ? 'text-emerald-600 font-bold' : 'text-rose-600 font-bold'}>{l.status === 'no_ar' ? 'no ar' : 'fora do ar'} desde {contato(l.changed_at)}</span></p>
                    ))}
                </div>
            </div>

            <div className="bg-white rounded-2xl border border-slate-100 shadow-sm overflow-hidden">
                <div className="p-5 border-b border-slate-100 bg-slate-50"><h3 className="font-bold text-slate-900">Moradores</h3></div>
                <div className="overflow-x-auto">
                    <table className="w-full text-left min-w-[860px]">
                        <thead><tr className="border-b border-slate-100 text-xs font-bold text-slate-500 uppercase tracking-wider">
                            <th className="px-5 py-3">Morador</th><th className="px-5 py-3">Situação</th><th className="px-5 py-3">Aparelhos</th><th className="px-5 py-3">Tráfego do mês</th><th className="px-5 py-3">Autocadastro</th><th className="px-5 py-3 text-right">Ações</th>
                        </tr></thead>
                        <tbody className="divide-y divide-slate-100">
                            {moradores.map(m => {
                                const seus = devices.filter(d => d.resident_id === m.id);
                                const estado = m.habilitado === false ? 'bloqueados' : m.internet_active ? 'liberados' : 'suspensos';
                                const total = seus.reduce((s, d) => s + Number(d.bytes_mes || 0), 0);
                                return (
                                    <tr key={m.id} className="hover:bg-slate-50">
                                        <td className="px-5 py-3 text-sm font-bold text-slate-900">{m.name}</td>
                                        <td className="px-5 py-3"><span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${rotuloDoEstado[estado].classe}`}>{rotuloDoEstado[estado].texto}</span>{m.habilitado === false && m.motivo_bloqueio && <p className="text-[11px] text-slate-500 mt-1">{m.motivo_bloqueio}</p>}</td>
                                        <td className="px-5 py-3 text-sm text-slate-600">{seus.length}/{LIMITE_DE_APARELHOS}</td>
                                        <td className="px-5 py-3 text-sm text-slate-600">{trafego(total)}</td>
                                        <td className="px-5 py-3">
                                            <label className="flex items-center gap-2 text-xs text-slate-600">
                                                <input type="checkbox" checked={m.autocadastro_rede !== false} onChange={e => executa(() => chama('/api/network/autocadastro-chave', { residentId: m.id, ativo: e.target.checked }), e.target.checked ? 'Autocadastro ligado.' : 'Autocadastro desligado.')} />
                                                {m.autocadastro_rede === false ? 'desligado' : 'ligado'}
                                            </label>
                                        </td>
                                        <td className="px-5 py-3">
                                            <div className="flex justify-end gap-2">
                                                <button title={m.internet_active ? 'Suspender internet' : 'Religar internet'} onClick={() => executa(() => chama('/api/network/suspensao', { residentId: m.id, internetAtiva: !m.internet_active }), m.internet_active ? 'Internet suspensa.' : 'Internet religada.')} className="p-2 rounded-lg text-slate-500 hover:bg-slate-100">{m.internet_active ? <PauseCircle size={18} /> : <PlayCircle size={18} />}</button>
                                                <button title={m.habilitado === false ? 'Liberar morador' : 'Bloquear morador'} onClick={() => bloqueiaMorador(m)} className={`p-2 rounded-lg hover:bg-rose-50 ${m.habilitado === false ? 'text-emerald-600' : 'text-rose-500'}`}><Ban size={18} /></button>
                                            </div>
                                        </td>
                                    </tr>
                                );
                            })}
                            {moradores.length === 0 && <tr><td colSpan={6} className="px-5 py-8 text-center text-sm text-slate-500 italic">Nenhum morador ativo.</td></tr>}
                        </tbody>
                    </table>
                </div>
            </div>

            <div className="bg-white rounded-2xl border border-slate-100 shadow-sm overflow-hidden">
                <div className="p-5 border-b border-slate-100 bg-slate-50"><h3 className="font-bold text-slate-900">Aparelhos</h3></div>
                <div className="overflow-x-auto">
                    <table className="w-full text-left min-w-[860px]">
                        <thead><tr className="border-b border-slate-100 text-xs font-bold text-slate-500 uppercase tracking-wider">
                            <th className="px-5 py-3">Morador</th><th className="px-5 py-3">Aparelho</th><th className="px-5 py-3">MAC</th><th className="px-5 py-3">Último contato</th><th className="px-5 py-3">Tráfego</th><th className="px-5 py-3">Situação</th><th className="px-5 py-3 text-right">Ações</th>
                        </tr></thead>
                        <tbody className="divide-y divide-slate-100">
                            {aparelhosDeMorador.map(device => {
                                const morador = residents.find(r => r.id === device.resident_id);
                                const estado = estadoDeRede(device, morador) || 'nenhum';
                                return (
                                    <tr key={device.id} className="hover:bg-slate-50">
                                        <td className="px-5 py-3 text-sm font-bold text-slate-900">{morador?.name || 'Desconhecido'}</td>
                                        <td className="px-5 py-3 text-sm text-slate-600"><span className="flex items-center gap-2">{iconeDoAparelho(device.device_type, 14)}{device.device_type}{device.origem === 'autocadastro' && <span className="text-[9px] uppercase font-bold text-indigo-600">portal</span>}</span></td>
                                        <td className="px-5 py-3 font-mono text-sm text-slate-600">{device.mac_address}</td>
                                        <td className="px-5 py-3 text-sm text-slate-600">{contato(device.ultimo_contato)}</td>
                                        <td className="px-5 py-3 text-sm text-slate-600">{trafego(device.bytes_mes)}</td>
                                        <td className="px-5 py-3"><span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${rotuloDoEstado[estado].classe}`}>{rotuloDoEstado[estado].texto}</span>{device.status === 'Bloqueado' && device.motivo_bloqueio && <p className="text-[11px] text-slate-500 mt-1">{device.motivo_bloqueio}</p>}</td>
                                        <td className="px-5 py-3">
                                            <div className="flex justify-end gap-2">
                                                <button title={device.status === 'Bloqueado' ? 'Liberar aparelho' : 'Bloquear aparelho'} onClick={() => bloqueiaAparelho(device)} className={`p-2 rounded-lg hover:bg-rose-50 ${device.status === 'Bloqueado' ? 'text-emerald-600' : 'text-rose-500'}`}><Ban size={16} /></button>
                                                <button title="Remover aparelho" onClick={() => apagaAparelho(device.id)} className="p-2 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50"><Trash2 size={16} /></button>
                                            </div>
                                        </td>
                                    </tr>
                                );
                            })}
                            {aparelhosDeMorador.length === 0 && <tr><td colSpan={7} className="px-5 py-8 text-center text-sm text-slate-500 italic">Nenhum aparelho cadastrado.</td></tr>}
                        </tbody>
                    </table>
                </div>
            </div>
        </div>
    );
}
