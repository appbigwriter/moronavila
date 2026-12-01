import React, { useEffect, useState } from 'react';
import { Wifi, Loader2, CheckCircle2, AlertCircle, Home } from 'lucide-react';
import { supabase } from '../lib/supabase';
import { apiFetch } from '../lib/localApi';

// Portal de autocadastro de aparelho (US-037). O roteador abre /rede/cadastrar?mac=..&ts=..&sig=..
// no aparelho que acabou de conectar. O link vale 10 minutos e e conferido no servidor.
export function PortalRedeView() {
    const params = new URLSearchParams(window.location.search);
    const mac = params.get('mac') || '';
    const ts = params.get('ts') || '';
    const sig = params.get('sig') || '';

    const [estado, setEstado] = useState<'verificando' | 'invalido' | 'login' | 'escolha' | 'feito'>('verificando');
    const [mensagem, setMensagem] = useState('');
    const [macNormalizado, setMacNormalizado] = useState('');
    const [email, setEmail] = useState('');
    const [senha, setSenha] = useState('');
    const [tipo, setTipo] = useState('Celular');
    const [ocupado, setOcupado] = useState(false);
    const [emDia, setEmDia] = useState(true);

    useEffect(() => {
        (async () => {
            try {
                const r = await fetch(`/api/network/portal?mac=${encodeURIComponent(mac)}&ts=${encodeURIComponent(ts)}&sig=${encodeURIComponent(sig)}`);
                const dados = await r.json().catch(() => ({}));
                if (!r.ok || !dados.success) { setMensagem(dados.error || 'Link inválido ou vencido.'); setEstado('invalido'); return; }
                setMacNormalizado(dados.mac);
                const { data: { session } } = await supabase.auth.getSession();
                setEstado(session ? 'escolha' : 'login');
            } catch {
                setMensagem('Não foi possível falar com o servidor. Tente de novo.');
                setEstado('invalido');
            }
        })();
    }, []);

    async function entra(e: React.FormEvent) {
        e.preventDefault();
        setOcupado(true); setMensagem('');
        const { error } = await supabase.auth.signInWithPassword({ email: email.trim().toLowerCase(), password: senha });
        setOcupado(false);
        if (error) { setMensagem('E-mail ou senha incorretos.'); return; }
        setEstado('escolha');
    }

    async function libera() {
        setOcupado(true); setMensagem('');
        try {
            const { data: { session } } = await supabase.auth.getSession();
            const r = await apiFetch('/api/network/autocadastro', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ mac, ts: Number(ts), sig, deviceType: tipo })
            }, session?.access_token);
            const dados = await r.json().catch(() => ({}));
            if (!r.ok || !dados.success) throw new Error(dados.error || `Erro ${r.status}`);
            const { data: eu } = await supabase.from('residents').select('internet_active').eq('auth_id', session?.user.id || '').maybeSingle();
            setEmDia(eu?.internet_active !== false);
            setEstado('feito');
        } catch (err: any) {
            setMensagem(err.message || 'Não foi possível liberar o aparelho.');
        } finally {
            setOcupado(false);
        }
    }

    const campo = 'w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-3 text-sm text-white';
    return (
        <div className="min-h-screen bg-slate-950 flex items-center justify-center p-4">
            <div className="w-full max-w-sm bg-slate-900 border border-slate-800 rounded-[2rem] p-8 space-y-6">
                <div className="text-center">
                    <Home className="mx-auto text-rose-600 mb-2" size={28} />
                    <h1 className="text-xl font-black text-white tracking-tighter uppercase italic">MORONA<span className="text-rose-600">VILA</span></h1>
                    <p className="text-xs text-slate-500 font-bold uppercase tracking-widest mt-1">Liberar aparelho na rede</p>
                </div>

                {estado === 'verificando' && <div className="flex justify-center py-6"><Loader2 className="animate-spin text-rose-500" size={32} /></div>}

                {estado === 'invalido' && (
                    <div className="text-center space-y-3">
                        <AlertCircle className="mx-auto text-rose-500" size={32} />
                        <p className="text-sm text-slate-300">{mensagem}</p>
                        <p className="text-xs text-slate-500">Desconecte e conecte de novo ao Wi-Fi da casa para abrir um link novo.</p>
                    </div>
                )}

                {estado === 'login' && (
                    <form onSubmit={entra} className="space-y-3">
                        <p className="text-sm text-slate-400">Entre com o seu cadastro de morador para liberar este aparelho ({macNormalizado}).</p>
                        <input type="email" required placeholder="E-mail" value={email} onChange={e => setEmail(e.target.value)} className={campo} autoComplete="email" />
                        <input type="password" required placeholder="Senha" value={senha} onChange={e => setSenha(e.target.value)} className={campo} autoComplete="current-password" />
                        {mensagem && <p className="text-sm text-rose-400">{mensagem}</p>}
                        <button disabled={ocupado} className="w-full py-3 rounded-2xl bg-rose-600 hover:bg-rose-700 disabled:opacity-50 text-white font-black text-xs uppercase tracking-widest">Entrar</button>
                    </form>
                )}

                {estado === 'escolha' && (
                    <div className="space-y-4">
                        <p className="text-sm text-slate-400">Aparelho <span className="font-mono text-slate-200">{macNormalizado}</span></p>
                        <label className="block text-xs font-black uppercase tracking-widest text-slate-500">Que aparelho é este?
                            <select value={tipo} onChange={e => setTipo(e.target.value)} className={`${campo} mt-1`}>
                                {['Celular', 'Computador', 'Tablet', 'TV', 'Console', 'Outro'].map(t => <option key={t}>{t}</option>)}
                            </select>
                        </label>
                        {mensagem && <p className="text-sm text-rose-400">{mensagem}</p>}
                        <button onClick={libera} disabled={ocupado} className="w-full py-3 rounded-2xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white font-black text-xs uppercase tracking-widest flex items-center justify-center gap-2">
                            {ocupado ? <Loader2 className="animate-spin" size={16} /> : <Wifi size={16} />}Liberar este aparelho
                        </button>
                    </div>
                )}

                {estado === 'feito' && (
                    <div className="text-center space-y-3">
                        <CheckCircle2 className="mx-auto text-emerald-500" size={36} />
                        {emDia
                            ? <p className="text-sm text-slate-300">Aparelho liberado. Em até 1 minuto a internet funciona.</p>
                            : <p className="text-sm text-amber-300">Aparelho cadastrado, mas a internet da sua unidade está suspensa. Ela volta em até 1 minuto depois que a fatura for paga.</p>}
                    </div>
                )}
            </div>
        </div>
    );
}
