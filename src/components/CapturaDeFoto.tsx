import React, { useEffect, useRef, useState } from 'react';
import { Camera, RefreshCw, CheckCircle2, AlertCircle, Loader2 } from 'lucide-react';
import { avaliaQualidade, luminanciaMedia, nitidez, paraCinza, type RostoDetectado } from '../lib/regras/qualidadeFoto';

interface CapturaDeFotoProps {
    /** Texto do consentimento mostrado ao lado da caixa de selecao */
    textoDoConsentimento: string;
    /** Recebe a foto (data URL jpeg) e o consentimento marcado */
    onConfirmar: (imagem: string, consentimento: boolean) => Promise<void> | void;
    rotuloDoBotao?: string;
}

// Camera do celular com guia oval e verificacao de qualidade (US-050).
// A foto so e enviada depois de passar nas checagens e de confirmar o consentimento.
export function CapturaDeFoto({ textoDoConsentimento, onConfirmar, rotuloDoBotao = 'Enviar foto' }: CapturaDeFotoProps) {
    const videoRef = useRef<HTMLVideoElement>(null);
    const streamRef = useRef<MediaStream | null>(null);
    const [pronta, setPronta] = useState(false);
    const [erroDeCamera, setErroDeCamera] = useState('');
    const [foto, setFoto] = useState<string | null>(null);
    const [problemas, setProblemas] = useState<string[]>([]);
    const [semOculos, setSemOculos] = useState(false);
    const [consentimento, setConsentimento] = useState(false);
    const [enviando, setEnviando] = useState(false);
    const [erroDeEnvio, setErroDeEnvio] = useState('');

    const paraCamera = () => {
        streamRef.current?.getTracks().forEach((t) => t.stop());
        streamRef.current = null;
    };

    const iniciaCamera = async () => {
        setErroDeCamera('');
        setFoto(null);
        setProblemas([]);
        try {
            const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user', width: { ideal: 1280 }, height: { ideal: 960 } }, audio: false });
            streamRef.current = stream;
            if (videoRef.current) {
                videoRef.current.srcObject = stream;
                await videoRef.current.play();
            }
            setPronta(true);
        } catch {
            setErroDeCamera('Nao foi possivel abrir a camera. Permita o acesso a camera no navegador e tente de novo.');
        }
    };

    useEffect(() => {
        iniciaCamera();
        return paraCamera;
    }, []);

    const tira = async () => {
        const video = videoRef.current;
        if (!video || !video.videoWidth) return;
        const canvas = document.createElement('canvas');
        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
        const ctx = canvas.getContext('2d');
        if (!ctx) return;
        ctx.drawImage(video, 0, 0);

        // Medidas em copia reduzida: mais rapido e com nitidez comparavel entre aparelhos
        const reduzida = document.createElement('canvas');
        const escala = 320 / canvas.width;
        reduzida.width = 320;
        reduzida.height = Math.round(canvas.height * escala);
        const rctx = reduzida.getContext('2d')!;
        rctx.drawImage(canvas, 0, 0, reduzida.width, reduzida.height);
        const pixels = rctx.getImageData(0, 0, reduzida.width, reduzida.height).data;

        let rostos: RostoDetectado[] | undefined;
        const Detector = (window as any).FaceDetector;
        if (Detector) {
            try {
                const detectados = await new Detector({ fastMode: true, maxDetectedFaces: 3 }).detect(canvas);
                rostos = detectados.map((d: any) => ({ x: d.boundingBox.x, y: d.boundingBox.y, largura: d.boundingBox.width, altura: d.boundingBox.height }));
            } catch { rostos = undefined; }
        }

        const resultado = avaliaQualidade({
            luminancia: luminanciaMedia(pixels),
            nitidez: nitidez(paraCinza(pixels), reduzida.width, reduzida.height),
            largura: canvas.width,
            altura: canvas.height,
            rostos
        });
        setProblemas(resultado.problemas);
        setFoto(resultado.ok ? canvas.toDataURL('image/jpeg', 0.9) : null);
        if (resultado.ok) paraCamera();
    };

    const refaz = () => { setFoto(null); setProblemas([]); setErroDeEnvio(''); iniciaCamera(); };

    const envia = async () => {
        if (!foto) return;
        setEnviando(true);
        setErroDeEnvio('');
        try {
            await onConfirmar(foto, consentimento);
        } catch (e: any) {
            setErroDeEnvio(e?.message || 'Falha ao enviar a foto.');
        } finally {
            setEnviando(false);
        }
    };

    return (
        <div className="space-y-4">
            <ul className="text-xs text-slate-400 space-y-1 list-disc pl-5">
                <li>Olhe de frente para a camera, com o rosto dentro do guia.</li>
                <li>Boa luz no rosto, sem luz forte atras de voce.</li>
                <li>Sem oculos escuros, sem bone ou chapeu e sem mascara.</li>
            </ul>

            {erroDeCamera && <p className="text-sm text-rose-400 flex items-center gap-2"><AlertCircle size={16} />{erroDeCamera}</p>}

            <div className="relative mx-auto w-full max-w-sm aspect-[3/4] bg-black rounded-3xl overflow-hidden border border-slate-800">
                {foto ? (
                    <img src={foto} alt="Foto capturada" className="w-full h-full object-cover" />
                ) : (
                    <>
                        <video ref={videoRef} playsInline muted className="w-full h-full object-cover -scale-x-100" />
                        <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
                            <div className="w-3/5 h-3/5 rounded-[50%] border-4 border-dashed border-white/70" />
                        </div>
                    </>
                )}
            </div>

            {problemas.length > 0 && (
                <ul className="text-sm text-amber-300 space-y-1">
                    {problemas.map((p) => <li key={p} className="flex gap-2"><AlertCircle size={16} className="shrink-0 mt-0.5" />{p}</li>)}
                </ul>
            )}

            {!foto ? (
                <button type="button" disabled={!pronta} onClick={tira}
                    className="w-full py-3 rounded-2xl bg-rose-600 hover:bg-rose-700 disabled:opacity-40 text-white font-black text-xs uppercase tracking-widest flex items-center justify-center gap-2">
                    <Camera size={16} /> Tirar foto
                </button>
            ) : (
                <div className="space-y-3">
                    <p className="text-sm text-emerald-400 flex items-center gap-2"><CheckCircle2 size={16} />A foto passou na verificacao.</p>
                    <label className="flex items-start gap-2 text-xs text-slate-300">
                        <input type="checkbox" className="mt-0.5" checked={semOculos} onChange={(e) => setSemOculos(e.target.checked)} />
                        Confirmo que a foto esta sem oculos escuros, bone, chapeu ou mascara.
                    </label>
                    <label className="flex items-start gap-2 text-xs text-slate-300">
                        <input type="checkbox" className="mt-0.5" checked={consentimento} onChange={(e) => setConsentimento(e.target.checked)} />
                        {textoDoConsentimento}
                    </label>
                    {erroDeEnvio && <p className="text-sm text-rose-400">{erroDeEnvio}</p>}
                    <div className="flex gap-3">
                        <button type="button" onClick={refaz} className="px-4 py-3 rounded-2xl bg-slate-800 hover:bg-slate-700 text-white text-xs font-black uppercase tracking-widest flex items-center gap-2"><RefreshCw size={14} />Refazer</button>
                        <button type="button" disabled={!semOculos || !consentimento || enviando} onClick={envia}
                            className="flex-1 py-3 rounded-2xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-40 text-white font-black text-xs uppercase tracking-widest flex items-center justify-center gap-2">
                            {enviando ? <Loader2 size={16} className="animate-spin" /> : <CheckCircle2 size={16} />}{rotuloDoBotao}
                        </button>
                    </div>
                </div>
            )}
        </div>
    );
}
