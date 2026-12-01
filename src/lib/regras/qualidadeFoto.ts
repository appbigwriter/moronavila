// Verificacao de qualidade da foto do rosto (US-050). Funcoes puras sobre pixels,
// para testar sem camera. Os limites sao heuristicas de partida, ajustaveis depois
// de testar com a camera real e o terminal de reconhecimento.

export const LIMITES_DA_FOTO = {
    luminanciaMinima: 70,
    luminanciaMaxima: 200,
    nitidezMinima: 40,       // variancia do laplaciano em imagem reduzida
    ladoMinimo: 480,         // pixels no menor lado
    rostoMinimoDaLargura: 0.25,
    rostoCentroMaximo: 0.2   // distancia do centro, em fracao da largura
};

// Luminancia media (0 a 255) de um vetor RGBA
export function luminanciaMedia(rgba: ArrayLike<number>): number {
    let soma = 0;
    let n = 0;
    for (let i = 0; i + 3 < rgba.length; i += 4) {
        soma += 0.299 * rgba[i] + 0.587 * rgba[i + 1] + 0.114 * rgba[i + 2];
        n++;
    }
    return n === 0 ? 0 : soma / n;
}

export function paraCinza(rgba: ArrayLike<number>): number[] {
    const cinza: number[] = [];
    for (let i = 0; i + 3 < rgba.length; i += 4) {
        cinza.push(0.299 * rgba[i] + 0.587 * rgba[i + 1] + 0.114 * rgba[i + 2]);
    }
    return cinza;
}

// Variancia do laplaciano: imagem desfocada tem valor baixo
export function nitidez(cinza: ArrayLike<number>, largura: number, altura: number): number {
    if (largura < 3 || altura < 3) return 0;
    const valores: number[] = [];
    for (let y = 1; y < altura - 1; y++) {
        for (let x = 1; x < largura - 1; x++) {
            const i = y * largura + x;
            valores.push(4 * cinza[i] - cinza[i - 1] - cinza[i + 1] - cinza[i - largura] - cinza[i + largura]);
        }
    }
    const media = valores.reduce((s, v) => s + v, 0) / valores.length;
    return valores.reduce((s, v) => s + (v - media) ** 2, 0) / valores.length;
}

export interface RostoDetectado { x: number; y: number; largura: number; altura: number }

export interface MedidasDaFoto {
    luminancia: number;
    nitidez: number;
    largura: number;
    altura: number;
    // Vazio quando o navegador nao detecta rosto (FaceDetector e experimental): so pula essa checagem
    rostos?: RostoDetectado[];
}

export function avaliaQualidade(m: MedidasDaFoto): { ok: boolean; problemas: string[] } {
    const problemas: string[] = [];
    if (Math.min(m.largura, m.altura) < LIMITES_DA_FOTO.ladoMinimo) problemas.push('A foto ficou pequena. Aproxime o rosto da camera.');
    if (m.luminancia < LIMITES_DA_FOTO.luminanciaMinima) problemas.push('Pouca luz. Vire o rosto para uma janela ou acenda a luz.');
    if (m.luminancia > LIMITES_DA_FOTO.luminanciaMaxima) problemas.push('Luz demais. Evite luz forte atras ou na frente do rosto.');
    if (m.nitidez < LIMITES_DA_FOTO.nitidezMinima) problemas.push('Foto tremida ou fora de foco. Segure o celular firme e tente de novo.');
    if (m.rostos) {
        if (m.rostos.length === 0) problemas.push('Nao encontramos um rosto na foto.');
        else if (m.rostos.length > 1) problemas.push('Apareceu mais de um rosto. A foto deve ter so voce.');
        else {
            const r = m.rostos[0];
            if (r.largura < m.largura * LIMITES_DA_FOTO.rostoMinimoDaLargura) problemas.push('Rosto pequeno na imagem. Chegue mais perto.');
            const desvio = Math.abs(r.x + r.largura / 2 - m.largura / 2) / m.largura;
            if (desvio > LIMITES_DA_FOTO.rostoCentroMaximo) problemas.push('Centralize o rosto no guia.');
        }
    }
    return { ok: problemas.length === 0, problemas };
}
