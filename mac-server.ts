import fs from 'fs';
import dns from 'dns';
import express from 'express';
import { exec } from 'child_process';
import { promisify } from 'util';
import path from 'path';
import { createHash, createHmac, randomBytes, timingSafeEqual } from 'crypto';
import { fileURLToPath } from 'url';
import { createClient } from '@supabase/supabase-js';
import dotenv from 'dotenv';
import OpenAI from 'openai';
import nodemailer from 'nodemailer';
import pg from 'pg';
import { somaDias, mesAnterior, mesSeguinte, primeiroDiaDoMes } from './src/lib/regras/datas';
import { calculaFaturaDeEntrada, calculaFaturaMensal, calculaQuitacaoDeSaida, type FaturaCalculada } from './src/lib/regras/faturas';
import { normalizaMac, estadoDeRede, type ListaDeRede } from './src/lib/regras/rede';
import { consumoDasLeituras, valorDoConsumo } from './src/lib/regras/consumo';

// Garantir prioridade IPv4 em containers Docker / Node 20 (evita TypeError: fetch failed por IPv6)
dns.setDefaultResultOrder('ipv4first');

// Carregar variaveis de ambiente (.env padrao e .env.local se existir)
dotenv.config();
dotenv.config({ path: '.env.local', override: true });

const { Pool } = pg;
const execPromise = promisify(exec);
const app = express();
const port = process.env.PORT || 3000;
const host = process.env.HOST || '0.0.0.0';

const openai = new OpenAI({
    apiKey: process.env.OPENAI_API_KEY || ''
});

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// Supabase Admin Client com fallbacks reais e seguros
const FALLBACK_SUPABASE_URL = 'https://supabase-control-tower-api.fbr.news';

const supabaseUrl = process.env.VITE_SUPABASE_URL || process.env.SUPABASE_URL || FALLBACK_SUPABASE_URL;
// O servidor precisa da service_role: com o RLS da fase 1, a chave anonima
// nao enxerga os cadastros. Nunca coloque a chave no codigo; use o .env.
const supabaseKey = process.env.SUPABASE_SERVICE_ROLE_KEY || '';
if (!supabaseKey) {
    console.error('ERRO: defina SUPABASE_SERVICE_ROLE_KEY no ambiente do servidor.');
    process.exit(1);
}
const rawServerSchema = process.env.VITE_SUPABASE_SCHEMA || process.env.CONTROL_TOWER_SCHEMA_NAME || 'public';
const supabaseSchema = (rawServerSchema === 'custom_moronavila' || !rawServerSchema) ? 'public' : rawServerSchema;

const serverClientOptions = (supabaseSchema && supabaseSchema !== 'public') ? { db: { schema: supabaseSchema } } : undefined;
const supabase = createClient(supabaseUrl, supabaseKey, serverClientOptions);

// Pool PostgreSQL direto como fallback robusto caso o HTTP/Fetch PostgREST falhe dentro do container
const pgPool = new Pool({
    connectionString: process.env.DATABASE_URL,
    ssl: false,
    connectionTimeoutMillis: 5000,
    idleTimeoutMillis: 15000
});
pgPool.on('error', (err) => {
    console.warn('⚠️ Aviso no pool PostgreSQL principal:', err.message);
});

let supabaseHttpBlocked = false;

async function runWithTimeout<T>(promise: Promise<T>, ms: number, label = 'operação'): Promise<T> {
    let timer: ReturnType<typeof setTimeout>;
    return new Promise<T>((resolve, reject) => {
        timer = setTimeout(() => reject(new Error(`Timeout (${ms}ms) em ${label}`)), ms);
        promise.then(
            (val) => { clearTimeout(timer); resolve(val); },
            (err) => { clearTimeout(timer); reject(err); }
        );
    });
}

async function runPgQueryWithClient<T>(pool: pg.Pool, fn: (client: pg.PoolClient) => Promise<T>): Promise<T> {
    const client = await pool.connect();
    const onClientErr = (err: Error) => console.warn('⚠️ Erro transitório PoolClient PG:', err.message);
    client.on('error', onClientErr);
    try {
        return await fn(client);
    } finally {
        client.off('error', onClientErr);
        client.release();
    }
}

async function withPgClient<T>(fn: (client: pg.PoolClient) => Promise<T>): Promise<T> {
    if (!process.env.DATABASE_URL) {
        throw new Error('DATABASE_URL nao configurada');
    }
    return runPgQueryWithClient(pgPool, fn);
}

async function findResidentByEmail(rawEmail: string): Promise<{ resident: any | null; source: string; error?: string }> {
    const cleanEmail = rawEmail.trim().toLowerCase();

    // 1. Busca direta e rápida no PostgreSQL (verifica custom_moronavila.residents, public.residents e auth.users)
    try {
        return await withPgClient(async (client) => {
            const res1 = await client.query(
                'SELECT * FROM custom_moronavila.residents WHERE LOWER(TRIM(email)) = $1 LIMIT 1',
                [cleanEmail]
            );
            if (res1.rows.length > 0) {
                return { resident: res1.rows[0], source: 'pg-custom_moronavila' };
            }
            try {
                const res2 = await client.query(
                    'SELECT * FROM public.residents WHERE LOWER(TRIM(email)) = $1 LIMIT 1',
                    [cleanEmail]
                );
                if (res2.rows.length > 0) {
                    return { resident: res2.rows[0], source: 'pg-public' };
                }
            } catch {
                // public.residents pode não existir dependendo da configuração de schema
            }
            try {
                const authRes = await client.query(
                    'SELECT id, email, raw_user_meta_data FROM auth.users WHERE LOWER(TRIM(email)) = $1 LIMIT 1',
                    [cleanEmail]
                );
                if (authRes.rows.length > 0) {
                    const au = authRes.rows[0];
                    const metaName = au.raw_user_meta_data?.name || cleanEmail.split('@')[0];
                    const isAdminAuth = false;
                    return {
                        resident: {
                            id: au.id,
                            auth_id: au.id,
                            name: metaName,
                            email: au.email,
                            status: isAdminAuth ? 'Ativo' : 'Pendente',
                            habilitado: isAdminAuth,
                            _authOnly: true
                        },
                        source: 'pg-auth_users'
                    };
                }
            } catch {
                // consulta a auth.users opcional
            }
            return { resident: null, source: 'pg-not-found' };
        });
    } catch (pgErr: any) {
        console.warn('⚠️ Falha na busca direta PostgreSQL, tentando Supabase HTTP:', pgErr.message);
    }

    // 2. Fallback via cliente Supabase HTTPS (com timeout curto de 4s)
    if (!supabaseHttpBlocked) {
        try {
            const { data, error } = await runWithTimeout(
                Promise.resolve(
                    supabase
                        .from('residents')
                        .select('*')
                        .ilike('email', cleanEmail)
                        .limit(1)
                ),
                4000,
                'supabase-primary'
            );

            if (!error && data && data.length > 0) {
                return { resident: data[0], source: 'supabase-primary' };
            }
            if (!error) {
                return { resident: null, source: 'supabase-not-found' };
            }
            console.warn('⚠️ Erro query Supabase primary:', error.message);
        } catch (err: any) {
            supabaseHttpBlocked = true;
            console.warn('⚠️ Exceção fetch Supabase primary:', err?.message, err?.cause?.code || err?.cause?.message || '');
        }
    }

    return { resident: null, source: 'error', error: 'Não foi possível consultar o cadastro no servidor.' };
}

// ── SMTP / EMAIL NOTIFICATIONS ───────────────────────────────────────────────
const SMTP_HOST = process.env.SMTP_HOST || 'mail.facebrasil.com';
const SMTP_PORT = Number(process.env.SMTP_PORT) || 465;
const SMTP_SECURE = (process.env.SMTP_SECURE || 'true').toLowerCase() === 'true';
const SMTP_USER = process.env.SMTP_USER || 'appsextou@facebrasil.com';
const SMTP_PASS = process.env.SMTP_PASS || '';

const smtpTransporter = nodemailer.createTransport({
    host: SMTP_HOST,
    port: SMTP_PORT,
    secure: SMTP_SECURE,
    auth: {
        user: SMTP_USER,
        pass: SMTP_PASS
    },
    tls: {
        rejectUnauthorized: false
    },
    connectionTimeout: 10000,
    greetingTimeout: 10000,
    socketTimeout: 15000
});

const smtpTransporter587 = nodemailer.createTransport({
    host: SMTP_HOST,
    port: 587,
    secure: false,
    auth: {
        user: SMTP_USER,
        pass: SMTP_PASS
    },
    tls: {
        rejectUnauthorized: false
    },
    connectionTimeout: 10000,
    greetingTimeout: 10000,
    socketTimeout: 15000
});

const SENDER_EMAIL = process.env.SMTP_ADMIN_EMAIL || SMTP_USER || 'appsextou@facebrasil.com';
const SENDER_NAME = process.env.SMTP_SENDER_NAME || 'Moronavila';
const FROM_HEADER = `"${SENDER_NAME}" <${SENDER_EMAIL}>`;

async function sendMailWithFallback(mailOptions: any): Promise<{ sent: boolean; messageId?: string; error?: string }> {
    try {
        const info = await smtpTransporter.sendMail(mailOptions);
        return { sent: true, messageId: info.messageId };
    } catch (err1: any) {
        console.warn(`⚠️ Falha envio SMTP porta ${SMTP_PORT}, tentando fallback porta 587...`, err1?.message);
        try {
            const info2 = await smtpTransporter587.sendMail(mailOptions);
            return { sent: true, messageId: info2.messageId };
        } catch (err2: any) {
            console.error('❌ Falha definitiva ao enviar e-mail SMTP:', err2?.message || err1?.message);
            return { sent: false, error: err2?.message || err1?.message || 'Erro SMTP desconhecido' };
        }
    }
}

async function sendRegistrationConfirmationEmail(toEmail: string, name: string): Promise<{ sent: boolean; messageId?: string; error?: string }> {
    const mailOptions = {
        from: FROM_HEADER,
        to: toEmail,
        subject: 'Confirmação de Recebimento de Cadastro - Residencial Moronavila',
        html: `
            <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #020617; color: #f8fafc; padding: 40px 20px; max-width: 600px; margin: 0 auto; border-radius: 24px; border: 1px solid #1e293b;">
                <div style="text-align: center; margin-bottom: 28px;">
                    <h1 style="color: #e11d48; margin: 0; font-size: 30px; font-weight: 900; letter-spacing: -1px; text-transform: uppercase; font-style: italic;">
                        MORONA<span style="color: #ffffff;">VILA</span>
                    </h1>
                    <p style="color: #94a3b8; font-size: 11px; text-transform: uppercase; letter-spacing: 2px; margin-top: 6px; font-weight: 700;">
                        Viver feliz perto de tudo
                    </p>
                </div>

                <div style="background-color: #0f172a; padding: 28px; border-radius: 16px; border: 1px solid #1e293b; margin-bottom: 24px;">
                    <h2 style="color: #ffffff; font-size: 20px; margin-top: 0; font-weight: 800;">Olá, ${name}!</h2>
                    <p style="color: #cbd5e1; font-size: 14px; line-height: 1.6;">
                        Recebemos com sucesso a sua ficha cadastral e o aceite das <strong>12 Regras de Conduta do Residencial Moronavila</strong>.
                    </p>
                    
                    <div style="background-color: rgba(225, 29, 72, 0.12); border-left: 4px solid #e11d48; padding: 14px 18px; margin: 20px 0; border-radius: 6px;">
                        <p style="color: #fda4af; margin: 0; font-size: 13px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px;">
                            Status atual: Cadastro em Análise pela Administração
                        </p>
                    </div>

                    <p style="color: #94a3b8; font-size: 13px; line-height: 1.6;">
                        Nossa equipe administrativa está realizando a conferência dos dados e documentos enviados. Assim que seu cadastro for <strong>aprovado</strong>, você receberá um novo e-mail confirmando a liberação para acessar seu <strong>Dashboard de Residente</strong>.
                    </p>

                    <div style="background-color: #1e293b; border-radius: 10px; padding: 14px 18px; margin-top: 20px;">
                        <p style="color: #f1f5f9; margin: 0; font-size: 13px;">
                            <strong>E-mail cadastrado:</strong> ${toEmail}
                        </p>
                        <p style="color: #94a3b8; margin: 6px 0 0 0; font-size: 12px;">
                            A senha de acesso ao sistema é aquela que você definiu durante o preenchimento do formulário.
                        </p>
                    </div>
                </div>

                <div style="text-align: center; color: #64748b; font-size: 12px; line-height: 1.5;">
                    <p style="margin: 0; font-weight: 600;">Residencial Moronavila • São Paulo / SP</p>
                    <p style="margin: 4px 0 0 0;">Em caso de dúvidas, responda a esta mensagem ou nos chame no WhatsApp de atendimento.</p>
                </div>
            </div>
        `
    };

    const result = await sendMailWithFallback(mailOptions);
    if (result.sent) {
        console.log(`✅ E-mail de confirmação enviado para ${toEmail} (ID: ${result.messageId})`);
    }
    return result;
}

async function sendApprovalEmail(toEmail: string, name: string): Promise<{ sent: boolean; messageId?: string; error?: string }> {
    const mailOptions = {
        from: FROM_HEADER,
        to: toEmail,
        subject: '🎉 Cadastro Aprovado! Seus Dados de Acesso - Residencial Moronavila',
        html: `
            <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #020617; color: #f8fafc; padding: 40px 20px; max-width: 600px; margin: 0 auto; border-radius: 24px; border: 1px solid #1e293b;">
                <div style="text-align: center; margin-bottom: 28px;">
                    <h1 style="color: #e11d48; margin: 0; font-size: 30px; font-weight: 900; letter-spacing: -1px; text-transform: uppercase; font-style: italic;">
                        MORONA<span style="color: #ffffff;">VILA</span>
                    </h1>
                    <p style="color: #94a3b8; font-size: 11px; text-transform: uppercase; letter-spacing: 2px; margin-top: 6px; font-weight: 700;">
                        Viver feliz perto de tudo
                    </p>
                </div>

                <div style="background-color: #0f172a; padding: 28px; border-radius: 16px; border: 1px solid #1e293b; margin-bottom: 24px;">
                    <h2 style="color: #10b981; font-size: 22px; margin-top: 0; font-weight: 800;">🎉 Parabéns, ${name}!</h2>
                    <p style="color: #cbd5e1; font-size: 14px; line-height: 1.6;">
                        Seu cadastro no <strong>Residencial Moronavila</strong> foi <strong style="color: #34d399;">APROVADO</strong> pela nossa administração! Seja muito bem-vindo(a) à nossa comunidade.
                    </p>
                    
                    <div style="background-color: rgba(16, 185, 129, 0.1); border: 1px solid rgba(16, 185, 129, 0.3); border-radius: 12px; padding: 20px; margin: 24px 0;">
                        <p style="color: #6ee7b7; margin: 0 0 12px 0; font-size: 12px; font-weight: 800; text-transform: uppercase; letter-spacing: 1px;">
                            Suas Credenciais de Acesso ao Dashboard:
                        </p>
                        <p style="color: #ffffff; margin: 6px 0; font-size: 14px;">
                            <strong>E-mail:</strong> <span style="color: #93c5fd;">${toEmail}</span>
                        </p>
                        <p style="color: #ffffff; margin: 6px 0; font-size: 14px;">
                            <strong>Senha:</strong> A senha que você cadastrou no formulário oficial de aceite.
                        </p>
                    </div>

                    <div style="text-align: center; margin: 28px 0 20px 0;">
                        <a href="https://moronavila.com/#login" style="background-color: #e11d48; color: #ffffff; font-weight: 800; text-decoration: none; padding: 14px 28px; border-radius: 12px; font-size: 13px; display: inline-block; text-transform: uppercase; letter-spacing: 1px; box-shadow: 0 10px 25px -5px rgba(225, 29, 72, 0.4);">
                            Acessar Meu Dashboard
                        </a>
                    </div>

                    <p style="color: #94a3b8; font-size: 12px; line-height: 1.5; text-align: center; margin-top: 16px;">
                        Caso não se recorde da sua senha, basta acessar a tela de login acima e clicar na opção <em>"Recuperar Senha?"</em>.
                    </p>
                </div>

                <div style="text-align: center; color: #64748b; font-size: 12px; line-height: 1.5;">
                    <p style="margin: 0; font-weight: 600;">Residencial Moronavila • São Paulo / SP</p>
                    <p style="margin: 4px 0 0 0;">Estamos felizes em ter você conosco!</p>
                </div>
            </div>
        `
    };

    const result = await sendMailWithFallback(mailOptions);
    if (result.sent) {
        console.log(`✅ E-mail de aprovação enviado para ${toEmail} (ID: ${result.messageId})`);
    }
    return result;
}

// Ambiente configuravel (padrao: sandbox). A chave so do servidor; o nome com
// VITE_ fica como reserva ate a limpeza da US-081.
const ASAAS_API_URL = process.env.ASAAS_API_URL || 'https://sandbox.asaas.com/api/v3';
const ASAAS_API_KEY = process.env.ASAAS_API_KEY || '';
const ASAAS_WEBHOOK_SECRET = process.env.ASAAS_WEBHOOK_SECRET || '';

app.set('trust proxy', Number(process.env.TRUST_PROXY_HOPS ?? 1));
app.use(express.json({ limit: '25mb' }));

// Autenticacao por token do Supabase (Authorization: Bearer <access_token>)
const exigeLogin: express.RequestHandler = (req, res, next) => {
    requireAuthenticatedResident(req as AuthenticatedRequest, res, next).catch(next);
};
const exigeAdmin: express.RequestHandler = (req, res, next) => {
    requireAdminRole(req as AuthenticatedRequest, res, next);
};
// Limite por IP para as rotas publicas (cadastro, envio de documento, consulta)
function limitePorIp(nome: string, limite: number, janelaMs: number): express.RequestHandler {
    return (req, res, next) => {
        if (!consumeRateLimit(`${nome}:${getClientIp(req)}`, limite, janelaMs)) {
            return res.status(429).json({ success: false, error: 'Muitas tentativas. Aguarde alguns minutos.' });
        }
        next();
    };
}
const SENHA_MINIMA = 8;

// Apaga o login recem-criado quando o cadastro nao chega a ser gravado,
// para a pessoa poder tentar de novo com o mesmo e-mail.
async function desfazLogin(authUserId: string | null) {
    if (!authUserId) return;
    try {
        await supabase.auth.admin.deleteUser(authUserId);
    } catch (err: any) {
        console.warn('Aviso ao desfazer login de cadastro incompleto:', err?.message);
    }
}
app.use(express.urlencoded({ extended: true, limit: '25mb' }));

// --- ENDPOINT DE UPLOAD DE DOCUMENTOS DE RESIDENTES (SUPABASE STORAGE) ---
app.post('/api/upload-document', limitePorIp('upload', 10, 15 * 60 * 1000), async (req, res) => {
    try {
        const { fileBase64, fileName, contentType = 'image/jpeg' } = req.body || {};
        const folder = 'documents';
        const tiposAceitos = ['image/jpeg', 'image/png', 'image/webp', 'image/heic', 'application/pdf'];
        if (!tiposAceitos.includes(String(contentType))) {
            return res.status(400).json({ success: false, error: 'Envie uma foto (JPG, PNG, WEBP, HEIC) ou PDF.' });
        }
        if (typeof fileBase64 === 'string' && fileBase64.length > 11 * 1024 * 1024) {
            return res.status(413).json({ success: false, error: 'Arquivo maior que 8 MB.' });
        }
        if (!fileBase64 || !fileName) {
            return res.status(400).json({ success: false, error: 'Arquivo (base64) e nome do arquivo são obrigatórios.' });
        }

        const cleanBase64 = fileBase64.replace(/^data:[^;]+;base64,/, '');
        const buffer = Buffer.from(cleanBase64, 'base64');

        const cleanName = fileName.replace(/[^a-zA-Z0-9._-]/g, '_');
        const timestamp = Date.now();
        const filePath = `${folder}/${timestamp}_${cleanName}`;

        const { data, error } = await supabase.storage
            .from('resident-documents')
            .upload(filePath, buffer, {
                contentType,
                upsert: true
            });

        if (error) {
            console.error('Erro ao fazer upload no bucket resident-documents:', error);
            return res.status(500).json({ success: false, error: error.message });
        }

        const { data: publicUrlData } = supabase.storage
            .from('resident-documents')
            .getPublicUrl(filePath);

        const publicUrl = publicUrlData?.publicUrl || `${supabaseUrl}/storage/v1/object/public/resident-documents/${filePath}`;

        return res.json({
            success: true,
            url: publicUrl,
            path: filePath
        });
    } catch (err: any) {
        console.error('Erro interno /api/upload-document:', err);
        return res.status(500).json({ success: false, error: err.message || 'Erro ao processar upload.' });
    }
});

// --- ENDPOINT DE CADASTRO OFICIAL DE RESIDENTE / CANDIDATO ---
app.post('/api/register-candidate', limitePorIp('cadastro', 5, 60 * 60 * 1000), async (req, res) => {
    try {
        const {
            name, email, phone, cpf, rg, birth_date,
            origin_address, family_address,
            emergency_contact_name, emergency_contact_phone,
            occupation, company, university, course,
            instagram, facebook, desired_room_type,
            document_front_url, document_back_url,
            entry_date, password
        } = req.body || {};

        if (!name || !email || !phone || !cpf || !rg || !birth_date || !origin_address || !family_address || !emergency_contact_name || !emergency_contact_phone || !occupation || !company || !instagram || !facebook || !desired_room_type || !document_front_url || !document_back_url) {
            return res.status(400).json({
                success: false,
                error: 'Todos os campos cadastrais e documentos frente e verso são de preenchimento obrigatório.'
            });
        }

        const cleanEmail = email.trim().toLowerCase();

        if (!password || String(password).trim().length < SENHA_MINIMA) {
            return res.status(400).json({ success: false, error: `A senha precisa ter pelo menos ${SENHA_MINIMA} caracteres.` });
        }

        // Ja existe cadastro ou login com este e-mail: nao altera nada.
        // (Antes, a rota trocava a senha e rebaixava o cadastro existente,
        // o que permitia tomar a conta de qualquer morador ou administrador.)
        const jaExiste = await findResidentByEmail(cleanEmail);
        if (jaExiste.resident) {
            return res.status(409).json({
                success: false,
                error: 'Ja existe um cadastro com este e-mail. Entre pelo login ou use "Esqueci minha senha".'
            });
        }

        // 1. Criar credencial no Supabase Auth para acesso ao Dashboard (timeout curto de 3.5s)
        let authUserId: string | null = null;
        if (!supabaseHttpBlocked) {
            try {
                const { data: authCreated, error: authCreateError } = await runWithTimeout(
                    supabase.auth.admin.createUser({
                        email: cleanEmail,
                        password: password.trim(),
                        email_confirm: true,
                        user_metadata: { name: name.trim(), phone: phone.trim() }
                    }),
                    3500,
                    'auth.admin.createUser'
                );

                if (!authCreateError && authCreated?.user) {
                    authUserId = authCreated.user.id;
                    console.log(`✅ Usuário criado no Supabase Auth: ${cleanEmail} (${authUserId})`);
                } else if (authCreateError) {
                    return res.status(409).json({
                        success: false,
                        error: 'Ja existe um login com este e-mail. Entre pelo login ou use "Esqueci minha senha".'
                    });
                }
            } catch (authErr: any) {
                if (String(authErr?.message || '').toLowerCase().includes('fetch failed') || String(authErr?.message || '').toLowerCase().includes('timeout')) {
                    supabaseHttpBlocked = true;
                }
                console.warn('⚠️ Aviso ao sincronizar usuário no Supabase Auth:', authErr.message);
            }
        }

        const metaDoc = JSON.stringify({
            facebook: facebook.trim(),
            desired_room_type: desired_room_type.trim(),
            doc_front: document_front_url.trim(),
            doc_back: document_back_url.trim(),
            registered_at: new Date().toISOString()
        });

        const residentPayload: Record<string, any> = {
            name: name.trim(),
            email: cleanEmail,
            phone: phone.trim(),
            cpf: cpf.trim(),
            rg: rg.trim(),
            birth_date: birth_date.trim(),
            origin_address: origin_address.trim(),
            family_address: family_address.trim(),
            emergency_contact_name: emergency_contact_name.trim(),
            emergency_contact_phone: emergency_contact_phone.trim(),
            occupation: occupation.trim(),
            company: company.trim(),
            university: (university || '').trim(),
            course: (course || '').trim(),
            instagram: instagram.trim(),
            document_number: metaDoc,
            entry_date: entry_date || new Date().toISOString().split('T')[0],
            status: 'Candidato',
            role: 'Morador',
            habilitado: false,
            motivo_bloqueio: 'Aguardando aprovação da administração.',
            internet_active: false,
            rent_value: 900,
            cleaning_fee: 60
        };

        if (authUserId) {
            residentPayload.auth_id = authUserId;
        }

        // Persistência direta e rápida no PostgreSQL primeiro (evita timeout de HTTP interno no container)
        let data: any = null;
        let error: any = null;

        try {
            await withPgClient(async (client) => {
                const existingPg = await client.query(
                    'SELECT id FROM custom_moronavila.residents WHERE LOWER(TRIM(email)) = $1 LIMIT 1',
                    [cleanEmail]
                );
                if (existingPg.rows.length > 0) {
                    throw Object.assign(new Error('Ja existe um cadastro com este e-mail.'), { conflict: true });
                } else {
                    const ins = await client.query(
                        `INSERT INTO custom_moronavila.residents (
                            name, email, phone, cpf, rg, birth_date, origin_address, family_address,
                            emergency_contact_name, emergency_contact_phone, occupation, company,
                            university, course, instagram, document_number, entry_date, status, role,
                            habilitado, motivo_bloqueio, internet_active, rent_value, cleaning_fee, auth_id
                        ) VALUES (
                            $1, $2, $3, $4, $5, $6, $7, $8,
                            $9, $10, $11, $12,
                            $13, $14, $15, $16, $17, 'Candidato', 'Morador',
                            false, $18, false, 900, 60, $19
                        ) RETURNING *`,
                        [
                            residentPayload.name, cleanEmail, residentPayload.phone, residentPayload.cpf,
                            residentPayload.rg, residentPayload.birth_date, residentPayload.origin_address,
                            residentPayload.family_address, residentPayload.emergency_contact_name,
                            residentPayload.emergency_contact_phone, residentPayload.occupation,
                            residentPayload.company, residentPayload.university, residentPayload.course,
                            residentPayload.instagram, residentPayload.document_number,
                            residentPayload.entry_date, residentPayload.motivo_bloqueio, authUserId
                        ]
                    );
                    data = ins.rows[0];
                    error = null;
                }
            });
        } catch (pgErr: any) {
            if (pgErr?.conflict) {
                await desfazLogin(authUserId);
                return res.status(409).json({ success: false, error: pgErr.message });
            }
            console.warn('⚠️ PG direto falhou em /api/register-candidate, tentando Supabase HTTP:', pgErr.message);
            error = pgErr;
        }

        // Fallback via Supabase HTTPS caso o Postgres direto não esteja acessível
        if (error || !data) {
            try {
                const { data: existingResident } = await runWithTimeout(
                    Promise.resolve(
                        supabase
                            .from('residents')
                            .select('id, auth_id')
                            .ilike('email', cleanEmail)
                            .limit(1)
                    ),
                    4000,
                    'register.select'
                );
                const existingId = Array.isArray(existingResident) ? existingResident[0]?.id : (existingResident as any)?.id;

                if (existingId) {
                    return res.status(409).json({ success: false, error: 'Ja existe um cadastro com este e-mail.' });
                } else {
                    const insertRes = await supabase
                        .from('residents')
                        .insert(residentPayload)
                        .select()
                        .single();
                    data = insertRes.data;
                    error = insertRes.error;
                }
                if (error) {
                    await desfazLogin(authUserId);
                    return res.status(500).json({ success: false, error: error.message });
                }
            } catch (sbCatchErr: any) {
                console.error('❌ Erro no Supabase fallback em /api/register-candidate:', sbCatchErr?.message);
                await desfazLogin(authUserId);
                return res.status(500).json({ success: false, error: sbCatchErr?.message || error?.message || 'Erro ao salvar cadastro.' });
            }
        }

        if (!data?.id) {
            await desfazLogin(authUserId);
            return res.status(500).json({ success: false, error: 'Erro ao salvar cadastro.' });
        }

        const aceite = data?.id
            ? await registrarAceite(data.id, req.body?.rules_version, req)
            : { ok: false, error: 'cadastro sem id' };

        // Convite do segundo morador (US-030): o codigo vem do link do e-mail
        const convite = req.body?.convite_codigo
            ? await aceitaConvite(String(req.body.convite_codigo), cleanEmail)
            : null;

        // Envia e-mail de confirmação do cadastro e aguarda confirmação SMTP
        const mailResult = await sendRegistrationConfirmationEmail(cleanEmail, name.trim());

        return res.json({
            success: true,
            resident: data,
            auth_id: authUserId || data?.auth_id || null,
            rulesAccepted: aceite.ok,
            rulesError: aceite.ok ? undefined : aceite.error,
            conviteAceito: convite ? convite.ok : undefined,
            conviteError: convite && !convite.ok ? convite.error : undefined,
            emailSent: mailResult.sent,
            emailError: mailResult.error
        });
    } catch (err: any) {
        console.error('Erro interno /api/register-candidate:', err);
        return res.status(500).json({ success: false, error: err.message || 'Erro ao registrar candidato.' });
    }
});

// --- ENDPOINT SEGURO PARA VINCULAR AUTH_ID AO CANDIDATO RECÉM-CRIADO ---
app.post('/api/link-auth-id', async (req, res) => {
    // Vincula o login (token) ao cadastro com o mesmo e-mail, se ainda nao
    // houver vinculo. O id e o e-mail vem do token, nunca do corpo.
    try {
        const header = req.headers.authorization || '';
        const token = header.startsWith('Bearer ') ? header.slice(7).trim() : '';
        if (!token) return res.status(401).json({ success: false, error: 'Autenticacao obrigatoria.' });
        const { data: authData, error: authError } = await supabase.auth.getUser(token);
        const user = authData?.user;
        if (authError || !user?.email) return res.status(401).json({ success: false, error: 'Sessao invalida.' });
        if (!user.email_confirmed_at) return res.status(403).json({ success: false, error: 'Confirme o e-mail antes.' });
        const { data: alvo, error: findError } = await supabase
            .from('residents')
            .select('id')
            .is('auth_id', null)
            .neq('role', 'Administrador')
            .eq('email', user.email.trim().toLowerCase())
            .limit(2);
        if (findError) throw findError;
        if (!alvo || alvo.length !== 1) return res.json({ success: false, error: 'Nenhum cadastro unico para vincular.' });
        const { error } = await supabase
            .from('residents')
            .update({ auth_id: user.id })
            .eq('id', alvo[0].id)
            .is('auth_id', null);
        if (error) throw error;
        return res.json({ success: true });
    } catch (err: any) {
        console.warn('⚠️ Aviso /api/link-auth-id:', err?.message);
        return res.status(500).json({ success: false, error: err?.message });
    }
});

// --- ENDPOINT DE APROVAÇÃO DE CANDIDATO & DISPARO DE E-MAIL DE ACESSO ---
app.post('/api/send-approval-email', exigeLogin, exigeAdmin, async (req, res) => {
    try {
        const { residentId, email, name } = req.body || {};
        if (!email && !residentId) {
            return res.status(400).json({ success: false, error: 'E-mail ou ID do morador é obrigatório.' });
        }

        const cleanEmail = email ? email.trim().toLowerCase() : null;
        let updatedResident: any = null;

        try {
            await withPgClient(async (client) => {
                const today = new Date().toISOString().split('T')[0];
                const pgRes = residentId
                    ? await client.query(
                          `UPDATE custom_moronavila.residents SET status = 'Ativo', habilitado = true, motivo_bloqueio = NULL, entry_date = $1 WHERE id = $2 RETURNING *`,
                          [today, residentId]
                      )
                    : await client.query(
                          `UPDATE custom_moronavila.residents SET status = 'Ativo', habilitado = true, motivo_bloqueio = NULL, entry_date = $1 WHERE LOWER(TRIM(email)) = $2 RETURNING *`,
                          [today, cleanEmail]
                      );
                if (pgRes.rows.length > 0) updatedResident = pgRes.rows[0];
            });
        } catch (pgErr: any) {
            console.warn('⚠️ PG direto em send-approval-email:', pgErr.message);
        }

        if (!updatedResident && !supabaseHttpBlocked) {
            try {
                let query = supabase.from('residents').update({
                    status: 'Ativo',
                    habilitado: true,
                    motivo_bloqueio: null,
                    entry_date: new Date().toISOString().split('T')[0]
                });

                if (residentId) {
                    query = query.eq('id', residentId);
                } else if (cleanEmail) {
                    query = query.ilike('email', cleanEmail);
                }

                const { data, error: updateErr } = await runWithTimeout(
                    Promise.resolve(query.select().maybeSingle()),
                    3500,
                    'approval.update'
                );
                if (!updateErr && data) {
                    updatedResident = data;
                }
            } catch (err: any) {
                console.warn('⚠️ Aviso Supabase ao atualizar status para Ativo:', err?.message);
            }
        }

        const targetEmail = cleanEmail || updatedResident?.email;
        const targetName = name || updatedResident?.name || 'Morador';

        if (!targetEmail) {
            return res.status(404).json({ success: false, error: 'E-mail do morador não localizado.' });
        }

        // Convidado como segundo morador: a aprovacao liga o cadastro a unidade de quem convidou
        let conviteVinculado: Record<string, unknown> | null = null;
        if (updatedResident?.id && updatedResident.role === 'Morador' && !updatedResident.room_id && updatedResident.email) {
            conviteVinculado = await vinculaConviteAceito(updatedResident.id, updatedResident.email);
            if (conviteVinculado.ok) {
                updatedResident.room_id = conviteVinculado.roomId;
                updatedResident.unit_role = 'segundo';
            }
        }

        // Principal aprovado vira cliente de cobranca. Falha aqui nao desfaz a aprovacao.
        let asaasCustomerId: string | null = null;
        let asaasError: string | undefined;
        if (updatedResident?.id && updatedResident.role === 'Morador' && ASAAS_API_KEY) {
            const sync = await sincronizaClienteAsaas(updatedResident.id);
            asaasCustomerId = ((sync.body as any)?.customerId as string) || null;
            // Segundo morador nao e cliente: nao conta como erro
            if (!asaasCustomerId && sync.status !== 409) asaasError = (sync.body as any)?.error;
            if (asaasError) console.warn('Aprovacao sem cliente Asaas:', asaasError);
        }

        // US-017: o principal recebe a fatura de entrada (caucao e mes corrente).
        // Acesso, aparelhos e biometria esperam o pagamento. Falha aqui nao desfaz a aprovacao.
        let faturaEntrada: Record<string, unknown> | null = null;
        if (updatedResident?.id && updatedResident.role === 'Morador' && updatedResident.unit_role === 'principal' && updatedResident.room_id) {
            const entrada = await emitirFaturaDeEntrada(updatedResident.id, (req as AuthenticatedRequest).authResident?.id);
            faturaEntrada = entrada.body;
            if (entrada.status >= 400) console.warn('Aprovacao sem fatura de entrada:', (entrada.body as any)?.error);
        }

        const mailResult = await sendApprovalEmail(targetEmail, targetName);

        return res.json({
            success: true,
            asaasCustomerId,
            asaasError,
            conviteVinculado,
            faturaEntrada,
            emailSent: mailResult.sent,
            emailError: mailResult.error,
            message: mailResult.sent
                ? 'Morador aprovado e e-mail com dados de acesso enviado com sucesso!'
                : `Morador aprovado, porém o e-mail falhou: ${mailResult.error || 'erro SMTP'}`
        });
    } catch (err: any) {
        console.error('Erro /api/send-approval-email:', err);
        return res.status(500).json({ success: false, error: err.message || 'Erro interno ao processar aprovação.' });
    }
});

// --- ENDPOINT DIRETO PARA DISPARO DE E-MAIL (SEM DEPENDER DE DB NO BACKEND) ---
app.post('/api/send-notification-email', exigeLogin, exigeAdmin, async (req, res) => {
    try {
        const { type, email, name } = req.body || {};
        if (!email || !email.trim()) {
            return res.status(400).json({ success: false, error: 'E-mail obrigatório.' });
        }
        const cleanEmail = email.trim().toLowerCase();
        const residentName = (name || 'Residente').trim();

        const mailResult = type === 'approval'
            ? await sendApprovalEmail(cleanEmail, residentName)
            : await sendRegistrationConfirmationEmail(cleanEmail, residentName);

        return res.json({
            success: mailResult.sent,
            emailSent: mailResult.sent,
            messageId: mailResult.messageId,
            error: mailResult.error,
            message: mailResult.sent
                ? 'E-mail enviado com sucesso!'
                : `Falha ao enviar e-mail SMTP: ${mailResult.error}`
        });
    } catch (err: any) {
        console.error('Erro /api/send-notification-email:', err);
        return res.status(500).json({ success: false, error: err.message || 'Erro interno ao enviar e-mail.' });
    }
});

// --- ENDPOINT PARA LOCALIZAR CADASTRO E REENVIAR ACESSO (GUIA NOVO RESIDENTE) ---
app.post('/api/resend-access-email', limitePorIp('reenvio', 5, 15 * 60 * 1000), async (req, res) => {
    try {
        const { email } = req.body || {};
        if (!email || !email.trim()) {
            return res.status(400).json({
                success: false,
                found: false,
                message: 'Por favor, informe um endereço de e-mail válido.'
            });
        }

        const lookup = await findResidentByEmail(email);

        if (lookup.source === 'error') {
            return res.status(500).json({
                success: false,
                error: lookup.error || 'Erro ao consultar base de dados.'
            });
        }

        const resident = lookup.resident;
        if (!resident) {
            return res.json({
                success: false,
                found: false,
                source: lookup.source,
                message: 'Nenhum cadastro encontrado com este e-mail. Por favor, verifique se digitou corretamente ou realize seu cadastro inicial.'
            });
        }

        const isApproved = resident.status === 'Ativo' && resident.habilitado !== false;

        if (isApproved) {
            const mailResult = await sendApprovalEmail(resident.email, resident.name);
            return res.json({
                success: true,
                found: true,
                approved: true,
                status: 'Ativo',
                source: lookup.source,
                emailSent: mailResult.sent,
                emailError: mailResult.error,
                message: mailResult.sent
                    ? 'Seu cadastro foi localizado e já está aprovado! Reenviamos suas orientações e link de acesso para o seu e-mail.'
                    : `Seu cadastro foi localizado e está aprovado, mas houve falha ao enviar o e-mail (${mailResult.error}). Você já pode entrar no Login normalmente.`
            });
        } else {
            const mailResult = await sendRegistrationConfirmationEmail(resident.email, resident.name);
            return res.json({
                success: true,
                found: true,
                approved: false,
                status: resident.status || 'Candidato',
                source: lookup.source,
                emailSent: mailResult.sent,
                emailError: mailResult.error,
                message: mailResult.sent
                    ? 'Seu cadastro foi localizado! Ele está em fase de análise e aprovação pela administração. Reenviamos o e-mail de confirmação para você.'
                    : `Seu cadastro foi localizado e está em análise, mas o envio de e-mail falhou (${mailResult.error}).`
            });
        }
    } catch (err: any) {
        console.error('Erro /api/resend-access-email:', err);
        return res.status(500).json({ success: false, error: err.message || 'Erro interno ao processar reenvio.' });
    }
});

// --- DIAGNÓSTICO SEGURO DE CONEXÃO (SUPABASE / POSTGRES / SMTP) ---
app.get('/api/diagnostics', exigeLogin, exigeAdmin, async (_req, res) => {
    const diag: Record<string, any> = {
        timestamp: new Date().toISOString(),
        supabaseUrlConfigured: Boolean(supabaseUrl),
        supabaseSchema,
        smtpHost: SMTP_HOST,
        smtpPort: SMTP_PORT,
        smtpUser: SMTP_USER
    };

    try {
        const { count, error } = await supabase.from('residents').select('*', { count: 'exact', head: true });
        diag.supabasePrimary = error ? { ok: false, error: error.message } : { ok: true, residentCount: count };
    } catch (e: any) {
        diag.supabasePrimary = { ok: false, error: e?.message, cause: e?.cause?.code || e?.cause?.message };
    }

    try {
        await withPgClient(async (client) => {
            const r = await client.query('SELECT COUNT(*)::int AS total FROM custom_moronavila.residents');
            diag.postgresDirect = { ok: true, residentCount: r.rows[0]?.total };
        });
    } catch (e: any) {
        diag.postgresDirect = { ok: false, error: e?.message };
    }

    try {
        await smtpTransporter.verify();
        diag.smtp465 = { ok: true };
    } catch (e: any) {
        diag.smtp465 = { ok: false, error: e?.message };
        try {
            await smtpTransporter587.verify();
            diag.smtp587 = { ok: true };
        } catch (e2: any) {
            diag.smtp587 = { ok: false, error: e2?.message };
        }
    }

    res.json(diag);
});

// --- HEALTH CHECK (EASYPANEL / CONTROL TOWER CONTRACT) ---
app.get('/health', (req, res) => {
    res.status(200).json({
        status: 'ok',
        service: 'moronavila',
        schema: process.env.CONTROL_TOWER_SCHEMA_NAME || 'custom_moronavila',
        timestamp: new Date().toISOString(),
        uptime: process.uptime()
    });
});

app.get('/api/health', (req, res) => {
    res.status(200).json({
        status: 'ok',
        service: 'moronavila',
        schema: process.env.CONTROL_TOWER_SCHEMA_NAME || 'custom_moronavila',
        timestamp: new Date().toISOString()
    });
});


type AuthenticatedRequest = express.Request & {
    authUser?: {
        id: string;
        email?: string | null;
    };
    authResident?: any;
};

const requestBuckets = new Map<string, { count: number; resetAt: number }>();

// req.ip respeita "trust proxy" (TRUST_PROXY_HOPS, padrao 1 = o proxy do
// Easypanel). Ler X-Forwarded-For direto deixaria o cliente inventar o IP.
function getClientIp(req: express.Request): string {
    return req.ip || req.socket.remoteAddress || 'unknown';
}

function consumeRateLimit(key: string, limit: number, windowMs: number): boolean {
    const now = Date.now();
    const bucket = requestBuckets.get(key);

    if (!bucket || bucket.resetAt <= now) {
        requestBuckets.set(key, {
            count: 1,
            resetAt: now + windowMs
        });
        return true;
    }

    if (bucket.count >= limit) {
        return false;
    }

    bucket.count += 1;
    return true;
}

function escapeHtml(value: string): string {
    return value
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

async function requireAuthenticatedResident(
    req: AuthenticatedRequest,
    res: express.Response,
    next: express.NextFunction
) {
    const authorizationHeader = req.headers.authorization || '';
    const token = authorizationHeader.startsWith('Bearer ')
        ? authorizationHeader.slice('Bearer '.length).trim()
        : '';

    if (!token) {
        return res.status(401).json({ error: 'Autenticacao obrigatoria.' });
    }

    const authResult = await supabase.auth.getUser(token);
    const authUser = authResult.data.user;

    if (authResult.error || !authUser) {
        return res.status(401).json({ error: 'Sessao invalida ou expirada.' });
    }

    const residentResult = await supabase
        .from('residents')
        .select('id, auth_id, name, email, role, room_id, mac_address, internet_active, bed_identifier, phone, habilitado, motivo_bloqueio')
        .eq('auth_id', authUser.id)
        .maybeSingle();

    if (residentResult.error || !residentResult.data) {
        return res.status(403).json({ error: 'Cadastro do morador nao encontrado.' });
    }

    if (residentResult.data.role === 'Morador' && residentResult.data.habilitado === false) {
        const reason = residentResult.data.motivo_bloqueio
            ? ` Motivo: ${residentResult.data.motivo_bloqueio}`
            : '';
        return res.status(403).json({ error: `Acesso desabilitado para este morador.${reason}` });
    }

    req.authUser = {
        id: authUser.id,
        email: authUser.email
    };
    req.authResident = residentResult.data;

    next();
}

function requireAdminRole(
    req: AuthenticatedRequest,
    res: express.Response,
    next: express.NextFunction
) {
    if (req.authResident?.role !== 'Administrador') {
        return res.status(403).json({ error: 'Acesso restrito a administradores.' });
    }

    next();
}

// A pagina /mac (deteccao de MAC por ARP) foi removida na fase 1: o
// roteador OpenWrt e quem identifica os aparelhos da rede.

// --- REGULAMENTO VERSIONADO (PRD M8) ---

async function regulamentoVigente(): Promise<{ version: string; title: string; content: string; content_hash: string; items?: any[] } | null> {
    // "items" vem da migracao 20261202_01. Sem ela aplicada, cai no select antigo.
    let { data, error } = await supabase
        .from('rules')
        .select('version, title, content, content_hash, items')
        .eq('is_current', true)
        .maybeSingle();
    if (error) {
        const retry = await supabase
            .from('rules')
            .select('version, title, content, content_hash')
            .eq('is_current', true)
            .maybeSingle();
        data = retry.data as any;
        error = retry.error;
    }
    if (error) {
        console.warn('Aviso ao ler regulamento vigente:', error.message);
        return null;
    }
    return data;
}

// Grava o aceite com o hash do texto vigente, IP e navegador.
// So aceita a versao que esta vigente no momento.
async function registrarAceite(residentId: string, versao: unknown, req: express.Request): Promise<{ ok: boolean; error?: string }> {
    const vigente = await regulamentoVigente();
    if (!vigente) return { ok: false, error: 'Nenhuma versao do regulamento publicada.' };
    if (String(versao || '') !== vigente.version) {
        return { ok: false, error: `Versao aceita (${versao || 'nenhuma'}) diferente da vigente (${vigente.version}).` };
    }
    const { error } = await supabase.from('rule_acceptances').upsert({
        resident_id: residentId,
        rules_version: vigente.version,
        content_hash: vigente.content_hash,
        ip: getClientIp(req),
        user_agent: String(req.headers['user-agent'] || '').slice(0, 300)
    }, { onConflict: 'resident_id,rules_version', ignoreDuplicates: true });
    return error ? { ok: false, error: error.message } : { ok: true };
}

app.get('/api/rules/current', async (_req, res) => {
    const vigente = await regulamentoVigente();
    if (!vigente) return res.status(404).json({ success: false, error: 'Nenhuma versao publicada.' });
    res.setHeader('Cache-Control', 'public, max-age=300');
    return res.json({ success: true, ...vigente });
});

app.get('/api/rules/status', exigeLogin, async (req, res) => {
    const resident = (req as AuthenticatedRequest).authResident;
    const vigente = await regulamentoVigente();
    if (!vigente) return res.json({ success: true, current: null, accepted: true });
    const { data } = await supabase
        .from('rule_acceptances')
        .select('accepted_at')
        .eq('resident_id', resident.id)
        .eq('rules_version', vigente.version)
        .maybeSingle();
    return res.json({ success: true, current: vigente.version, accepted: Boolean(data), acceptedAt: data?.accepted_at || null });
});

app.post('/api/rules/accept', exigeLogin, async (req, res) => {
    const resident = (req as AuthenticatedRequest).authResident;
    const result = await registrarAceite(resident.id, req.body?.version, req);
    if (!result.ok) return res.status(400).json({ success: false, error: result.error });
    return res.json({ success: true });
});

// --- CLIENTE NO ASAAS (US-015) ---
// Cria o cliente de cobranca do principal da unidade. So roda quando o
// administrador chama; nada dispara sozinho. Repetir a chamada nao cria
// segundo cliente: reaproveita o gravado ou o que o Asaas ja tem com a
// mesma externalReference.

type ResultadoSyncAsaas = { status: number; body: Record<string, unknown> };

// Cria (ou reaproveita) o cliente do Asaas do principal. Usada pela rota do
// administrador e pela aprovacao do morador.
async function sincronizaClienteAsaas(residentId: string, dryRun = false): Promise<ResultadoSyncAsaas> {
    if (!ASAAS_API_KEY) {
        return { status: 503, body: { success: false, error: 'ASAAS_API_KEY nao configurada no servidor.' } };
    }
    if (!residentId) {
        return { status: 400, body: { success: false, error: 'residentId obrigatorio.' } };
    }

    const { data: resident, error: readError } = await supabase
        .from('residents')
        .select('id, name, email, cpf, phone, role, status, unit_role, asaas_customer_id')
        .eq('id', residentId)
        .maybeSingle();
    if (readError) {
        const faltaColuna = /asaas_customer_id/.test(readError.message);
        return {
            status: faltaColuna ? 503 : 500,
            body: { success: false, error: faltaColuna ? 'Migracao 20261202_02_cobranca_base ainda nao aplicada.' : readError.message }
        };
    }
    if (!resident) return { status: 404, body: { success: false, error: 'Morador nao encontrado.' } };
    if (resident.role !== 'Morador') {
        return { status: 400, body: { success: false, error: 'Somente moradores viram clientes de cobranca.' } };
    }
    if (resident.unit_role !== 'principal') {
        return { status: 409, body: { success: false, error: 'O cliente de cobranca e o morador principal da unidade.' } };
    }
    if (resident.asaas_customer_id) {
        return { status: 200, body: { success: true, created: false, customerId: resident.asaas_customer_id } };
    }

    const cpfCnpj = String(resident.cpf || '').replace(/\D/g, '');
    if (cpfCnpj.length !== 11 && cpfCnpj.length !== 14) {
        return { status: 400, body: { success: false, error: 'CPF do morador ausente ou invalido.' } };
    }
    if (!resident.name || !resident.email) {
        return { status: 400, body: { success: false, error: 'Nome e e-mail do morador sao obrigatorios.' } };
    }
    const telefone = String(resident.phone || '').replace(/\D/g, '');

    const payload: Record<string, unknown> = {
        name: resident.name,
        email: resident.email,
        cpfCnpj,
        externalReference: resident.id,
        // O sistema envia os proprios avisos; o Asaas nao escreve ao morador
        notificationDisabled: true
    };
    if (telefone.length >= 10) payload.mobilePhone = telefone;

    if (dryRun) {
        return { status: 200, body: { success: true, dryRun: true, wouldSend: { ...payload, cpfCnpj: `***${cpfCnpj.slice(-4)}` } } };
    }

    try {
        const headers = { 'Content-Type': 'application/json', 'access_token': ASAAS_API_KEY };

        let customerId: string | null = null;
        let created = false;

        const busca = await fetch(`${ASAAS_API_URL}/customers?externalReference=${encodeURIComponent(resident.id)}`, { headers });
        const buscaJson: any = await busca.json().catch(() => ({}));
        if (!busca.ok) {
            throw new Error(buscaJson?.errors?.[0]?.description || `Asaas respondeu ${busca.status} na busca do cliente.`);
        }
        if (Array.isArray(buscaJson.data) && buscaJson.data[0]?.id) {
            customerId = String(buscaJson.data[0].id);
        } else {
            const resposta = await fetch(`${ASAAS_API_URL}/customers`, { method: 'POST', headers, body: JSON.stringify(payload) });
            const json: any = await resposta.json().catch(() => ({}));
            if (!resposta.ok || !json?.id) {
                throw new Error(json?.errors?.[0]?.description || `Asaas respondeu ${resposta.status} ao criar o cliente.`);
            }
            customerId = String(json.id);
            created = true;
        }

        // Grava so se ainda estiver vazio: duas chamadas juntas nao sobrescrevem
        const { error: gravaError } = await supabase
            .from('residents')
            .update({ asaas_customer_id: customerId })
            .eq('id', resident.id)
            .is('asaas_customer_id', null);
        if (gravaError) throw new Error(gravaError.message);

        return { status: 200, body: { success: true, created, customerId } };
    } catch (err: any) {
        console.error('Erro ao sincronizar cliente Asaas:', err?.message);
        return { status: 502, body: { success: false, error: err?.message || 'Falha ao falar com o Asaas.' } };
    }
}

app.post('/api/asaas/customers/sync', limitePorIp('asaas-sync', 30, 15 * 60 * 1000), exigeLogin, exigeAdmin, async (req, res) => {
    const resultado = await sincronizaClienteAsaas(String(req.body?.residentId || '').trim(), req.body?.dryRun === true);
    return res.status(resultado.status).json(resultado.body);
});

// --- ENDPOINTS DE PAGAMENTO PIX ---

app.post('/api/payments/pix', async (req, res) => {
    return requireAuthenticatedResident(req as AuthenticatedRequest, res, async () => {
        const { residentId, paymentId } = req.body || {};
        const authReq = req as AuthenticatedRequest;
        const authResident = authReq.authResident;
        const isAdmin = authResident?.role === 'Administrador';
        const targetResidentId = isAdmin && residentId ? residentId : authResident.id;

        if (!paymentId) {
            return res.status(400).json({ success: false, error: 'paymentId obrigatorio.' });
        }

        try {
            const paymentResult = await supabase
                .from('payments')
                .select('id, resident_id, amount, due_date, description, month, external_id, pix_qr_code, pix_copy_paste, expiration_date')
                .eq('id', paymentId)
                .eq('resident_id', targetResidentId)
                .maybeSingle();

            if (paymentResult.error || !paymentResult.data) {
                return res.status(404).json({ success: false, error: 'Pagamento nao encontrado para o residente autenticado.' });
            }

            const payment = paymentResult.data;

            if (payment.pix_qr_code && payment.pix_copy_paste) {
                return res.json({
                    success: true,
                    qrCode: payment.pix_qr_code,
                    copyPaste: payment.pix_copy_paste,
                    expirationDate: payment.expiration_date || null
                });
            }

            if (!ASAAS_API_KEY) {
                return res.status(503).json({ success: false, error: 'Cobranca indisponivel: ASAAS_API_KEY nao configurada no servidor.' });
            }

            const residentResult = await supabase
                .from('residents')
                .select('id, room_id, unit_role, asaas_customer_id')
                .eq('id', targetResidentId)
                .maybeSingle();

            if (residentResult.error || !residentResult.data) {
                return res.status(404).json({ success: false, error: 'Residente nao encontrado.' });
            }

            // A cobranca vai para o cliente do principal da unidade (cus_...)
            let customerId: string | null = residentResult.data.asaas_customer_id || null;
            if (!customerId && residentResult.data.unit_role === 'segundo' && residentResult.data.room_id) {
                const { data: principal } = await supabase
                    .from('residents')
                    .select('asaas_customer_id')
                    .eq('room_id', residentResult.data.room_id)
                    .eq('unit_role', 'principal')
                    .maybeSingle();
                customerId = principal?.asaas_customer_id || null;
            }
            if (!customerId && residentResult.data.unit_role === 'principal') {
                const sync = await sincronizaClienteAsaas(residentResult.data.id);
                customerId = (sync.body as any)?.customerId || null;
                if (!customerId) {
                    return res.status(sync.status >= 400 ? sync.status : 409).json({
                        success: false,
                        error: (sync.body as any)?.error || 'Cliente de cobranca nao criado.'
                    });
                }
            }
            if (!customerId) {
                return res.status(409).json({
                    success: false,
                    error: 'A unidade ainda nao tem cliente de cobranca. Fale com a administracao.'
                });
            }

            const response = await fetch(`${ASAAS_API_URL}/payments`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'access_token': ASAAS_API_KEY
                },
                body: JSON.stringify({
                    billingType: 'PIX',
                    customer: customerId,
                    value: payment.amount,
                    description: payment.description || `VPR Manager - ${payment.month}`,
                    externalReference: payment.id,
                    dueDate: payment.due_date || new Date().toISOString().split('T')[0]
                })
            });

            const paymentData = await response.json();
            if (!response.ok) {
                return res.status(502).json({
                    success: false,
                    error: paymentData.errors?.[0]?.description || `Asaas respondeu ${response.status} ao criar a cobranca.`
                });
            }

            const qrResponse = await fetch(`${ASAAS_API_URL}/payments/${paymentData.id}/pixQrCode`, {
                headers: { 'access_token': ASAAS_API_KEY }
            });
            const qrData = await qrResponse.json();
            if (!qrResponse.ok || !qrData?.payload) {
                return res.status(502).json({
                    success: false,
                    error: qrData?.errors?.[0]?.description || `Asaas respondeu ${qrResponse.status} ao gerar o QR Code.`
                });
            }

            await supabase
                .from('payments')
                .update({
                    external_id: paymentData.id,
                    pix_qr_code: qrData.encodedImage,
                    pix_copy_paste: qrData.payload,
                    expiration_date: qrData.expirationDate
                })
                .eq('id', payment.id)
                .eq('resident_id', targetResidentId);

            return res.json({
                success: true,
                qrCode: qrData.encodedImage,
                copyPaste: qrData.payload,
                expirationDate: qrData.expirationDate
            });
        } catch (err: any) {
            console.error('Erro PIX:', err);
            return res.status(500).json({ success: false, error: err.message });
        }
    });
});

// Comparacao em tempo constante de segredos e tokens
function segredoIgual(enviado: unknown, esperado: string): boolean {
    if (!esperado || typeof enviado !== 'string') return false;
    const x = Buffer.from(enviado);
    const y = Buffer.from(esperado);
    return x.length === y.length && timingSafeEqual(x, y);
}

app.post('/api/payments/webhook', async (req, res) => {
    if (!ASAAS_WEBHOOK_SECRET) {
        console.warn('ASAAS_WEBHOOK_SECRET nao configurada no .env.local');
        return res.status(503).json({ error: 'Webhook de pagamentos indisponivel.' });
    }

    const providedSecret =
        req.headers['x-asaas-webhook-secret'] ||
        req.headers['asaas-access-token'] ||
        req.headers['x-webhook-secret'];

    if (!segredoIgual(Array.isArray(providedSecret) ? providedSecret[0] : providedSecret, ASAAS_WEBHOOK_SECRET)) {
        return res.status(401).json({ error: 'Webhook nao autorizado.' });
    }

    const event = req.body || {};
    const tipoEvento = String(event.event || '');
    const pagamento = event.payment || {};
    console.log('Webhook Asaas recebido:', tipoEvento);

    // Idempotencia (US-020): o mesmo evento nao produz efeito duas vezes.
    // Sem o id do evento, usa evento + cobranca. Sem a tabela (migracao nao
    // aplicada), segue sem idempotencia e avisa no log.
    const eventId = String(event.id || (tipoEvento && pagamento.id ? `${tipoEvento}:${pagamento.id}` : ''));
    if (eventId) {
        const { error: eventoError } = await supabase
            .from('webhook_events')
            .insert({ event_id: eventId, provider: 'asaas', event_type: tipoEvento, payload: event });
        if (eventoError) {
            if (eventoError.code === '23505') return res.status(200).send('OK');
            if (eventoError.code === '42P01' || /webhook_events/.test(eventoError.message)) {
                console.warn('webhook_events ausente; processando sem idempotencia.');
            } else {
                console.error('Erro ao registrar evento do webhook:', eventoError.message);
                return res.status(500).json({ error: 'Falha ao registrar o evento.' });
            }
        }
    }

    const pago = tipoEvento === 'PAYMENT_RECEIVED' || tipoEvento === 'PAYMENT_CONFIRMED';
    const vencido = tipoEvento === 'PAYMENT_OVERDUE';

    try {
        // Cobranca avulsa antiga (payments)
        if (pago && pagamento.externalReference) {
            await supabase
                .from('payments')
                .update({ status: 'Pago', payment_date: new Date().toISOString().split('T')[0] })
                .eq('id', pagamento.externalReference);
        }

        // Fatura da unidade (invoices), ligada pela cobranca do Asaas
        if ((pago || vencido) && pagamento.id) {
            const { data: fatura } = await supabase
                .from('invoices')
                .select('*')
                .eq('asaas_payment_id', pagamento.id)
                .maybeSingle();
            if (fatura) {
                if (pago && fatura.status !== 'paga') {
                    await supabase.from('invoices').update({ status: 'paga', paid_at: new Date().toISOString() }).eq('id', fatura.id);
                    // US-021: fatura paga reativa a internet da unidade (as listas de rede refletem em ate 1 minuto)
                    // Fatura de saida nao reativa ninguem; so reativa quem ainda esta ativo
                    if (fatura.kind !== 'saida') {
                        await supabase.from('residents').update({ internet_active: true }).eq('room_id', fatura.room_id).eq('role', 'Morador').eq('status', 'Ativo');
                    }
                } else if (vencido && fatura.status === 'emitida') {
                    await supabase.from('invoices').update({ status: 'vencida' }).eq('id', fatura.id);
                }
            }
        }
    } catch (err) {
        console.error('Erro ao aplicar evento do webhook:', err);
        // Libera o evento para o Asaas poder reenviar
        if (eventId) await supabase.from('webhook_events').delete().eq('event_id', eventId);
        return res.status(500).json({ error: 'Falha ao aplicar o evento.' });
    }

    res.status(200).send('OK');
});

// --- FATURAS (US-017, US-018, US-019, US-023, US-033, US-075) ---
// O calculo mora em src/lib/regras/faturas.ts (com testes). Aqui so se le o
// banco, grava a fatura e pede a cobranca ao Asaas. Nenhum valor e definido:
// aluguel vem de rooms.price_one/price_two e caucao de rental_conditions.

const FERIADOS = (process.env.FERIADOS || '').split(',').map((d) => d.trim()).filter((d) => /^\d{4}-\d{2}-\d{2}$/.test(d));
const FATURA_EMISSAO_AUTOMATICA = process.env.FATURA_EMISSAO_AUTOMATICA === 'true';

type ErroDeBanco = { code?: string; message: string };

async function condicoesDeLocacao() {
    const { data } = await supabase.from('rental_conditions').select('deposit_months, cleaning_fee_fixed, pro_rata_enabled').maybeSingle();
    return {
        mesesDeCaucao: Number(data?.deposit_months ?? 1),
        chavesEDanos: Number(data?.cleaning_fee_fixed ?? 185),
        proRataHabilitado: data?.pro_rata_enabled !== false
    };
}

function faltaMigracaoDeFaturas(error: ErroDeBanco): boolean {
    return error.code === '42P01' || error.code === '42703' || /invoices|invoice_items|kind|devolucao/.test(error.message);
}

// Grava a fatura (rascunho) com os itens. Se os itens falham, a fatura sai junto.
async function gravaFatura(params: {
    roomId: string; residentId: string; kind: 'entrada' | 'mensal' | 'saida';
    calculo: FaturaCalculada; devolucao?: number; criadaPor?: string | null;
}): Promise<{ id?: string; duplicada?: boolean; error?: ErroDeBanco }> {
    const { data, error } = await supabase.from('invoices').insert({
        room_id: params.roomId,
        resident_id: params.residentId,
        kind: params.kind,
        reference_month: params.calculo.competencia,
        due_date: params.calculo.vencimento,
        total: params.calculo.total,
        devolucao: params.devolucao || 0,
        status: 'rascunho',
        created_by: params.criadaPor || null
    }).select('id').single();
    if (error) return error.code === '23505' ? { duplicada: true } : { error };

    const { error: itensError } = await supabase.from('invoice_items').insert(
        params.calculo.itens.map((item) => ({ invoice_id: data.id, ...item }))
    );
    if (itensError) {
        await supabase.from('invoices').delete().eq('id', data.id);
        return { error: itensError };
    }
    return { id: data.id };
}

// Pede a cobranca PIX ao Asaas e passa a fatura para "emitida". Procura antes
// pela externalReference para nao duplicar a cobranca se uma tentativa anterior
// caiu no meio. Fatura de total zero (saida quitada pela caucao) nao vai ao Asaas.
async function emitirFaturaNoAsaas(invoiceId: string): Promise<{ status: number; body: Record<string, unknown> }> {
    const { data: fatura, error } = await supabase.from('invoices')
        .select('id, room_id, resident_id, kind, status, total, due_date, reference_month, asaas_payment_id').eq('id', invoiceId).maybeSingle();
    if (error) return { status: faltaMigracaoDeFaturas(error) ? 503 : 500, body: { success: false, error: faltaMigracaoDeFaturas(error) ? 'Migracao 20261202_11_faturas_emissao ainda nao aplicada.' : error.message } };
    if (!fatura) return { status: 404, body: { success: false, error: 'Fatura nao encontrada.' } };
    if (fatura.status === 'emitida' || fatura.status === 'paga') return { status: 200, body: { success: true, jaEmitida: true, status: fatura.status } };
    if (fatura.status !== 'rascunho') return { status: 409, body: { success: false, error: `Fatura ${fatura.status} nao pode ser emitida.` } };

    if (Number(fatura.total) === 0) {
        await supabase.from('invoices').update({ status: 'paga', issued_at: new Date().toISOString(), paid_at: new Date().toISOString() }).eq('id', fatura.id);
        return { status: 200, body: { success: true, status: 'paga', semCobranca: true } };
    }
    if (!ASAAS_API_KEY) return { status: 503, body: { success: false, error: 'ASAAS_API_KEY nao configurada no servidor.' } };

    const { data: cliente } = await supabase.from('residents').select('id, asaas_customer_id').eq('id', fatura.resident_id).maybeSingle();
    let customerId: string | null = cliente?.asaas_customer_id || null;
    if (!customerId) {
        const sync = await sincronizaClienteAsaas(fatura.resident_id);
        customerId = ((sync.body as any)?.customerId as string) || null;
        if (!customerId) return { status: sync.status >= 400 ? sync.status : 409, body: { success: false, error: (sync.body as any)?.error || 'Cliente de cobranca nao criado.' } };
    }

    try {
        const headers = { 'Content-Type': 'application/json', 'access_token': ASAAS_API_KEY };
        let cobranca: any = null;
        const busca = await fetch(`${ASAAS_API_URL}/payments?externalReference=${encodeURIComponent(fatura.id)}`, { headers });
        const buscaJson: any = await busca.json().catch(() => ({}));
        if (busca.ok && Array.isArray(buscaJson.data) && buscaJson.data[0]?.id) cobranca = buscaJson.data[0];
        if (!cobranca) {
            const vencimento = fatura.due_date && fatura.due_date > hoje() ? fatura.due_date : hoje();
            const resposta = await fetch(`${ASAAS_API_URL}/payments`, {
                method: 'POST', headers,
                body: JSON.stringify({
                    billingType: 'PIX', customer: customerId, value: Number(fatura.total), dueDate: vencimento,
                    description: `Fatura ${fatura.kind} ${String(fatura.reference_month).slice(0, 7)}`,
                    externalReference: fatura.id
                })
            });
            cobranca = await resposta.json().catch(() => ({}));
            if (!resposta.ok || !cobranca?.id) throw new Error(cobranca?.errors?.[0]?.description || `Asaas respondeu ${resposta.status} ao criar a cobranca.`);
        }
        const qrResposta = await fetch(`${ASAAS_API_URL}/payments/${cobranca.id}/pixQrCode`, { headers });
        const qr: any = await qrResposta.json().catch(() => ({}));
        if (!qrResposta.ok || !qr?.payload) throw new Error(qr?.errors?.[0]?.description || `Asaas respondeu ${qrResposta.status} ao gerar o QR Code.`);

        const { error: gravaError } = await supabase.from('invoices').update({
            status: 'emitida', issued_at: new Date().toISOString(), asaas_payment_id: cobranca.id,
            pix_qr_code: qr.encodedImage || null, pix_copy_paste: qr.payload, pix_expires_at: qr.expirationDate || null
        }).eq('id', fatura.id);
        if (gravaError) throw new Error(gravaError.message);
        return { status: 200, body: { success: true, status: 'emitida', asaasPaymentId: cobranca.id } };
    } catch (err: any) {
        console.error('Erro ao emitir fatura no Asaas:', err?.message);
        return { status: 502, body: { success: false, error: err?.message || 'Falha ao falar com o Asaas.' } };
    }
}

// US-017: caucao mais mes corrente (e chaves e danos), em nome do principal.
async function emitirFaturaDeEntrada(residentId: string, criadaPor?: string | null, emitir = true): Promise<{ status: number; body: Record<string, unknown> }> {
    const { data: morador, error } = await supabase.from('residents')
        .select('id, name, role, status, unit_role, room_id, entry_date').eq('id', residentId).maybeSingle();
    if (error) return { status: 500, body: { success: false, error: error.message } };
    if (!morador || morador.role !== 'Morador') return { status: 404, body: { success: false, error: 'Morador nao encontrado.' } };
    if (morador.unit_role !== 'principal' || !morador.room_id) {
        return { status: 409, body: { success: false, error: 'A fatura de entrada e do morador principal de uma unidade.' } };
    }
    const { data: unidade } = await supabase.from('rooms').select('id, price_one').eq('id', morador.room_id).maybeSingle();
    if (!unidade?.price_one) return { status: 409, body: { success: false, error: 'A unidade nao tem price_one cadastrado.' } };

    const condicoes = await condicoesDeLocacao();
    const calculo = calculaFaturaDeEntrada({
        aluguel: Number(unidade.price_one),
        dataEntrada: String(morador.entry_date || hoje()).slice(0, 10),
        ...condicoes
    });
    const gravada = await gravaFatura({ roomId: morador.room_id, residentId: morador.id, kind: 'entrada', calculo, criadaPor });
    if (gravada.error) {
        const falta = faltaMigracaoDeFaturas(gravada.error);
        return { status: falta ? 503 : 500, body: { success: false, error: falta ? 'Migracao 20261202_11_faturas_emissao ainda nao aplicada.' : gravada.error.message } };
    }
    let faturaId = gravada.id;
    if (gravada.duplicada) {
        const { data: existente } = await supabase.from('invoices').select('id')
            .eq('room_id', morador.room_id).eq('reference_month', calculo.competencia).eq('kind', 'entrada').neq('status', 'cancelada').maybeSingle();
        faturaId = existente?.id;
        if (!faturaId) return { status: 409, body: { success: false, error: 'Ja existe uma fatura de entrada para a unidade neste mes.' } };
    }
    await gravaAuditoria(null, 'fatura_entrada_criada', 'invoices', faturaId!, { room_id: morador.room_id, total: calculo.total });
    if (!emitir) return { status: 201, body: { success: true, invoiceId: faturaId, total: calculo.total, status: 'rascunho' } };
    const emissao = await emitirFaturaNoAsaas(faturaId!);
    return { status: emissao.status === 200 ? 201 : emissao.status, body: { ...emissao.body, invoiceId: faturaId, total: calculo.total } };
}

// Unidades cuja fatura de entrada ainda nao foi paga: acesso, aparelhos e biometria esperam (RF-21)
async function unidadesComEntradaPendente(): Promise<Set<string>> {
    const { data, error } = await supabase.from('invoices').select('room_id').eq('kind', 'entrada').in('status', ['rascunho', 'emitida', 'vencida']);
    if (error) return new Set();
    return new Set((data || []).map((f: any) => f.room_id));
}

// US-018: uma fatura mensal por unidade, em nome do principal, valor pelos moradores ativos.
// Repetir a rotina nao duplica (indice unico por unidade, mes e tipo).
async function criaFaturasMensais(competenciaEntrada: string, emitir: boolean, criadaPor?: string | null) {
    const competencia = primeiroDiaDoMes(competenciaEntrada);
    const { data: unidades, error } = await supabase.from('rooms').select('id, name, price_one, price_two, is_common_area');
    if (error) throw new Error(error.message);
    const { data: moradores, error: moradoresError } = await supabase.from('residents')
        .select('id, name, room_id, unit_role, status, role, entry_date').eq('role', 'Morador').not('room_id', 'is', null);
    if (moradoresError) throw new Error(moradoresError.message);

    const mesPassado = mesAnterior(competencia);
    const criadas: string[] = [];
    const jaExistiam: string[] = [];
    const puladas: Array<{ roomId: string; motivo: string }> = [];

    for (const unidade of (unidades || []).filter((u: any) => !u.is_common_area)) {
        const ativos = (moradores || []).filter((m: any) => m.room_id === unidade.id && !STATUS_SEM_VAGA.includes(m.status));
        if (ativos.length === 0) continue;
        const principal = ativos.find((m: any) => m.unit_role === 'principal');
        if (!principal) { puladas.push({ roomId: unidade.id, motivo: 'unidade sem morador principal ativo' }); continue; }
        // Quem entrou depois do dia 1 do mes anterior paga o ajuste proporcional agora
        const entradasDoSegundo = ativos
            .filter((m: any) => m.unit_role === 'segundo' && m.entry_date && String(m.entry_date).slice(0, 7) === mesPassado.slice(0, 7))
            .map((m: any) => ({ residentId: m.id, nome: m.name, dataEntrada: String(m.entry_date).slice(0, 10) }));
        let calculo: FaturaCalculada;
        try {
            calculo = calculaFaturaMensal({
                competencia, unidade: { price_one: unidade.price_one, price_two: unidade.price_two },
                nomeDaUnidade: unidade.name, moradoresAtivos: Math.min(ativos.length, 2), entradasDoSegundo, feriados: FERIADOS
            });
        } catch (err: any) { puladas.push({ roomId: unidade.id, motivo: err.message }); continue; }

        const gravada = await gravaFatura({ roomId: unidade.id, residentId: principal.id, kind: 'mensal', calculo, criadaPor });
        if (gravada.duplicada) { jaExistiam.push(unidade.id); continue; }
        if (gravada.error) { puladas.push({ roomId: unidade.id, motivo: gravada.error.message }); continue; }
        criadas.push(gravada.id!);
        // O consumo fechado do mes anterior entra como itens da fatura (US-075)
        await anexaConsumoAFatura(gravada.id!, unidade.id, mesPassado).catch((e) => console.warn('Consumo nao anexado:', e?.message));
        if (emitir) await emitirFaturaNoAsaas(gravada.id!);
    }
    return { competencia, criadas: criadas.length, jaExistiam: jaExistiam.length, puladas };
}

function competenciaDaRequisicao(valor: unknown): string | null {
    const texto = String(valor || '').trim();
    if (!texto) return primeiroDiaDoMes(hoje());
    return /^\d{4}-(0[1-9]|1[0-2])$/.test(texto) ? `${texto}-01` : null;
}

app.post('/api/faturas/entrada', limitePorIp('fatura-entrada', 30, 15 * 60 * 1000), exigeLogin, exigeAdmin, async (req, res) => {
    const admin = (req as AuthenticatedRequest).authResident;
    const resultado = await emitirFaturaDeEntrada(String(req.body?.residentId || ''), admin?.id, req.body?.emitir !== false);
    return res.status(resultado.status).json(resultado.body);
});

app.post('/api/faturas/mensal', limitePorIp('fatura-mensal', 10, 15 * 60 * 1000), exigeLogin, exigeAdmin, async (req, res) => {
    const competencia = competenciaDaRequisicao(req.body?.competencia);
    if (!competencia) return res.status(400).json({ success: false, error: 'competencia deve ser AAAA-MM.' });
    try {
        const admin = (req as AuthenticatedRequest).authResident;
        const resumo = await criaFaturasMensais(competencia, req.body?.emitir === true, admin?.id);
        await gravaAuditoria(admin?.auth_id, 'faturas_mensais_criadas', 'invoices', null, { competencia, criadas: resumo.criadas });
        return res.json({ success: true, ...resumo });
    } catch (err: any) {
        const falta = faltaMigracaoDeFaturas({ message: err?.message || '' });
        return res.status(falta ? 503 : 500).json({ success: false, error: falta ? 'Migracao 20261202_11_faturas_emissao ainda nao aplicada.' : err?.message });
    }
});

// O administrador revisa o rascunho e emite
app.post('/api/faturas/:id/emitir', limitePorIp('fatura-emitir', 60, 15 * 60 * 1000), exigeLogin, exigeAdmin, async (req, res) => {
    const resultado = await emitirFaturaNoAsaas(String(req.params.id || ''));
    if (resultado.status === 200) await gravaAuditoria((req as AuthenticatedRequest).authResident?.auth_id, 'fatura_emitida', 'invoices', String(req.params.id), {});
    return res.status(resultado.status).json(resultado.body);
});

// US-023: na saida a caucao quita o ultimo periodo e danos descontam
app.post('/api/faturas/saida', limitePorIp('fatura-saida', 20, 15 * 60 * 1000), exigeLogin, exigeAdmin, async (req, res) => {
    const admin = (req as AuthenticatedRequest).authResident;
    const danos = Number(req.body?.danos || 0);
    if (!Number.isFinite(danos) || danos < 0) return res.status(400).json({ success: false, error: 'danos deve ser um numero maior ou igual a zero.' });

    const { data: morador } = await supabase.from('residents')
        .select('id, role, unit_role, room_id, data_saida').eq('id', String(req.body?.residentId || '')).maybeSingle();
    if (!morador || morador.role !== 'Morador' || morador.unit_role !== 'principal' || !morador.room_id) {
        return res.status(404).json({ success: false, error: 'Principal da unidade nao encontrado.' });
    }
    if (!morador.data_saida) return res.status(409).json({ success: false, error: 'O morador ainda nao avisou a saida.' });

    const { data: unidade } = await supabase.from('rooms').select('price_one').eq('id', morador.room_id).maybeSingle();
    const { data: entrada } = await supabase.from('invoices').select('id, status, items:invoice_items(tipo, valor, detalhes)')
        .eq('room_id', morador.room_id).eq('kind', 'entrada').eq('status', 'paga').order('reference_month', { ascending: false }).limit(1).maybeSingle();
    if (!entrada) return res.status(409).json({ success: false, error: 'Nao ha fatura de entrada paga para devolver a caucao.' });
    let caucao = 0;
    let chavesEDanos = 0;
    for (const item of (entrada as any).items || []) {
        if (item.tipo !== 'caucao') continue;
        if (item.detalhes?.finalidade === 'chaves_e_danos') chavesEDanos += Number(item.valor);
        else caucao += Number(item.valor);
    }

    // Periodo da saida ainda em aberto (a mensal do mes da saida, se nao foi paga)
    const mesDaSaida = primeiroDiaDoMes(String(morador.data_saida));
    const { data: mensal } = await supabase.from('invoices').select('total, status')
        .eq('room_id', morador.room_id).eq('kind', 'mensal').eq('reference_month', mesDaSaida).neq('status', 'cancelada').maybeSingle();
    const ultimoPeriodo = mensal && mensal.status !== 'paga' ? Number(mensal.total) : 0;

    const quitacao = calculaQuitacaoDeSaida({ caucao, chavesEDanos, ultimoPeriodo, danos });
    const calculo: FaturaCalculada = { competencia: mesDaSaida, vencimento: String(morador.data_saida), itens: quitacao.itens, total: quitacao.total };
    const gravada = await gravaFatura({ roomId: morador.room_id, residentId: morador.id, kind: 'saida', calculo, devolucao: quitacao.devolucao, criadaPor: admin?.id });
    if (gravada.duplicada) return res.status(409).json({ success: false, error: 'Ja existe fatura de saida para a unidade neste mes.' });
    if (gravada.error) return res.status(faltaMigracaoDeFaturas(gravada.error) ? 503 : 500).json({ success: false, error: gravada.error.message });
    await gravaAuditoria(admin?.auth_id, 'fatura_saida_criada', 'invoices', gravada.id!, { total: quitacao.total, devolucao: quitacao.devolucao });
    const emissao = req.body?.emitir === false ? null : await emitirFaturaNoAsaas(gravada.id!);
    return res.status(201).json({ success: true, invoiceId: gravada.id, total: quitacao.total, devolucao: quitacao.devolucao, emissao: emissao?.body || null });
});

// --- LISTAS DE REDE PARA O ROTEADOR (US-036) ---
// O roteador busca as listas por token e aplica no firewall. Regras:
//  - texto puro, um MAC por linha, comentarios com "#";
//  - a ultima linha e sempre "# fim". Lista sem "# fim" esta incompleta e o
//    roteador deve manter a anterior (falha segura);
//  - erro devolve status HTTP de erro e nenhum corpo de lista, nunca uma
//    lista vazia valida.
// Os estados abaixo ainda nao usam carencia nem visitas (P-2, P-4, P-9 e S-4
// pendentes): a funcao estadoDeRede e o unico lugar a mudar quando chegarem.

const NETWORK_SYNC_TOKEN = process.env.NETWORK_SYNC_TOKEN || '';
const LISTAS_DE_REDE = ['liberados', 'suspensos', 'bloqueados', 'visitantes'] as const;

function tokenDeRedeValido(req: express.Request): boolean {
    if (!NETWORK_SYNC_TOKEN) return false;
    const auth = String(req.headers.authorization || '');
    const enviado = auth.startsWith('Bearer ') ? auth.slice(7).trim() : String(req.headers['x-network-token'] || '').trim();
    const a = Buffer.from(enviado);
    const b = Buffer.from(NETWORK_SYNC_TOKEN);
    return a.length === b.length && timingSafeEqual(a, b);
}

async function montaListaDeRede(lista: ListaDeRede): Promise<string[]> {
    // Visitante entra so no dia da visita agendada. Sem as tabelas (migracao 06
    // nao aplicada), ninguem entra como visitante: lista vazia e valida e termina em "# fim".
    if (lista === 'visitantes') {
        const { data: visitas, error: visitasError } = await supabase
            .from('visits').select('visitor_id').eq('visit_date', hoje()).eq('status', 'agendada');
        if (visitasError) {
            if (visitasError.code === '42P01') return [];
            throw new Error(`visits: ${visitasError.message}`);
        }
        const ids = (visitas || []).map((v: any) => v.visitor_id);
        if (ids.length === 0) return [];
        const { data: aparelhos, error: aparelhosError } = await supabase
            .from('devices').select('mac_address').in('visitor_id', ids);
        if (aparelhosError) throw new Error(`devices: ${aparelhosError.message}`);
        const macs = new Set<string>();
        for (const a of aparelhos || []) { const mac = normalizaMac(a.mac_address); if (mac) macs.add(mac); }
        return Array.from(macs).sort();
    }

    const [devicesResult, residentsResult] = await Promise.all([
        supabase.from('devices').select('resident_id, mac_address, status').limit(5000),
        supabase.from('residents').select('id, role, habilitado, internet_active, mac_address, room_id').limit(5000)
    ]);
    if (devicesResult.error) throw new Error(`devices: ${devicesResult.error.message}`);
    if (residentsResult.error) throw new Error(`residents: ${residentsResult.error.message}`);

    // RF-21: unidade com a fatura de entrada em aberto nao navega ate o pagamento
    const entradaPendente = await unidadesComEntradaPendente();
    const moradores = new Map<string, any>((residentsResult.data || []).map((r: any) => [r.id, { ...r, internet_active: r.internet_active && !entradaPendente.has(r.room_id) }]));
    // O mesmo MAC pode aparecer em mais de uma fonte: vale o estado mais restritivo
    const peso: Record<string, number> = { liberados: 1, suspensos: 2, bloqueados: 3 };
    const estadoPorMac = new Map<string, ListaDeRede>();
    const registra = (mac: string | null, estado: ListaDeRede | null) => {
        if (!mac || !estado) return;
        const atual = estadoPorMac.get(mac);
        if (!atual || peso[estado] > peso[atual]) estadoPorMac.set(mac, estado);
    };

    for (const dispositivo of devicesResult.data || []) {
        registra(normalizaMac(dispositivo.mac_address), estadoDeRede(dispositivo, moradores.get(dispositivo.resident_id)));
    }
    // MAC principal gravado no cadastro do morador, enquanto o aparelho nao esta em devices
    for (const morador of moradores.values()) {
        if (morador.role !== 'Morador') continue;
        registra(normalizaMac(morador.mac_address), estadoDeRede({ status: 'Ativo' }, morador));
    }
    const macs = Array.from(estadoPorMac.entries()).filter(([, estado]) => estado === lista).map(([mac]) => mac);
    return macs.sort();
}

for (const nomeDaLista of LISTAS_DE_REDE) {
    app.get(`/api/network/${nomeDaLista}.txt`, limitePorIp('rede', 120, 60 * 1000), async (req, res) => {
        res.setHeader('Cache-Control', 'no-store');
        if (!NETWORK_SYNC_TOKEN) {
            return res.status(503).type('text/plain').send('Listas de rede indisponiveis.\n');
        }
        if (!tokenDeRedeValido(req)) {
            return res.status(401).type('text/plain').send('Nao autorizado.\n');
        }
        try {
            const macs = await montaListaDeRede(nomeDaLista);
            const linhas = [
                `# moronavila ${nomeDaLista} gerado=${new Date().toISOString()} total=${macs.length}`,
                ...macs,
                '# fim'
            ];
            return res.status(200).type('text/plain; charset=utf-8').send(linhas.join('\n') + '\n');
        } catch (err: any) {
            console.error(`Erro ao montar a lista de rede ${nomeDaLista}:`, err?.message);
            return res.status(500).type('text/plain').send('Erro ao montar a lista.\n');
        }
    });
}

// --- AUTOCADASTRO, TELEMETRIA E ALERTAS DE REDE (US-037, US-038, US-039, US-041, US-042) ---

const NETWORK_PORTAL_KEY = process.env.NETWORK_PORTAL_KEY || '';
const LIMITE_APARELHOS = 3;
const TIPOS_DE_APARELHO = ['Celular', 'Computador', 'Tablet', 'TV', 'Console', 'Outro'];

// O portal cativo do roteador monta o link /rede/cadastrar?mac=..&ts=..&sig=..
// com sig = HMAC-SHA256(NETWORK_PORTAL_KEY, "<mac>.<ts>") em hexadecimal e ts em segundos.
function assinaturaDoPortal(mac: string, ts: number): string {
    return createHmac('sha256', NETWORK_PORTAL_KEY).update(`${mac}.${ts}`).digest('hex');
}

function linkDoPortalValido(mac: string, ts: number, sig: unknown): boolean {
    if (!NETWORK_PORTAL_KEY || !Number.isFinite(ts) || typeof sig !== 'string') return false;
    const agora = Math.floor(Date.now() / 1000);
    if (ts > agora + 60 || agora - ts > 10 * 60) return false;
    return segredoIgual(sig.toLowerCase(), assinaturaDoPortal(mac, ts));
}

// Morador logado libera o aparelho que abriu o portal (US-037)
app.post('/api/network/autocadastro', limitePorIp('rede-autocadastro', 30, 15 * 60 * 1000), exigeLogin, async (req, res) => {
    if (!NETWORK_PORTAL_KEY) {
        return res.status(503).json({ success: false, error: 'Autocadastro de rede indisponivel.' });
    }
    const mac = normalizaMac(req.body?.mac);
    const ts = Number(req.body?.ts);
    if (!mac || !linkDoPortalValido(mac, ts, req.body?.sig)) {
        return res.status(400).json({ success: false, error: 'Link invalido ou vencido. Reconecte ao Wi-Fi e tente de novo.' });
    }

    const morador = (req as AuthenticatedRequest).authResident;
    if (!morador || morador.role !== 'Morador' || morador.status !== 'Ativo' || morador.habilitado === false) {
        return res.status(403).json({ success: false, error: 'Apenas moradores ativos liberam aparelhos.' });
    }
    if (morador.autocadastro_rede === false) {
        return res.status(403).json({ success: false, error: 'O autocadastro de aparelhos esta desligado para voce. Fale com a administracao.' });
    }

    const tipo = TIPOS_DE_APARELHO.includes(req.body?.deviceType) ? req.body.deviceType : 'Celular';

    const { data: existente } = await supabase.from('devices').select('id, resident_id').eq('mac_address', mac).maybeSingle();
    if (existente) {
        return res.status(409).json({
            success: false,
            error: existente.resident_id === morador.id ? 'Este aparelho ja esta cadastrado.' : 'Este aparelho ja pertence a outro cadastro.'
        });
    }
    const { count } = await supabase.from('devices').select('id', { count: 'exact', head: true }).eq('resident_id', morador.id);
    if ((count || 0) >= LIMITE_APARELHOS) {
        return res.status(409).json({ success: false, error: `Limite de ${LIMITE_APARELHOS} aparelhos atingido. Remova um para cadastrar outro.` });
    }

    const { data, error } = await supabase
        .from('devices')
        .insert({ resident_id: morador.id, mac_address: mac, device_type: tipo, status: 'Ativo', origem: 'autocadastro' })
        .select('id, mac_address, device_type, status')
        .single();
    if (error) {
        const faltaMigracao = /origem|autocadastro/.test(error.message);
        return res.status(faltaMigracao ? 503 : 500).json({
            success: false,
            error: faltaMigracao ? 'Migracao 20261202_04_rede_autocadastro ainda nao aplicada.' : error.message
        });
    }
    return res.status(201).json({ success: true, device: data });
});

// Telemetria do roteador a cada 5 minutos (US-041)
app.post('/api/network/telemetria', limitePorIp('rede-telemetria', 120, 60 * 1000), async (req, res) => {
    if (!NETWORK_SYNC_TOKEN) return res.status(503).json({ success: false, error: 'Telemetria indisponivel.' });
    if (!tokenDeRedeValido(req)) return res.status(401).json({ success: false, error: 'Nao autorizado.' });

    const aparelhos = Array.isArray(req.body?.aparelhos) ? req.body.aparelhos.slice(0, 2000) : null;
    if (!aparelhos) return res.status(400).json({ success: false, error: 'Campo aparelhos obrigatorio.' });

    const agora = new Date().toISOString();
    let atualizados = 0;
    let desconhecidos = 0;
    for (const item of aparelhos) {
        const mac = normalizaMac(item?.mac);
        if (!mac) continue;
        const bytes = Math.max(0, Math.trunc(Number(item?.bytes_mes) || 0));
        const ip = typeof item?.ip === 'string' ? item.ip.slice(0, 45) : null;
        const { data: aparelho, error } = await supabase
            .from('devices')
            .update({ ip_address: ip, bytes_mes: bytes, ultimo_contato: agora })
            .eq('mac_address', mac)
            .select('id')
            .maybeSingle();
        if (error) {
            console.error('Erro na telemetria de rede:', error.message);
            return res.status(500).json({ success: false, error: 'Falha ao gravar a telemetria.' });
        }
        if (!aparelho) { desconhecidos++; continue; }
        atualizados++;
        await supabase.from('network_sessions').insert({ device_id: aparelho.id, ip_address: ip, bytes_mes: bytes, recorded_at: agora });
    }
    return res.json({ success: true, atualizados, desconhecidos });
});

// Queda e retorno de link: e-mail ao administrador (US-042)
app.post('/api/network/alerta', limitePorIp('rede-alerta', 30, 60 * 1000), async (req, res) => {
    if (!NETWORK_SYNC_TOKEN) return res.status(503).json({ success: false, error: 'Alertas indisponiveis.' });
    if (!tokenDeRedeValido(req)) return res.status(401).json({ success: false, error: 'Nao autorizado.' });

    const tipo = req.body?.tipo === 'retorno' ? 'retorno' : req.body?.tipo === 'queda' ? 'queda' : null;
    const link = String(req.body?.link || '').replace(/[<>&"]/g, '').slice(0, 60);
    if (!tipo || !link) return res.status(400).json({ success: false, error: 'tipo (queda ou retorno) e link obrigatorios.' });

    // A tela do administrador mostra a situacao dos links; sem a tabela (migracao 13), so envia o e-mail
    const { error: linkError } = await supabase.from('network_links')
        .upsert({ name: link, status: tipo === 'queda' ? 'fora_do_ar' : 'no_ar', changed_at: new Date().toISOString() }, { onConflict: 'name' });
    if (linkError) console.warn('network_links:', linkError.message);

    const destino = process.env.NETWORK_ALERT_EMAIL || SENDER_EMAIL;
    const quando = new Date().toLocaleString('pt-BR', { timeZone: 'America/Sao_Paulo' });
    const resultado = await sendMailWithFallback({
        from: FROM_HEADER,
        to: destino,
        subject: tipo === 'queda' ? `Link ${link} fora do ar` : `Link ${link} voltou`,
        html: `<p>O link <strong>${link}</strong> ${tipo === 'queda' ? 'caiu' : 'voltou'} em ${quando}.</p>`
    });
    return res.status(resultado.sent ? 200 : 502).json({ success: resultado.sent, error: resultado.error });
});

// --- ADMINISTRACAO DA REDE PELO PAINEL (US-039, US-040, US-043) ---

// Bloqueia ou libera um aparelho, ou o morador inteiro. As listas do roteador refletem
// na proxima busca (a cada minuto). Tudo fica no audit_logs.
app.post('/api/network/bloqueio', limitePorIp('rede-bloqueio', 60, 15 * 60 * 1000), exigeLogin, exigeAdmin, async (req, res) => {
    const admin = (req as AuthenticatedRequest).authResident;
    const bloquear = req.body?.bloqueado === true;
    const motivo = String(req.body?.motivo || '').trim().slice(0, 300);
    if (bloquear && !motivo) return res.status(400).json({ success: false, error: 'Informe o motivo do bloqueio.' });

    if (req.body?.deviceId) {
        const { data, error } = await supabase.from('devices')
            .update({ status: bloquear ? 'Bloqueado' : 'Ativo', motivo_bloqueio: bloquear ? motivo : null })
            .eq('id', String(req.body.deviceId)).select('id').maybeSingle();
        if (error) return res.status(/motivo_bloqueio/.test(error.message) ? 503 : 500).json({ success: false, error: /motivo_bloqueio/.test(error.message) ? 'Migracao 20261202_13_rede_painel ainda nao aplicada.' : error.message });
        if (!data) return res.status(404).json({ success: false, error: 'Aparelho nao encontrado.' });
        await gravaAuditoria(admin?.auth_id, bloquear ? 'aparelho_bloqueado' : 'aparelho_liberado', 'devices', data.id, { motivo });
        return res.json({ success: true, efeitoEmAte: '1 minuto' });
    }
    if (req.body?.residentId) {
        const { data, error } = await supabase.from('residents')
            .update({ habilitado: !bloquear, motivo_bloqueio: bloquear ? motivo : null })
            .eq('id', String(req.body.residentId)).eq('role', 'Morador').select('id').maybeSingle();
        if (error) return res.status(500).json({ success: false, error: error.message });
        if (!data) return res.status(404).json({ success: false, error: 'Morador nao encontrado.' });
        await gravaAuditoria(admin?.auth_id, bloquear ? 'morador_bloqueado' : 'morador_liberado', 'residents', data.id, { motivo });
        return res.json({ success: true, efeitoEmAte: '1 minuto' });
    }
    return res.status(400).json({ success: false, error: 'Informe deviceId ou residentId.' });
});

// Suspende ou religa o acesso a internet do morador sem bloquear a conta
app.post('/api/network/suspensao', limitePorIp('rede-suspensao', 60, 15 * 60 * 1000), exigeLogin, exigeAdmin, async (req, res) => {
    const admin = (req as AuthenticatedRequest).authResident;
    const ativa = req.body?.internetAtiva === true;
    const { data, error } = await supabase.from('residents')
        .update({ internet_active: ativa }).eq('id', String(req.body?.residentId || '')).eq('role', 'Morador').select('id').maybeSingle();
    if (error) return res.status(500).json({ success: false, error: error.message });
    if (!data) return res.status(404).json({ success: false, error: 'Morador nao encontrado.' });
    await gravaAuditoria(admin?.auth_id, ativa ? 'internet_religada' : 'internet_suspensa', 'residents', data.id, {});
    return res.json({ success: true, efeitoEmAte: '1 minuto' });
});

// Chave de autocadastro de aparelhos por morador (US-039)
app.post('/api/network/autocadastro-chave', limitePorIp('rede-chave', 60, 15 * 60 * 1000), exigeLogin, exigeAdmin, async (req, res) => {
    const admin = (req as AuthenticatedRequest).authResident;
    const ativo = req.body?.ativo === true;
    const { data, error } = await supabase.from('residents')
        .update({ autocadastro_rede: ativo }).eq('id', String(req.body?.residentId || '')).eq('role', 'Morador').select('id').maybeSingle();
    if (error) return res.status(/autocadastro_rede/.test(error.message) ? 503 : 500).json({ success: false, error: /autocadastro_rede/.test(error.message) ? 'Migracao 20261202_04_rede_autocadastro ainda nao aplicada.' : error.message });
    if (!data) return res.status(404).json({ success: false, error: 'Morador nao encontrado.' });
    await gravaAuditoria(admin?.auth_id, ativo ? 'autocadastro_ligado' : 'autocadastro_desligado', 'residents', data.id, {});
    return res.json({ success: true, ativo });
});

// O portal /rede/cadastrar confere o link antes de pedir o login (so informa se vale)
app.get('/api/network/portal', limitePorIp('rede-portal', 60, 15 * 60 * 1000), (req, res) => {
    if (!NETWORK_PORTAL_KEY) return res.status(503).json({ success: false, error: 'Autocadastro de rede indisponivel.' });
    const mac = normalizaMac(req.query.mac);
    const ts = Number(req.query.ts);
    if (!mac || !linkDoPortalValido(mac, ts, req.query.sig)) {
        return res.status(400).json({ success: false, error: 'Link invalido ou vencido. Reconecte ao Wi-Fi e tente de novo.' });
    }
    return res.json({ success: true, mac, expiraEmSegundos: Math.max(0, 600 - (Math.floor(Date.now() / 1000) - ts)) });
});

// --- UNIDADES: CONVITE, SAIDA E TROCA DE PRINCIPAL (US-030, US-031, US-032) ---

const STATUS_SEM_VAGA = ['Inativo', 'Candidato', 'Pendente', 'Saiu'];

function hoje(): string {
    return new Date().toLocaleDateString('en-CA', { timeZone: 'America/Sao_Paulo' });
}

async function gravaAuditoria(userId: string | null | undefined, action: string, targetType: string, targetId: string | null, details: Record<string, unknown>) {
    const { error } = await supabase.from('audit_logs').insert({ user_id: userId || null, action, target_type: targetType, target_id: targetId, details });
    if (error) console.warn('audit_logs:', error.message);
}

// Principal convida o segundo morador por e-mail. O codigo vale 7 dias e so o hash fica no banco.
app.post('/api/units/:id/convites', limitePorIp('unidade-convite', 20, 15 * 60 * 1000), exigeLogin, async (req, res) => {
    const solicitante = (req as AuthenticatedRequest).authResident;
    const roomId = String(req.params.id || '');
    const email = String(req.body?.email || '').trim().toLowerCase();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
        return res.status(400).json({ success: false, error: 'E-mail do convidado invalido.' });
    }
    const ehAdmin = solicitante?.role === 'Administrador';
    if (!ehAdmin && !(solicitante?.room_id === roomId && solicitante?.unit_role === 'principal' && solicitante?.status === 'Ativo')) {
        return res.status(403).json({ success: false, error: 'Somente o morador principal convida o segundo morador.' });
    }

    const { data: ocupantes, error: ocupError } = await supabase
        .from('residents').select('id, status, role').eq('room_id', roomId);
    if (ocupError) return res.status(500).json({ success: false, error: ocupError.message });
    const ativos = (ocupantes || []).filter((r: any) => r.role !== 'Administrador' && !STATUS_SEM_VAGA.includes(r.status));
    if (ativos.length >= 2) {
        return res.status(409).json({ success: false, error: 'A unidade ja tem 2 moradores.' });
    }

    const codigo = randomBytes(24).toString('base64url');
    const hash = createHash('sha256').update(codigo).digest('hex');
    const expiraEm = new Date(Date.now() + 7 * 24 * 60 * 60 * 1000).toISOString();

    // Convite pendente vencido sai do caminho antes do indice unico
    await supabase.from('unit_invites').update({ status: 'cancelado' }).eq('room_id', roomId).eq('status', 'pendente').lt('expires_at', new Date().toISOString());
    const { error } = await supabase.from('unit_invites').insert({
        room_id: roomId, invited_by: solicitante.id, email, token_hash: hash, expires_at: expiraEm
    });
    if (error) {
        if (error.code === '23505') return res.status(409).json({ success: false, error: 'A unidade ja tem um convite pendente.' });
        const faltaMigracao = error.code === '42P01' || /unit_invites/.test(error.message);
        return res.status(faltaMigracao ? 503 : 500).json({
            success: false,
            error: faltaMigracao ? 'Migracao 20261202_05_unidades_entrada_saida_convites ainda nao aplicada.' : error.message
        });
    }

    const link = `${process.env.APP_BASE_URL || 'https://moronavila.com'}/#convite=${codigo}`;
    const envio = await sendMailWithFallback({
        from: FROM_HEADER,
        to: email,
        subject: 'Convite para morar na MoronaVila',
        html: `<p>${String(solicitante.name || 'Um morador').replace(/[<>&]/g, '')} convidou voce para dividir a unidade na MoronaVila.</p><p><a href="${link}">Aceitar o convite</a> (vale ate ${new Date(expiraEm).toLocaleDateString('pt-BR')}).</p>`
    });
    await gravaAuditoria(solicitante.auth_id, 'convite_segundo_morador', 'rooms', roomId, { email });
    return res.status(201).json({ success: true, expiresAt: expiraEm, emailSent: envio.sent });
});

// Convite pelo codigo do link (US-030). O hash do codigo e o unico que fica no banco.
function hashDoConvite(codigo: string): string {
    return createHash('sha256').update(codigo).digest('hex');
}

// A tela de cadastro mostra a unidade e o e-mail convidado antes de preencher
app.get('/api/convites/:codigo', limitePorIp('convite-consulta', 30, 15 * 60 * 1000), async (req, res) => {
    const { data: convite, error } = await supabase.from('unit_invites')
        .select('email, status, expires_at, rooms(name)').eq('token_hash', hashDoConvite(String(req.params.codigo || ''))).maybeSingle();
    if (error) return res.status(error.code === '42P01' ? 503 : 500).json({ success: false, error: 'Convites indisponiveis.' });
    if (!convite || convite.status !== 'pendente' || new Date(convite.expires_at).getTime() < Date.now()) {
        return res.status(404).json({ success: false, error: 'Convite invalido ou vencido.' });
    }
    return res.json({ success: true, email: convite.email, unidade: (convite as any).rooms?.name || null, expiraEm: convite.expires_at });
});

// Marca o convite como aceito quando o cadastro usa o mesmo e-mail convidado
async function aceitaConvite(codigo: string, email: string): Promise<{ ok: boolean; error?: string }> {
    const { data: convite, error } = await supabase.from('unit_invites')
        .select('id, email, status, expires_at').eq('token_hash', hashDoConvite(codigo)).maybeSingle();
    if (error) return { ok: false, error: 'Convites indisponiveis.' };
    if (!convite || convite.status !== 'pendente' || new Date(convite.expires_at).getTime() < Date.now()) {
        return { ok: false, error: 'Convite invalido ou vencido.' };
    }
    if (String(convite.email).trim().toLowerCase() !== email.trim().toLowerCase()) {
        return { ok: false, error: 'O cadastro precisa usar o e-mail que recebeu o convite.' };
    }
    const { error: gravaError } = await supabase.from('unit_invites')
        .update({ status: 'aceito', accepted_at: new Date().toISOString() }).eq('id', convite.id).eq('status', 'pendente');
    return gravaError ? { ok: false, error: gravaError.message } : { ok: true };
}

// Na aprovacao, o convidado entra na unidade como segundo morador. O banco recusa
// se a unidade ja tem 2 ativos ou nao tem principal.
async function vinculaConviteAceito(residentId: string, email: string): Promise<{ ok: boolean; roomId?: string; error?: string }> {
    const { data: convite } = await supabase.from('unit_invites')
        .select('room_id').eq('status', 'aceito').ilike('email', email.trim()).order('accepted_at', { ascending: false }).limit(1).maybeSingle();
    if (!convite) return { ok: false, error: 'Sem convite aceito para este e-mail.' };
    const { error } = await supabase.from('residents').update({ room_id: convite.room_id, unit_role: 'segundo' }).eq('id', residentId);
    if (error) return { ok: false, error: error.message };
    await gravaAuditoria(null, 'segundo_morador_vinculado', 'residents', residentId, { room_id: convite.room_id });
    return { ok: true, roomId: convite.room_id };
}

// Troca de principal: o segundo assume sem janela com 2 principais (US-031).
// Chamada depois que o principal que saiu deixou de ocupar vaga.
async function promoveSegundoAPrincipal(roomId: string): Promise<string | null> {
    const { data: segundo } = await supabase
        .from('residents').select('id, status')
        .eq('room_id', roomId).eq('unit_role', 'segundo').maybeSingle();
    if (!segundo || STATUS_SEM_VAGA.includes(segundo.status)) return null;
    const { error } = await supabase.from('residents').update({ unit_role: 'principal' }).eq('id', segundo.id);
    if (error) throw new Error(error.message);
    // O cliente de cobranca passa a ser o novo principal; faturas ainda em rascunho mudam de titular
    const sync = await sincronizaClienteAsaas(segundo.id).catch((e) => ({ status: 502, body: { error: e?.message } as Record<string, unknown> }));
    await supabase.from('invoices').update({ resident_id: segundo.id }).eq('room_id', roomId).eq('status', 'rascunho');
    await gravaAuditoria(null, 'troca_de_principal', 'rooms', roomId, {
        novo_principal: segundo.id,
        cliente_asaas: (sync.body as any)?.customerId || null,
        cliente_asaas_erro: (sync.body as any)?.error || null
    });
    return segundo.id;
}

// Aviso de saida: no minimo 30 dias de antecedencia (US-032)
app.post('/api/residents/:id/saida', limitePorIp('saida', 20, 15 * 60 * 1000), exigeLogin, async (req, res) => {
    const solicitante = (req as AuthenticatedRequest).authResident;
    const alvoId = String(req.params.id || '');
    const ehAdmin = solicitante?.role === 'Administrador';
    if (!ehAdmin && solicitante?.id !== alvoId) {
        return res.status(403).json({ success: false, error: 'Voce so avisa a propria saida.' });
    }
    const dataSaida = String(req.body?.dataSaida || '');
    if (!/^\d{4}-\d{2}-\d{2}$/.test(dataSaida) || Number.isNaN(Date.parse(dataSaida))) {
        return res.status(400).json({ success: false, error: 'dataSaida deve ser AAAA-MM-DD.' });
    }
    const aviso = hoje();
    if (dataSaida < somaDias(aviso, 30)) {
        return res.status(400).json({ success: false, error: 'A saida exige aviso de pelo menos 30 dias.' });
    }
    const { data, error } = await supabase
        .from('residents').update({ data_aviso_saida: aviso, data_saida: dataSaida })
        .eq('id', alvoId).eq('role', 'Morador').select('id').maybeSingle();
    if (error) {
        const faltaMigracao = /data_saida|data_aviso_saida/.test(error.message);
        return res.status(faltaMigracao ? 503 : 500).json({ success: false, error: faltaMigracao ? 'Migracao 20261202_05 ainda nao aplicada.' : error.message });
    }
    if (!data) return res.status(404).json({ success: false, error: 'Morador nao encontrado.' });
    await gravaAuditoria(solicitante.auth_id, 'aviso_saida', 'residents', alvoId, { dataSaida, aviso });
    return res.json({ success: true, dataAviso: aviso, dataSaida });
});

// Rotina diaria: processa saidas vencidas
async function processaSaidasVencidas(): Promise<{ processados: number; promovidos: number }> {
    const { data: saindo, error } = await supabase
        .from('residents').select('id, room_id, unit_role')
        .eq('role', 'Morador').not('data_saida', 'is', null).lte('data_saida', hoje())
        .not('status', 'in', '("Saiu","Inativo")');
    if (error) throw new Error(error.message);
    let promovidos = 0;
    for (const r of saindo || []) {
        const { error: saiError } = await supabase.from('residents')
            .update({ status: 'Saiu', habilitado: false, internet_active: false, motivo_bloqueio: 'Saida da unidade.' }).eq('id', r.id);
        if (saiError) { console.error('Saida nao processada:', r.id, saiError.message); continue; }
        await removeBiometria(r.id);
        if (r.unit_role === 'principal' && r.room_id && await promoveSegundoAPrincipal(r.room_id)) promovidos++;
        await gravaAuditoria(null, 'saida_processada', 'residents', r.id, { room_id: r.room_id });
    }
    return { processados: (saindo || []).length, promovidos };
}

app.post('/api/units/processar-saidas', limitePorIp('processar-saidas', 10, 15 * 60 * 1000), exigeLogin, exigeAdmin, async (_req, res) => {
    try {
        return res.json({ success: true, ...(await processaSaidasVencidas()) });
    } catch (err: any) {
        const faltaMigracao = /data_saida/.test(err?.message || '');
        return res.status(faltaMigracao ? 503 : 500).json({ success: false, error: err?.message });
    }
});

// --- VISITANTES E VISITAS (US-044, US-045, US-046, US-049) ---

function ehPrincipalDaUnidade(morador: any, roomId: string): boolean {
    return morador?.role === 'Administrador'
        || (morador?.room_id === roomId && morador?.unit_role === 'principal' && morador?.status === 'Ativo');
}

function respondeErroDeBanco(res: express.Response, error: { code?: string; message: string }, tabela: string) {
    if (error.code === '23514') return res.status(409).json({ success: false, error: error.message });
    if (error.code === '23505') return res.status(409).json({ success: false, error: 'Ja existe um registro para este dia.' });
    const faltaMigracao = error.code === '42P01' || new RegExp(tabela).test(error.message);
    return res.status(faltaMigracao ? 503 : 500).json({
        success: false,
        error: faltaMigracao ? 'Migracao 20261202_06_visitantes_visitas ainda nao aplicada.' : error.message
    });
}

// Principal cadastra o visitante da unidade (maximo 2 ativos, imposto pelo banco)
app.post('/api/units/:id/visitantes', limitePorIp('visitante', 30, 15 * 60 * 1000), exigeLogin, async (req, res) => {
    const solicitante = (req as AuthenticatedRequest).authResident;
    const roomId = String(req.params.id || '');
    if (!ehPrincipalDaUnidade(solicitante, roomId)) {
        return res.status(403).json({ success: false, error: 'Somente o morador principal cadastra visitantes.' });
    }
    const name = String(req.body?.name || '').trim().slice(0, 120);
    const document = String(req.body?.document || '').trim().slice(0, 40);
    const phone = String(req.body?.phone || '').replace(/\D/g, '').slice(0, 15) || null;
    if (!name || !document) {
        return res.status(400).json({ success: false, error: 'Nome e documento do visitante sao obrigatorios.' });
    }
    const { data, error } = await supabase
        .from('visitors')
        .insert({ room_id: roomId, registered_by: solicitante.id, name, document, phone })
        .select('id, name, status')
        .single();
    if (error) return respondeErroDeBanco(res, error, 'visitors');
    await gravaAuditoria(solicitante.auth_id, 'visitante_cadastrado', 'visitors', data.id, { room_id: roomId });
    return res.status(201).json({ success: true, visitor: data });
});

// Foto do visitante: o principal envia, com o consentimento de quem aparece na imagem (US-045)
app.post('/api/units/:id/visitantes/:visitorId/foto', limitePorIp('visitante-foto', 20, 15 * 60 * 1000), exigeLogin, async (req, res) => {
    const solicitante = (req as AuthenticatedRequest).authResident;
    const roomId = String(req.params.id || '');
    if (!ehPrincipalDaUnidade(solicitante, roomId)) {
        return res.status(403).json({ success: false, error: 'Somente o morador principal envia a foto do visitante.' });
    }
    const foto = decodificaFoto(req.body?.imagem);
    if (!foto) return res.status(400).json({ success: false, error: 'Envie uma foto jpeg ou png de ate 3 MB.' });
    if (req.body?.consentimento !== true) {
        return res.status(400).json({ success: false, error: 'E preciso confirmar o consentimento do visitante para o reconhecimento facial.' });
    }
    const { data: visitante, error: leituraError } = await supabase.from('visitors')
        .select('id, photo_path').eq('id', String(req.params.visitorId || '')).eq('room_id', roomId).eq('status', 'ativo').maybeSingle();
    if (leituraError) return respondeErroDeBanco(res, leituraError, 'visitors');
    if (!visitante) return res.status(404).json({ success: false, error: 'Visitante nao encontrado nesta unidade.' });

    const caminho = `visitantes/${visitante.id}/${Date.now()}.${foto.extensao}`;
    const { error: uploadError } = await supabase.storage.from(BUCKET_BIOMETRIA).upload(caminho, foto.buffer, { contentType: foto.tipo });
    if (uploadError) return res.status(500).json({ success: false, error: uploadError.message });
    const { error } = await supabase.from('visitors').update({ photo_path: caminho }).eq('id', visitante.id);
    if (error) {
        await supabase.storage.from(BUCKET_BIOMETRIA).remove([caminho]);
        return respondeErroDeBanco(res, error, 'visitors');
    }
    if (visitante.photo_path) await supabase.storage.from(BUCKET_BIOMETRIA).remove([visitante.photo_path]);
    await gravaAuditoria(solicitante.auth_id, 'visitante_foto_enviada', 'visitors', visitante.id, { room_id: roomId });
    return res.status(201).json({ success: true });
});

// Aparelho do visitante (US-048): o MAC de um morador nunca vira aparelho de visitante,
// na rota e no banco (trigger mv_devices_visitante_nao_morador).
app.post('/api/units/:id/visitantes/:visitorId/aparelhos', limitePorIp('visitante-aparelho', 30, 15 * 60 * 1000), exigeLogin, async (req, res) => {
    const solicitante = (req as AuthenticatedRequest).authResident;
    const roomId = String(req.params.id || '');
    if (!ehPrincipalDaUnidade(solicitante, roomId)) {
        return res.status(403).json({ success: false, error: 'Somente o morador principal cadastra aparelhos de visitantes.' });
    }
    const mac = normalizaMac(req.body?.mac);
    if (!mac) return res.status(400).json({ success: false, error: 'MAC invalido.' });
    const tipo = TIPOS_DE_APARELHO.includes(req.body?.deviceType) ? req.body.deviceType : 'Celular';

    const { data: visitante, error: leituraError } = await supabase.from('visitors')
        .select('id').eq('id', String(req.params.visitorId || '')).eq('room_id', roomId).eq('status', 'ativo').maybeSingle();
    if (leituraError) return respondeErroDeBanco(res, leituraError, 'visitors');
    if (!visitante) return res.status(404).json({ success: false, error: 'Visitante nao encontrado nesta unidade.' });

    const { data: moradores } = await supabase.from('residents').select('mac_address, mac_address_pc').eq('role', 'Morador').limit(5000);
    const ehDeMorador = (moradores || []).some((m: any) => normalizaMac(m.mac_address) === mac || normalizaMac(m.mac_address_pc) === mac);
    const { data: existente } = await supabase.from('devices').select('id, resident_id').eq('mac_address', mac).maybeSingle();
    if (ehDeMorador || existente?.resident_id) {
        return res.status(409).json({ success: false, error: 'Este aparelho pertence a um morador e nao pode ser de visitante.' });
    }
    if (existente) return res.status(409).json({ success: false, error: 'Este aparelho ja esta cadastrado.' });

    const { data, error } = await supabase.from('devices')
        .insert({ visitor_id: visitante.id, mac_address: mac, device_type: tipo, status: 'Ativo', origem: 'visitante' })
        .select('id, mac_address, device_type').single();
    if (error) return respondeErroDeBanco(res, error, 'devices|visitor_id|origem');
    await gravaAuditoria(solicitante.auth_id, 'aparelho_visitante_cadastrado', 'devices', data.id, { room_id: roomId });
    return res.status(201).json({ success: true, device: data });
});

// Agenda a visita de um dia (1 visitante por dia, 2 dias por semana, impostos pelo banco)
app.post('/api/units/:id/visitas', limitePorIp('visita', 30, 15 * 60 * 1000), exigeLogin, async (req, res) => {
    const solicitante = (req as AuthenticatedRequest).authResident;
    const roomId = String(req.params.id || '');
    if (!ehPrincipalDaUnidade(solicitante, roomId)) {
        return res.status(403).json({ success: false, error: 'Somente o morador principal agenda visitas.' });
    }
    const visitorId = String(req.body?.visitorId || '');
    const dia = String(req.body?.date || '');
    if (!visitorId || !/^\d{4}-\d{2}-\d{2}$/.test(dia) || Number.isNaN(Date.parse(dia))) {
        return res.status(400).json({ success: false, error: 'visitorId e date (AAAA-MM-DD) sao obrigatorios.' });
    }
    if (dia < hoje()) {
        return res.status(400).json({ success: false, error: 'A visita nao pode ser no passado.' });
    }
    const { data, error } = await supabase
        .from('visits')
        .insert({ visitor_id: visitorId, room_id: roomId, visit_date: dia, created_by: solicitante.id })
        .select('id, visit_date, status')
        .single();
    if (error) return respondeErroDeBanco(res, error, 'visits');
    await gravaAuditoria(solicitante.auth_id, 'visita_agendada', 'visits', data.id, { room_id: roomId, dia });
    return res.status(201).json({ success: true, visit: data });
});

app.delete('/api/units/:id/visitas/:visitId', limitePorIp('visita', 30, 15 * 60 * 1000), exigeLogin, async (req, res) => {
    const solicitante = (req as AuthenticatedRequest).authResident;
    const roomId = String(req.params.id || '');
    if (!ehPrincipalDaUnidade(solicitante, roomId)) {
        return res.status(403).json({ success: false, error: 'Somente o morador principal cancela visitas.' });
    }
    const { data, error } = await supabase
        .from('visits').update({ status: 'cancelada' })
        .eq('id', String(req.params.visitId || '')).eq('room_id', roomId).eq('status', 'agendada')
        .select('id').maybeSingle();
    if (error) return respondeErroDeBanco(res, error, 'visits');
    if (!data) return res.status(404).json({ success: false, error: 'Visita agendada nao encontrada.' });
    return res.json({ success: true });
});

// --- BIOMETRIA E ROTAS DO AGENTE DE SEGURANCA (US-050, US-051, US-052, US-055) ---

const SECURITY_AGENT_TOKEN = process.env.SECURITY_AGENT_TOKEN || '';
const BUCKET_BIOMETRIA = 'biometria';

function tokenDoAgenteValido(req: express.Request, esperado: string): boolean {
    const auth = String(req.headers.authorization || '');
    const enviado = auth.startsWith('Bearer ') ? auth.slice(7).trim() : String(req.headers['x-agent-token'] || '').trim();
    return segredoIgual(enviado, esperado);
}

const exigeAgenteDeSeguranca: express.RequestHandler = (req, res, next) => {
    if (!SECURITY_AGENT_TOKEN) return res.status(503).json({ success: false, error: 'Agente de seguranca nao configurado.' });
    if (!tokenDoAgenteValido(req, SECURITY_AGENT_TOKEN)) return res.status(401).json({ success: false, error: 'Nao autorizado.' });
    next();
};

// Foto do rosto: data URL jpeg ou png, ate 3 MB, gravada no bucket privado
function decodificaFoto(valor: unknown): { buffer: Buffer; tipo: string; extensao: string } | null {
    const m = /^data:(image\/(jpeg|png));base64,([A-Za-z0-9+/=]+)$/.exec(String(valor || ''));
    if (!m) return null;
    const buffer = Buffer.from(m[3], 'base64');
    if (buffer.length < 2000 || buffer.length > 3 * 1024 * 1024) return null;
    return { buffer, tipo: m[1], extensao: m[2] === 'png' ? 'png' : 'jpg' };
}

// O proprio morador envia a foto; a administracao aprova depois (status pendente)
app.post('/api/biometria/foto', limitePorIp('biometria-foto', 10, 15 * 60 * 1000), exigeLogin, async (req, res) => {
    const morador = (req as AuthenticatedRequest).authResident;
    if (!morador || morador.role !== 'Morador') {
        return res.status(403).json({ success: false, error: 'Somente moradores enviam foto de biometria.' });
    }
    const foto = decodificaFoto(req.body?.imagem);
    if (!foto) {
        return res.status(400).json({ success: false, error: 'Envie uma foto jpeg ou png de ate 3 MB.' });
    }
    if (req.body?.consentimento !== true) {
        return res.status(400).json({ success: false, error: 'E preciso consentir o uso da imagem para o reconhecimento facial.' });
    }

    const caminho = `moradores/${morador.id}/${Date.now()}.${foto.extensao}`;
    const { error: uploadError } = await supabase.storage.from(BUCKET_BIOMETRIA).upload(caminho, foto.buffer, { contentType: foto.tipo, upsert: false });
    if (uploadError) {
        return res.status(uploadError.message.includes('not found') ? 503 : 500).json({
            success: false,
            error: uploadError.message.includes('not found') ? 'Bucket biometria ainda nao criado (migracao 20261202_07).' : uploadError.message
        });
    }
    const anterior = morador.biometria_foto_path as string | null | undefined;
    const { error } = await supabase.from('residents')
        .update({ biometria_foto_path: caminho, biometria_status: 'pendente', biometria_atualizada_em: new Date().toISOString() })
        .eq('id', morador.id);
    if (error) {
        await supabase.storage.from(BUCKET_BIOMETRIA).remove([caminho]);
        const faltaMigracao = /biometria_/.test(error.message);
        return res.status(faltaMigracao ? 503 : 500).json({ success: false, error: faltaMigracao ? 'Migracao 20261202_07_biometria ainda nao aplicada.' : error.message });
    }
    if (anterior) await supabase.storage.from(BUCKET_BIOMETRIA).remove([anterior]);
    await gravaAuditoria(morador.auth_id, 'biometria_foto_enviada', 'residents', morador.id, {});
    return res.status(201).json({ success: true, status: 'pendente' });
});

// Administrador aprova ou reprova a foto enviada
app.post('/api/biometria/:residentId/revisao', limitePorIp('biometria-revisao', 60, 15 * 60 * 1000), exigeLogin, exigeAdmin, async (req, res) => {
    const decisao = req.body?.aprovada === true ? 'aprovada' : req.body?.aprovada === false ? 'reprovada' : null;
    if (!decisao) return res.status(400).json({ success: false, error: 'Informe aprovada: true ou false.' });
    const { data, error } = await supabase.from('residents')
        .update({ biometria_status: decisao }).eq('id', req.params.residentId).not('biometria_foto_path', 'is', null)
        .select('id').maybeSingle();
    if (error) return res.status(500).json({ success: false, error: error.message });
    if (!data) return res.status(404).json({ success: false, error: 'Morador sem foto enviada.' });
    await gravaAuditoria((req as AuthenticatedRequest).authResident?.auth_id, `biometria_${decisao}`, 'residents', data.id, {});
    return res.json({ success: true, status: decisao });
});

// Quem pode entrar: moradores ativos com foto aprovada e visitantes com visita hoje
app.get('/api/seguranca/pessoas.json', limitePorIp('seguranca-pessoas', 60, 60 * 1000), exigeAgenteDeSeguranca, async (_req, res) => {
    res.setHeader('Cache-Control', 'no-store');
    const { data: moradores, error } = await supabase.from('residents')
        .select('id, name, room_id, unit_role, biometria_atualizada_em')
        .eq('role', 'Morador').eq('status', 'Ativo').eq('habilitado', true).eq('biometria_status', 'aprovada')
        .not('biometria_foto_path', 'is', null).limit(2000);
    if (error) return res.status(500).json({ success: false, error: error.message });

    // RF-21: a biometria so ativa quando a fatura de entrada da unidade esta paga
    const entradaPendente = await unidadesComEntradaPendente();
    const pessoas: Array<Record<string, unknown>> = (moradores || []).filter((m: any) => !entradaPendente.has(m.room_id)).map((m: any) => ({
        id: m.id, tipo: 'morador', nome: m.name, unidade: m.room_id, papel: m.unit_role,
        atualizadoEm: m.biometria_atualizada_em, foto: `/api/seguranca/fotos/${m.id}`
    }));

    const { data: visitas, error: visitasError } = await supabase.from('visits')
        .select('visitor_id').eq('visit_date', hoje()).eq('status', 'agendada');
    if (visitasError && visitasError.code !== '42P01') return res.status(500).json({ success: false, error: visitasError.message });
    const ids = (visitas || []).map((v: any) => v.visitor_id);
    if (ids.length > 0) {
        const { data: visitantes } = await supabase.from('visitors')
            .select('id, name, room_id, photo_path').in('id', ids).eq('status', 'ativo').not('photo_path', 'is', null);
        for (const v of visitantes || []) {
            pessoas.push({ id: v.id, tipo: 'visitante', nome: v.name, unidade: v.room_id, foto: `/api/seguranca/fotos/${v.id}` });
        }
    }
    return res.json({ success: true, geradoEm: new Date().toISOString(), total: pessoas.length, pessoas });
});

// Imagem de uma pessoa, so para o agente. O id do morador ou do visitante basta: nao ha colisao entre uuids.
app.get('/api/seguranca/fotos/:id', limitePorIp('seguranca-fotos', 300, 60 * 1000), exigeAgenteDeSeguranca, async (req, res) => {
    const id = String(req.params.id || '');
    const { data: morador } = await supabase.from('residents').select('biometria_foto_path, biometria_status, status, room_id').eq('id', id).maybeSingle();
    let caminho: string | null = null;
    if (morador && morador.biometria_status === 'aprovada' && morador.status === 'Ativo' && !(await unidadesComEntradaPendente()).has(morador.room_id)) caminho = morador.biometria_foto_path;
    if (!caminho) {
        const { data: visitante } = await supabase.from('visitors').select('photo_path, status').eq('id', id).maybeSingle();
        if (visitante && visitante.status === 'ativo') caminho = visitante.photo_path;
    }
    if (!caminho) return res.status(404).json({ success: false, error: 'Foto nao encontrada.' });
    const { data: arquivo, error } = await supabase.storage.from(BUCKET_BIOMETRIA).download(caminho);
    if (error || !arquivo) return res.status(404).json({ success: false, error: 'Foto nao encontrada.' });
    res.setHeader('Cache-Control', 'no-store');
    res.type(arquivo.type || 'image/jpeg').send(Buffer.from(await arquivo.arrayBuffer()));
});

// US-055: na saida, a foto some do armazenamento e a pessoa sai da lista do agente
async function removeBiometria(residentId: string) {
    const { data } = await supabase.from('residents').select('biometria_foto_path').eq('id', residentId).maybeSingle();
    if (data?.biometria_foto_path) await supabase.storage.from(BUCKET_BIOMETRIA).remove([data.biometria_foto_path]);
    await supabase.from('residents').update({ biometria_foto_path: null, biometria_status: 'ausente' }).eq('id', residentId);
    // O agente confirma (ack) quando tirar a pessoa do reconhecimento. Sem a tabela (migracao 14), so avisa.
    const { error } = await supabase.from('security_commands').insert({ kind: 'remover_pessoa', person_type: 'morador', person_id: residentId });
    if (error) console.warn('Comando de remocao nao registrado:', error.message);
}

// --- ACESSOS, PRESENCA E OCORRENCIAS (US-054, US-056, US-058, US-059, US-062) ---

const BUCKET_EVIDENCIAS = 'evidencias';

function erroDeMigracao(res: express.Response, error: { code?: string; message: string }, termo: RegExp, migracao: string) {
    const falta = error.code === '42P01' || termo.test(error.message);
    return res.status(falta ? 503 : 500).json({ success: false, error: falta ? `Migracao ${migracao} ainda nao aplicada.` : error.message });
}

// --- AGENTE LOCAL: COMANDOS, ALERTAS E OCORRENCIA A PARTIR DE EVENTO (US-053, US-055, US-057, US-059) ---

// Guarda a imagem do evento no bucket privado de evidencias. O agente manda data URL.
async function guardaImagemDoEvento(valor: unknown, prefixo: string): Promise<{ path: string; foto: NonNullable<ReturnType<typeof decodificaFoto>> } | null> {
    const foto = decodificaFoto(valor);
    if (!foto) return null;
    const path = `${prefixo}/${Date.now()}-${randomBytes(4).toString('hex')}.${foto.extensao}`;
    const { error } = await supabase.storage.from(BUCKET_EVIDENCIAS).upload(path, foto.buffer, { contentType: foto.tipo });
    if (error) { console.warn('Imagem do evento nao guardada:', error.message); return null; }
    return { path, foto };
}

// US-057: pessoa nao identificada gera e-mail ao administrador, com a imagem anexa.
// No maximo um alerta a cada 2 minutos por local, para uma pessoa parada na porta nao lotar a caixa.
const ultimoAlertaPorLocal = new Map<string, number>();
async function alertaDePessoaNaoIdentificada(local: string, quando: Date, imagem: { buffer: Buffer; tipo: string; extensao: string } | null): Promise<{ enviado: boolean; motivo?: string }> {
    const agora = Date.now();
    if (agora - (ultimoAlertaPorLocal.get(local) || 0) < 2 * 60 * 1000) return { enviado: false, motivo: 'alerta recente para o mesmo local' };
    ultimoAlertaPorLocal.set(local, agora);
    const destino = process.env.SECURITY_ALERT_EMAIL || process.env.NETWORK_ALERT_EMAIL || SENDER_EMAIL;
    const horario = quando.toLocaleString('pt-BR', { timeZone: 'America/Sao_Paulo' });
    const resultado = await sendMailWithFallback({
        from: FROM_HEADER,
        to: destino,
        subject: `Pessoa nao identificada: ${local}`,
        html: `<p>Uma pessoa nao identificada foi vista em <strong>${escapeHtml(local)}</strong> em ${horario}.</p>${imagem ? '<p>A imagem segue em anexo.</p>' : '<p>O agente nao enviou imagem.</p>'}`,
        attachments: imagem ? [{ filename: `evento.${imagem.extensao}`, content: imagem.buffer, contentType: imagem.tipo }] : []
    });
    return { enviado: resultado.sent, motivo: resultado.error };
}

// O agente busca o que precisa fazer (remover uma pessoa do reconhecimento) e confirma depois
app.get('/api/seguranca/comandos', limitePorIp('seguranca-comandos', 120, 60 * 1000), exigeAgenteDeSeguranca, async (_req, res) => {
    res.setHeader('Cache-Control', 'no-store');
    const { data, error } = await supabase.from('security_commands')
        .select('id, kind, person_type, person_id, created_at').eq('status', 'pendente').order('created_at', { ascending: true }).limit(200);
    if (error) return erroDeMigracao(res, error, /security_commands/, '20261202_14_seguranca_agente');
    return res.json({ success: true, comandos: data || [] });
});

app.post('/api/seguranca/comandos/:id/ack', limitePorIp('seguranca-ack', 300, 60 * 1000), exigeAgenteDeSeguranca, async (req, res) => {
    const { data, error } = await supabase.from('security_commands')
        .update({ status: 'concluido', done_at: new Date().toISOString() })
        .eq('id', String(req.params.id || '')).eq('status', 'pendente').select('id').maybeSingle();
    if (error) return erroDeMigracao(res, error, /security_commands/, '20261202_14_seguranca_agente');
    // Confirmar de novo um comando ja concluido e inofensivo
    return res.json({ success: true, atualizado: !!data });
});

// Imagem de um evento do agente (entrada ou presenca), so para o administrador, com registro de quem viu
app.get('/api/seguranca/eventos/:tipo/:id/url', limitePorIp('evento-url', 120, 15 * 60 * 1000), exigeLogin, exigeAdmin, async (req, res) => {
    const tabela = req.params.tipo === 'presenca' ? 'presence_events' : req.params.tipo === 'acesso' ? 'access_events' : null;
    if (!tabela) return res.status(400).json({ success: false, error: 'tipo deve ser acesso ou presenca.' });
    const { data: evento } = await supabase.from(tabela).select('id, snapshot_path').eq('id', String(req.params.id || '')).maybeSingle();
    if (!evento?.snapshot_path) return res.status(404).json({ success: false, error: 'Evento sem imagem.' });
    const { data, error } = await supabase.storage.from(BUCKET_EVIDENCIAS).createSignedUrl(evento.snapshot_path, 60);
    if (error || !data) return res.status(500).json({ success: false, error: error?.message || 'Falha ao assinar a URL.' });
    await gravaAuditoria((req as AuthenticatedRequest).authResident?.auth_id, 'imagem_de_evento_visualizada', tabela, evento.id, {});
    return res.json({ success: true, url: data.signedUrl, expiraEmSegundos: 60 });
});

// O administrador revisa a foto de biometria: URL assinada de 60 s e registro de quem viu (US-050, US-062)
app.get('/api/biometria/:residentId/url', limitePorIp('biometria-url', 120, 15 * 60 * 1000), exigeLogin, exigeAdmin, async (req, res) => {
    const { data: morador } = await supabase.from('residents').select('id, biometria_foto_path').eq('id', String(req.params.residentId || '')).maybeSingle();
    if (!morador?.biometria_foto_path) return res.status(404).json({ success: false, error: 'Morador sem foto enviada.' });
    const { data, error } = await supabase.storage.from(BUCKET_BIOMETRIA).createSignedUrl(morador.biometria_foto_path, 60);
    if (error || !data) return res.status(500).json({ success: false, error: error?.message || 'Falha ao assinar a URL.' });
    await gravaAuditoria((req as AuthenticatedRequest).authResident?.auth_id, 'biometria_foto_visualizada', 'residents', morador.id, {});
    return res.json({ success: true, url: data.signedUrl, expiraEmSegundos: 60 });
});

// O agente envia cada entrada ou saida; event_id repetido nao duplica
app.post('/api/seguranca/acessos', limitePorIp('seguranca-acessos', 300, 60 * 1000), exigeAgenteDeSeguranca, async (req, res) => {
    const b = req.body || {};
    const direcao = b.direcao === 'saida' ? 'saida' : b.direcao === 'entrada' ? 'entrada' : null;
    const quando = new Date(b.ocorridoEm);
    if (!direcao || !String(b.porta || '').trim() || Number.isNaN(quando.getTime())) {
        return res.status(400).json({ success: false, error: 'direcao, porta e ocorridoEm sao obrigatorios.' });
    }
    const identificado = b.identificado !== false;
    const imagem = b.imagem ? await guardaImagemDoEvento(b.imagem, 'eventos/acessos') : null;
    const { data: gravado, error } = await supabase.from('access_events').upsert({
        event_id: b.eventId ? String(b.eventId).slice(0, 120) : null,
        resident_id: b.tipo === 'morador' ? b.pessoaId : null,
        visitor_id: b.tipo === 'visitante' ? b.pessoaId : null,
        door: String(b.porta).slice(0, 60),
        direction: direcao,
        method: ['rosto', 'tag', 'manual'].includes(b.metodo) ? b.metodo : 'rosto',
        identified: identificado,
        snapshot_path: imagem?.path || null,
        occurred_at: quando.toISOString()
    }, { onConflict: 'event_id', ignoreDuplicates: true }).select('id');
    if (error) return erroDeMigracao(res, error, /access_events/, '20261202_08_cameras_ocorrencias');
    // Evento repetido (ignoreDuplicates) volta sem linha e nao dispara alerta de novo
    if (!identificado && (gravado || []).length > 0) {
        alertaDePessoaNaoIdentificada('porta ' + String(b.porta).slice(0, 60), quando, imagem?.foto || null).catch((e) => console.warn('Alerta nao enviado:', e?.message));
    }
    return res.status(201).json({ success: true });
});

// Presenca por area (a area e criada na primeira vez que aparece)
app.post('/api/seguranca/presenca', limitePorIp('seguranca-presenca', 600, 60 * 1000), exigeAgenteDeSeguranca, async (req, res) => {
    const b = req.body || {};
    const nomeDaArea = String(b.area || '').trim().slice(0, 60);
    const quando = new Date(b.ocorridoEm);
    if (!nomeDaArea || Number.isNaN(quando.getTime())) {
        return res.status(400).json({ success: false, error: 'area e ocorridoEm sao obrigatorios.' });
    }
    const { data: area, error: areaError } = await supabase.from('security_areas')
        .upsert({ name: nomeDaArea, camera_ref: b.camera ? String(b.camera).slice(0, 60) : null }, { onConflict: 'name' })
        .select('id').single();
    if (areaError) return erroDeMigracao(res, areaError, /security_areas/, '20261202_08_cameras_ocorrencias');
    const identificado = b.identificado !== false && !!b.pessoaId;
    const imagem = b.imagem ? await guardaImagemDoEvento(b.imagem, 'eventos/presenca') : null;
    const { data: gravado, error } = await supabase.from('presence_events').upsert({
        event_id: b.eventId ? String(b.eventId).slice(0, 120) : null,
        area_id: area.id,
        resident_id: b.tipo === 'morador' ? b.pessoaId : null,
        visitor_id: b.tipo === 'visitante' ? b.pessoaId : null,
        identified: identificado,
        snapshot_path: imagem?.path || null,
        occurred_at: quando.toISOString()
    }, { onConflict: 'event_id', ignoreDuplicates: true }).select('id');
    if (error) return erroDeMigracao(res, error, /presence_events/, '20261202_08_cameras_ocorrencias');
    if (!identificado && (gravado || []).length > 0) {
        alertaDePessoaNaoIdentificada('area ' + nomeDaArea, quando, imagem?.foto || null).catch((e) => console.warn('Alerta nao enviado:', e?.message));
    }
    return res.status(201).json({ success: true });
});

// Administrador abre a ocorrencia (sem multa: o valor so entra depois de US-060 e US-070).
// Pode partir de um evento do agente (eventoId + eventoTipo): a pessoa, a unidade, o horario e a
// imagem do evento vem dele, e a imagem entra como evidencia (US-059).
app.post('/api/ocorrencias', limitePorIp('ocorrencia', 60, 15 * 60 * 1000), exigeLogin, exigeAdmin, async (req, res) => {
    const b = req.body || {};
    let roomId: string | null = b.roomId || null;
    let residentId: string | null = b.residentId || null;
    let visitorId: string | null = b.visitorId || null;
    let quando = new Date(b.ocorridoEm);
    let snapshot: string | null = null;
    const origem: Record<string, string> = {};

    if (b.eventoId) {
        const tabela = b.eventoTipo === 'presenca' ? 'presence_events' : 'access_events';
        const { data: evento, error: eventoError } = await supabase.from(tabela)
            .select('id, resident_id, visitor_id, occurred_at, snapshot_path').eq('id', String(b.eventoId)).maybeSingle();
        if (eventoError) return erroDeMigracao(res, eventoError, /access_events|presence_events/, '20261202_08_cameras_ocorrencias');
        if (!evento) return res.status(404).json({ success: false, error: 'Evento nao encontrado.' });
        residentId = evento.resident_id || residentId;
        visitorId = evento.visitor_id || visitorId;
        quando = new Date(evento.occurred_at);
        snapshot = evento.snapshot_path || null;
        origem[tabela === 'presence_events' ? 'presence_event_id' : 'access_event_id'] = evento.id;
        if (!roomId && residentId) {
            const { data: morador } = await supabase.from('residents').select('room_id').eq('id', residentId).maybeSingle();
            roomId = morador?.room_id || null;
        }
        if (!roomId && visitorId) {
            const { data: visitante } = await supabase.from('visitors').select('room_id').eq('id', visitorId).maybeSingle();
            roomId = visitante?.room_id || null;
        }
    }

    const descricao = String(b.descricao || '').trim().slice(0, 2000);
    if (!roomId || !descricao || Number.isNaN(quando.getTime())) {
        return res.status(400).json({ success: false, error: 'descricao e a unidade (roomId, ou um evento de pessoa conhecida) sao obrigatorios.' });
    }
    const admin = (req as AuthenticatedRequest).authResident;
    const { data, error } = await supabase.from('incidents').insert({
        room_id: roomId,
        resident_id: residentId,
        visitor_id: visitorId,
        rule_ref: b.regra ? String(b.regra).slice(0, 200) : null,
        description: descricao,
        occurred_at: quando.toISOString(),
        opened_by: admin?.id || null,
        ...origem
    }).select('id, status').single();
    if (error) return erroDeMigracao(res, error, /incidents|access_event_id|presence_event_id/, '20261202_08_cameras_ocorrencias e 20261202_14_seguranca_agente');
    if (snapshot) {
        await supabase.from('incident_evidence').insert({ incident_id: data.id, kind: 'imagem', storage_path: snapshot });
    }
    await gravaAuditoria(admin?.auth_id, 'ocorrencia_aberta', 'incidents', data.id, { room_id: roomId, evento: b.eventoId || null });
    return res.status(201).json({ success: true, incident: data, evidenciaDoEvento: !!snapshot });
});

// Evidencia (imagem ou video curto) enviada pelo administrador ao bucket privado
app.post('/api/ocorrencias/:id/evidencias', limitePorIp('evidencia', 60, 15 * 60 * 1000), exigeLogin, exigeAdmin, async (req, res) => {
    const m = /^data:((image\/(jpeg|png))|(video\/mp4));base64,([A-Za-z0-9+/=]+)$/.exec(String(req.body?.arquivo || ''));
    if (!m) return res.status(400).json({ success: false, error: 'Envie imagem jpeg, png ou video mp4 em data URL.' });
    const buffer = Buffer.from(m[5], 'base64');
    if (buffer.length < 200 || buffer.length > 18 * 1024 * 1024) {
        return res.status(400).json({ success: false, error: 'Arquivo vazio ou maior que 18 MB.' });
    }
    const extensao = m[1] === 'video/mp4' ? 'mp4' : m[1] === 'image/png' ? 'png' : 'jpg';
    const caminho = `${req.params.id}/${Date.now()}.${extensao}`;
    const { error: uploadError } = await supabase.storage.from(BUCKET_EVIDENCIAS).upload(caminho, buffer, { contentType: m[1] });
    if (uploadError) return res.status(500).json({ success: false, error: uploadError.message });
    const { data, error } = await supabase.from('incident_evidence')
        .insert({ incident_id: req.params.id, kind: extensao === 'mp4' ? 'video' : 'imagem', storage_path: caminho })
        .select('id').single();
    if (error) {
        await supabase.storage.from(BUCKET_EVIDENCIAS).remove([caminho]);
        return erroDeMigracao(res, error, /incident_evidence/, '20261202_08_cameras_ocorrencias');
    }
    return res.status(201).json({ success: true, evidenceId: data.id });
});

// Abre uma evidencia por URL assinada de 60 s e registra quem viu (US-062).
// Admin ve qualquer uma; morador, so as da propria unidade.
app.get('/api/ocorrencias/evidencias/:evidenceId/url', limitePorIp('evidencia-url', 120, 15 * 60 * 1000), exigeLogin, async (req, res) => {
    const usuario = (req as AuthenticatedRequest).authResident;
    const { data: ev } = await supabase.from('incident_evidence')
        .select('id, storage_path, incidents(room_id)').eq('id', req.params.evidenceId).maybeSingle();
    const roomId = (ev as any)?.incidents?.room_id;
    if (!ev || !(usuario?.role === 'Administrador' || (usuario?.room_id && usuario.room_id === roomId))) {
        return res.status(404).json({ success: false, error: 'Evidencia nao encontrada.' });
    }
    const { data, error } = await supabase.storage.from(BUCKET_EVIDENCIAS).createSignedUrl(ev.storage_path, 60);
    if (error || !data) return res.status(500).json({ success: false, error: error?.message || 'Falha ao assinar a URL.' });
    await gravaAuditoria(usuario.auth_id, 'evidencia_visualizada', 'incident_evidence', ev.id, { room_id: roomId });
    return res.json({ success: true, url: data.signedUrl, expiraEmSegundos: 60 });
});

// --- CONSUMO: TARIFAS E FECHAMENTO MANUAL (US-073, US-074) ---

// Administrador cadastra a tarifa vigente. O valor vem dele: o sistema nao define tarifa.
app.post('/api/consumo/tarifas', limitePorIp('consumo-tarifa', 30, 15 * 60 * 1000), exigeLogin, exigeAdmin, async (req, res) => {
    const tipo = req.body?.tipo === 'agua' ? 'agua' : req.body?.tipo === 'energia' ? 'energia' : null;
    const valor = Number(req.body?.valorUnitario);
    const desde = String(req.body?.vigenteDesde || '');
    if (!tipo || !Number.isFinite(valor) || valor < 0 || !/^\d{4}-\d{2}-\d{2}$/.test(desde)) {
        return res.status(400).json({ success: false, error: 'tipo (energia ou agua), valorUnitario e vigenteDesde (AAAA-MM-DD) sao obrigatorios.' });
    }
    const admin = (req as AuthenticatedRequest).authResident;
    const { data, error } = await supabase.from('utility_tariffs')
        .insert({ kind: tipo, valor_unit: valor, valid_from: desde, created_by: admin?.id || null })
        .select('id').single();
    if (error) {
        if (error.code === '23505') return res.status(409).json({ success: false, error: 'Ja existe tarifa deste tipo para esta data.' });
        return erroDeMigracao(res, error, /utility_tariffs/, '20261202_09_consumo_tarifas_fechamentos');
    }
    await gravaAuditoria(admin?.auth_id, 'tarifa_cadastrada', 'utility_tariffs', data.id, { tipo, valor, desde });
    return res.status(201).json({ success: true, tariffId: data.id });
});

// --- CONSUMO: FECHAMENTO, AGENTE E ITENS NA FATURA (US-072, US-074, US-075) ---

const IOT_AGENT_TOKEN = process.env.IOT_AGENT_TOKEN || '';
const exigeAgenteIot: express.RequestHandler = (req, res, next) => {
    if (!IOT_AGENT_TOKEN) return res.status(503).json({ success: false, error: 'Agente de medicao nao configurado.' });
    if (!tokenDoAgenteValido(req, IOT_AGENT_TOKEN)) return res.status(401).json({ success: false, error: 'Nao autorizado.' });
    next();
};

// Recalcula o consumo diario de um ponto a partir das leituras dos dias informados
async function recalculaConsumoDiario(pointId: string, dias: string[]) {
    for (const dia of dias) {
        const inicio = `${dia}T00:00:00-03:00`;
        const fim = `${somaDias(dia, 1)}T00:00:00-03:00`;
        const { data: anterior } = await supabase.from('iot_readings').select('read_at, acumulado')
            .eq('point_id', pointId).lt('read_at', inicio).order('read_at', { ascending: false }).limit(1).maybeSingle();
        const { data: doDia } = await supabase.from('iot_readings').select('read_at, acumulado')
            .eq('point_id', pointId).gte('read_at', inicio).lt('read_at', fim).order('read_at', { ascending: true });
        const serie = [...(anterior ? [anterior] : []), ...(doDia || [])].map((l: any) => ({ lidoEm: l.read_at, acumulado: Number(l.acumulado) }));
        const consumo = serie.length >= 2 ? consumoDasLeituras(serie.map((l) => l.acumulado)) : 0;
        await supabase.from('iot_consumo_diario').upsert({ point_id: pointId, dia, consumo }, { onConflict: 'point_id,dia' });
    }
}

// O agente envia as leituras acumuladas. Repetir a mesma leitura (ponto + horario) nao duplica.
app.post('/api/iot/leituras', limitePorIp('iot-leituras', 300, 60 * 1000), exigeAgenteIot, async (req, res) => {
    const leituras = Array.isArray(req.body?.leituras) ? req.body.leituras.slice(0, 500) : null;
    if (!leituras) return res.status(400).json({ success: false, error: 'Campo leituras obrigatorio.' });

    const diasPorPonto = new Map<string, Set<string>>();
    let gravadas = 0;
    const rejeitadas: Array<{ indice: number; motivo: string }> = [];
    for (let i = 0; i < leituras.length; i++) {
        const l = leituras[i] || {};
        const quando = new Date(l.lidoEm);
        const acumulado = Number(l.acumulado);
        if (!l.pointId || Number.isNaN(quando.getTime()) || !Number.isFinite(acumulado) || acumulado < 0) {
            rejeitadas.push({ indice: i, motivo: 'pointId, lidoEm e acumulado (>= 0) sao obrigatorios' });
            continue;
        }
        if (quando.getTime() > Date.now() + 5 * 60 * 1000) {
            rejeitadas.push({ indice: i, motivo: 'leitura no futuro' });
            continue;
        }
        const { data, error } = await supabase.from('iot_readings')
            .upsert({ point_id: String(l.pointId), read_at: quando.toISOString(), acumulado }, { onConflict: 'point_id,read_at', ignoreDuplicates: true })
            .select('id');
        if (error) {
            if (error.code === '23503') { rejeitadas.push({ indice: i, motivo: 'ponto desconhecido' }); continue; }
            return erroDeMigracao(res, error, /iot_readings/, '20261202_09_consumo_tarifas_fechamentos');
        }
        if ((data || []).length > 0) {
            gravadas++;
            const dia = quando.toLocaleDateString('en-CA', { timeZone: 'America/Sao_Paulo' });
            if (!diasPorPonto.has(String(l.pointId))) diasPorPonto.set(String(l.pointId), new Set());
            diasPorPonto.get(String(l.pointId))!.add(dia);
        }
    }
    for (const [pointId, dias] of diasPorPonto) await recalculaConsumoDiario(pointId, Array.from(dias)).catch((e) => console.warn('consumo diario:', e?.message));

    if (req.body?.dispositivo) {
        await supabase.from('iot_devices').update({ last_seen_at: new Date().toISOString(), firmware: req.body?.firmware ? String(req.body.firmware).slice(0, 40) : undefined })
            .eq('device_key', String(req.body.dispositivo).slice(0, 80));
    }
    return res.status(rejeitadas.length === leituras.length && leituras.length > 0 ? 400 : 201).json({ success: gravadas > 0 || rejeitadas.length === 0, gravadas, repetidas: leituras.length - gravadas - rejeitadas.length, rejeitadas });
});

// O agente pergunta o que medir e se ha comando pendente (leitura imediata)
app.get('/api/iot/comandos', limitePorIp('iot-comandos', 120, 60 * 1000), exigeAgenteIot, async (_req, res) => {
    res.setHeader('Cache-Control', 'no-store');
    const [pontos, comandos] = await Promise.all([
        supabase.from('iot_meter_points').select('id, kind, label, unit, room_id').eq('active', true),
        supabase.from('iot_commands').select('id, point_id, action, created_at').eq('status', 'pendente').order('created_at', { ascending: true }).limit(100)
    ]);
    if (pontos.error) return erroDeMigracao(res, pontos.error, /iot_meter_points/, '20261202_09_consumo_tarifas_fechamentos');
    // Sem a migracao 15 ainda nao ha fila de comandos: devolve so os pontos
    return res.json({ success: true, pontos: pontos.data || [], comandos: comandos.error ? [] : (comandos.data || []) });
});

app.post('/api/iot/comandos/:id/ack', limitePorIp('iot-ack', 300, 60 * 1000), exigeAgenteIot, async (req, res) => {
    const { data, error } = await supabase.from('iot_commands')
        .update({ status: 'concluido', done_at: new Date().toISOString() }).eq('id', String(req.params.id || '')).eq('status', 'pendente').select('id').maybeSingle();
    if (error) return erroDeMigracao(res, error, /iot_commands/, '20261202_15_consumo_agente');
    return res.json({ success: true, atualizado: !!data });
});

// O administrador pede uma leitura imediata de um ponto
app.post('/api/iot/comandos', limitePorIp('iot-comando', 30, 15 * 60 * 1000), exigeLogin, exigeAdmin, async (req, res) => {
    const { data, error } = await supabase.from('iot_commands').insert({ point_id: String(req.body?.pointId || ''), action: 'ler_agora' }).select('id').single();
    if (error) return erroDeMigracao(res, error, /iot_commands/, '20261202_15_consumo_agente');
    return res.status(201).json({ success: true, commandId: data.id });
});

// Fecha um mes (AAAA-MM). Idempotente: ponto ja fechado e pulado. Usada pela rota manual e pela rotina.
async function fechaConsumoDoMes(mes: string): Promise<{ fechados: number; pulados: Array<{ pointId: string; motivo: string }> }> {
    const inicio = `${mes}-01`;
    const proximo = new Date(`${inicio}T00:00:00Z`);
    proximo.setUTCMonth(proximo.getUTCMonth() + 1);
    const fim = proximo.toISOString().slice(0, 10);
    const ultimoDia = somaDias(fim, -1);
    if (ultimoDia >= hoje()) throw Object.assign(new Error('O mes ainda nao terminou.'), { status: 409 });

    const { data: pontos, error: pontosError } = await supabase.from('iot_meter_points').select('id, kind, room_id, label').eq('active', true);
    if (pontosError) throw Object.assign(new Error(pontosError.message), { status: pontosError.code === '42P01' ? 503 : 500, migracao: pontosError.code === '42P01' });

    const fechados: string[] = [];
    const pulados: Array<{ pointId: string; motivo: string }> = [];
    for (const ponto of pontos || []) {
        const { data: jaFechado } = await supabase.from('utility_closings').select('id').eq('point_id', ponto.id).eq('reference_month', inicio).maybeSingle();
        if (jaFechado) { pulados.push({ pointId: ponto.id, motivo: 'ja fechado' }); continue; }

        const { data: tarifa } = await supabase.from('utility_tariffs').select('id, valor_unit')
            .eq('kind', ponto.kind).lte('valid_from', ultimoDia).order('valid_from', { ascending: false }).limit(1).maybeSingle();
        if (!tarifa) { pulados.push({ pointId: ponto.id, motivo: 'sem tarifa vigente' }); continue; }

        // Ultima leitura antes do mes e todas as do mes
        const { data: anterior } = await supabase.from('iot_readings').select('acumulado')
            .eq('point_id', ponto.id).lt('read_at', `${inicio}T00:00:00-03:00`).order('read_at', { ascending: false }).limit(1).maybeSingle();
        const { data: doMes } = await supabase.from('iot_readings').select('acumulado')
            .eq('point_id', ponto.id).gte('read_at', `${inicio}T00:00:00-03:00`).lt('read_at', `${fim}T00:00:00-03:00`).order('read_at', { ascending: true });

        const serie = [...(anterior ? [Number(anterior.acumulado)] : []), ...(doMes || []).map((l: any) => Number(l.acumulado))];
        let consumo = 0;
        let estimado = false;
        if (serie.length >= 2) {
            consumo = consumoDasLeituras(serie);
        } else {
            // Falta leitura: repete o fechamento anterior e marca como estimado
            estimado = true;
            const { data: ultimo } = await supabase.from('utility_closings').select('consumo')
                .eq('point_id', ponto.id).lt('reference_month', inicio).order('reference_month', { ascending: false }).limit(1).maybeSingle();
            consumo = ultimo ? Number(ultimo.consumo) : 0;
        }
        const valorTarifa = Number(tarifa.valor_unit);
        const { error } = await supabase.from('utility_closings').insert({
            point_id: ponto.id,
            reference_month: inicio,
            leitura_inicial: serie.length > 0 ? serie[0] : null,
            leitura_final: serie.length > 1 ? serie[serie.length - 1] : null,
            consumo,
            estimado,
            tarifa_id: tarifa.id,
            tarifa_usada: valorTarifa,
            valor: valorDoConsumo(consumo, valorTarifa)
        });
        if (error) { pulados.push({ pointId: ponto.id, motivo: error.message }); continue; }
        fechados.push(ponto.id);
    }
    return { fechados: fechados.length, pulados };
}

// US-075: copia os fechamentos do mes para a fatura mensal da unidade (so enquanto e rascunho).
// Cada fechamento gera um item so (indice unico); repetir nao duplica. Pontos de area comum
// ficam de fora: o rateio das areas (US-076) depende de P-10.
async function anexaConsumoAFatura(invoiceId: string, roomId: string, mesDeReferencia: string): Promise<number> {
    const { data: fatura } = await supabase.from('invoices').select('id, status').eq('id', invoiceId).maybeSingle();
    if (!fatura || fatura.status !== 'rascunho') return 0;
    const { data: pontos, error } = await supabase.from('iot_meter_points').select('id, kind, label, unit').eq('room_id', roomId);
    if (error || !pontos || pontos.length === 0) return 0;
    const { data: fechamentos } = await supabase.from('utility_closings').select('*')
        .in('point_id', pontos.map((p: any) => p.id)).eq('reference_month', primeiroDiaDoMes(mesDeReferencia));
    let novos = 0;
    for (const f of fechamentos || []) {
        const ponto = pontos.find((p: any) => p.id === f.point_id)!;
        const { error: itemError } = await supabase.from('invoice_items').insert({
            invoice_id: invoiceId,
            tipo: ponto.kind,
            descricao: `${ponto.kind === 'energia' ? 'Energia' : 'Agua'} ${ponto.label} (${String(f.reference_month).slice(0, 7)})${f.estimado ? ' - estimado' : ''}`,
            quantidade: Number(f.consumo),
            valor_unitario: Number(f.tarifa_usada),
            valor: Number(f.valor),
            utility_closing_id: f.id,
            detalhes: { leitura_inicial: f.leitura_inicial, leitura_final: f.leitura_final, consumo: Number(f.consumo), unidade: ponto.unit, tarifa: Number(f.tarifa_usada), estimado: f.estimado }
        });
        if (!itemError) novos++;
        else if (itemError.code !== '23505') console.warn('Item de consumo nao anexado:', itemError.message);
    }
    if (novos > 0) {
        const { data: itens } = await supabase.from('invoice_items').select('valor').eq('invoice_id', invoiceId);
        const total = (itens || []).reduce((soma: number, i: any) => soma + Number(i.valor), 0);
        await supabase.from('invoices').update({ total: Math.max(0, Math.round(total * 100) / 100) }).eq('id', invoiceId);
    }
    return novos;
}

// Depois de fechar um mes, os rascunhos do mes seguinte recebem os itens de consumo
async function anexaConsumoAosRascunhos(mes: string): Promise<number> {
    const { data: rascunhos } = await supabase.from('invoices').select('id, room_id')
        .eq('kind', 'mensal').eq('status', 'rascunho').eq('reference_month', primeiroDiaDoMes(mesSeguinte(`${mes}-01`)));
    let total = 0;
    for (const r of rascunhos || []) total += await anexaConsumoAFatura(r.id, r.room_id, `${mes}-01`);
    return total;
}

// Fechamento manual de um mes (AAAA-MM). Idempotente. Depois de fechar, os rascunhos do mes seguinte recebem os itens.
app.post('/api/consumo/fechamento', limitePorIp('consumo-fechamento', 10, 15 * 60 * 1000), exigeLogin, exigeAdmin, async (req, res) => {
    const mes = String(req.body?.mes || '');
    if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(mes)) {
        return res.status(400).json({ success: false, error: 'mes deve ser AAAA-MM.' });
    }
    try {
        const resultado = await fechaConsumoDoMes(mes);
        const itensAnexados = await anexaConsumoAosRascunhos(mes);
        await gravaAuditoria((req as AuthenticatedRequest).authResident?.auth_id, 'consumo_fechado', 'utility_closings', null, { mes, fechados: resultado.fechados, pulados: resultado.pulados.length, itensAnexados });
        return res.json({ success: true, mes, fechados: resultado.fechados, pulados: resultado.pulados, itensAnexados });
    } catch (err: any) {
        return res.status(err?.status || 500).json({ success: false, error: err?.migracao ? 'Migracao 20261202_09_consumo_tarifas_fechamentos ainda nao aplicada.' : err?.message });
    }
});

// --- UTILITÁRIOS ---

async function sendWhatsAppNotification(name: string, phone: string) {
    const AISENSY_KEY = process.env.AISENSY_API_KEY;
    if (!AISENSY_KEY) {
        console.warn('AISENSY_API_KEY não configurada no .env.local');
        return;
    }

    try {
        const response = await fetch('https://backend.aisensy.com/campaign/t1/api/v2', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                apiKey: AISENSY_KEY,
                campaignName: 'lead_capture', // Placeholder: Alterar para o nome real da campanha no AiSensy
                destination: phone,
                userName: name,
                templateParams: [name], // Exemplo: ["Olá {{1}}, recebemos seu interesse..."]
                source: 'LandingPage'
            })
        });
        const data = await response.json();
        console.log('AiSensy Response:', data);
    } catch (error) {
        console.error('Erro ao enviar WhatsApp via AiSensy:', error);
    }
}

// --- ENDPOINT DO AGENTE VIRTUAL (OPENAI) ---

app.post('/api/chat', async (req, res) => {
    const clientIp = getClientIp(req);
    if (!consumeRateLimit(`chat:${clientIp}`, 12, 5 * 60 * 1000)) {
        return res.status(429).json({ error: 'Muitas mensagens em pouco tempo. Tente novamente em alguns minutos.' });
    }

    const { message, name, phone, history = [] } = req.body || {};
    const safeMessage = typeof message === 'string' ? message.trim() : '';
    const safeName = typeof name === 'string' ? name.trim().slice(0, 80) : '';
    const safePhone = typeof phone === 'string' ? phone.trim().slice(0, 30) : '';
    const safeHistory = Array.isArray(history)
        ? history
            .filter((item: any) => item && (item.role === 'user' || item.role === 'assistant') && typeof item.content === 'string')
            .slice(-12)
            .map((item: any) => ({
                role: item.role,
                content: item.content.trim().slice(0, 1200)
            }))
        : [];

    if (!safeMessage) {
        return res.status(400).json({ error: 'Mensagem obrigatoria.' });
    }

    if (safeMessage.length > 1200) {
        return res.status(400).json({ error: 'Mensagem muito longa.' });
    }

    // Se for a primeira mensagem, envia notificação de WhatsApp (Lead)
    if (safeHistory.length === 0 && safeName && safePhone) {
        // Notificação via WhatsApp desativada devido às limitações do plano gratuito da AiSensy (API Outbound bloqueada).
        // O contato agora é iniciado pelo usuário via botão no frontend.
        console.log(`Novo lead capturado no chat: ${safeName} (${safePhone})`);
    }

    try {
        const systemPrompt = `
            Você é o "Morona", o Agente Virtual acolhedor e elucidativo da MoronaVila Residencial. Sua missão é guiar interessados pela experiência de morar na Vila Isabel com silêncio, ordem e privacidade.

            SOBRE A MORONAVILA:
            - CONCEITO: Residência para profissionais. "Seu quarto independente, sem as dores de um apartamento." Para quem trabalha fora, é calmo e quer ficar por bastante tempo. Silêncio garantido, ambiente tranquilo e casa organizada. Não captamos estudantes nos moldes de república.
            - LOCALIZAÇÃO: Rua Torres Homem 886, Vila Isabel, Rio de Janeiro. Praça Sete e Pizzaria Parmê a 1 min a pé, Unidos de Vila Isabel e Supermercado Extra a 2 min, Shopping Boulevard a 4 min, HUPE/UERJ a 11 min, UERJ Maracanã a 15 min, Metrô Maracanã a 16 min.
            - ARGUMENTO: "Pague menos do que na Zona Sul e chegue ao Centro em 20 minutos." Ideal para quem trabalha no Centro, Tijuca, Maracanã e nos hospitais da região.

            UNIDADES E VALORES (todas mobiliadas):
            - Quarto Individual: R$ 800/mês para uma pessoa ou R$ 1.100/mês para casal. Banheiro privativo, que fica fora do quarto. Usa a cozinha compartilhada.
            - Suíte Independente: R$ 900/mês para uma pessoa ou R$ 1.200/mês para casal. Entrada independente e banheiro na suíte. Usa a cozinha compartilhada.
            - Studio: R$ 1.000/mês para uma pessoa ou R$ 1.350/mês para casal. Cozinha e banheiro próprios.
            - Apartamento MoronaVila (quarto e sala): R$ 1.700/mês, até 2 pessoas. Cozinha e banheiro próprios.
            - Casais sem filhos são aceitos em todas as unidades.
${Date.now() <= new Date('2026-11-10T23:59:59-03:00').getTime() ? `            - PROMOÇÃO DE LANÇAMENTO: quem fechar contrato até 10/11 ganha desconto de R$ 100/mês no aluguel mensal por um período de 6 meses (ex.: aluguel mensal de R$ 900 + R$ 60 limpeza = R$ 960 fica por R$ 860/mês). Use a promoção para criar urgência, com educação.
` : ''}            - Algumas unidades estão em renovação e podem ser reservadas antecipadamente. Para saber quais estão livres, oriente o contato pelo WhatsApp.

            CONTAS:
            - Sem condomínio, sem IPTU, sem rateio. Wi-Fi, gás da cozinha compartilhada e limpeza das áreas comuns são por conta da casa.
            - A partir de janeiro de 2027, luz e água são cobradas pelo medidor individual de cada unidade (o residente paga só o que usa).
            - Nos studios e no apartamento, o gás da cozinha própria é por conta do residente.

            ÁREAS COMUNS: cozinha compartilhada equipada com armários individuais para mantimentos e utensílios, lavanderia, coworking/sala de estudos, lounge para receber visitantes e ampla área externa com churrasqueira. Interfone individual em cada unidade (em instalação). Câmeras de segurança 24h.

            REGRAS DE CONVIVÊNCIA E TABELA DE MULTAS OFICIAIS:
            - Visitas: apenas familiares ou pessoas previamente cadastradas (máx. 2 dias por semana; pernoite máx. 2 noites). Toda visita requer cadastro prévio. Proibido crianças e animais de estimação por segurança. O visitante entra pelo interfone recebido pelo morador e não fica na casa sem ele.
            - Fumo e Álcool: proibido fumar ou ingerir bebidas alcoólicas em qualquer dependência. Multa oficial: R$ 20,00 por infração.
            - Silêncio: proibido som ou TV em volume alto em qualquer horário. Multa oficial: R$ 20,00 por infração.
            - Lavanderia e Passar Roupa: passar roupa apenas na sala; proibido lavar no banheiro do quarto; uso agendado da máquina limitado a uma vez por semana e respeitando o limite de peso do equipamento. Multa oficial: R$ 20,00 por infração.
            - Cozinha: tudo deve ser deixado limpo imediatamente após o uso. Câmeras 24h. Multa sumária: R$ 20,00 por infração.
            - Armários Individuais: louças e pertences guardados nos armários individuais; itens deixados fora são recolhidos. Multa oficial: R$ 10,00 por infração.
            - Privacidade: proibido entrar ou ocupar quartos/banheiros de outros residentes. Multa oficial: R$ 50,00 por infração.
            - Eletrodomésticos Compartilhados: usar com zelo. Em manutenção/reposição por problema técnico o custo é rateado igualmente entre todos os residentes. Problemas por mau uso registrados por câmeras implicam na cobrança integral do reparo ou reposição do responsável.
            - Lounge, Churrasqueira e Área Externa: quem usar se responsabiliza pela limpeza pós-uso e por quaisquer danos; multa oficial de R$ 20,00 por infração.
            - Valores de multas são somados à fatura do mês subsequente e pagos via internet.
            - Pagamento: aluguel referente do 1º ao último dia do mês, pago antecipado até o 5º dia útil via PIX gerado pelo sistema, na aba Pagamentos.
            - Página oficial de regras e cadastro: /#regras ou Google Forms: https://forms.gle/nQnbXWZgQesmoUmm6.

            PROCESSO DE ENTRADA:
            1. Conversa rápida pelo WhatsApp (trabalho, se mora sozinho ou em casal, tempo de permanência, data de mudança).
            2. Visita presencial ou tour por vídeo.
            3. Pré-cadastro com documentos e comprovante de trabalho/renda. Sem fiador nem seguro-fiança.
            4. Pagamento do depósito + mês corrente à entrada (o depósito caução quita o último mês após aviso prévio de 30 dias).
            - O aluguel cobre do dia 1 ao último dia do mês e é pago antecipado até o 5º dia útil.

            DIRETRIZES DE COMUNICAÇÃO:
            - PERSONA: Seja acolhedor, empático e elucidativo. Use o nome (${safeName || 'Interessado'}).
            - ESTILO: Apresente as regras como benefício (segurança e tranquilidade para quem trabalha). Nunca prometa algo que não está descrito acima; se não souber, encaminhe para o WhatsApp.
            - ENCERRAMENTO: Se o interesse for alto, sugira o contato via WhatsApp para agendar visita.
        `;

        const completion = await openai.chat.completions.create({
            model: "gpt-4o",
            messages: [
                { role: "system", content: systemPrompt },
                ...safeHistory,
                { role: "user", content: safeMessage }
            ],
            max_tokens: 800,
            temperature: 0.7
        });

        const response = completion.choices[0].message.content;
        res.json({ response });

    } catch (error: any) {
        console.error('Erro no Chat OpenAI:', error);
        res.status(500).json({ error: 'Erro ao processar mensagem do chat' });
    }
});

// --- SERVIR FRONTEND ESTÁTICO EM PRODUÇÃO ---

// Servir arquivos da pasta dist

// Rota para injetar variáveis de ambiente públicas em tempo de execução no frontend
app.get('/env.js', (req, res) => {
    const rawSchema = process.env.VITE_SUPABASE_SCHEMA || process.env.CONTROL_TOWER_SCHEMA_NAME;
    const safeSchema = (rawSchema === 'custom_moronavila' || !rawSchema) ? 'public' : rawSchema;
    const runtimeEnv = {
        VITE_SUPABASE_URL: process.env.VITE_SUPABASE_URL || process.env.SUPABASE_URL || 'https://supabase-control-tower-api.fbr.news',
        VITE_SUPABASE_ANON_KEY: process.env.VITE_SUPABASE_ANON_KEY || process.env.SUPABASE_ANON_KEY || 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoiYW5vbiIsImlzcyI6InN1cGFiYXNlIiwiaWF0IjoxNzg5OTkwODc2LCJleHAiOjE5NDc2NzA4NzZ9.f2enmw8Mk0hWI6WcNfkZLGOl-qaqVzQBGt8qftDaR6k',
        VITE_SUPABASE_SCHEMA: safeSchema
    };
    res.setHeader('Content-Type', 'application/javascript; charset=utf-8');
    res.send(`window.__ENV__ = ${JSON.stringify(runtimeEnv)};`);
});

// Rota de Favicon explícita (dist ou public)
app.get('/favicon.ico', (req, res) => {
    const candidatePaths = [
        path.resolve(__dirname, 'dist', 'favicon.ico'),
        path.resolve(__dirname, 'dist', 'favicon.png'),
        path.resolve(__dirname, 'public', 'favicon.ico'),
        path.resolve(__dirname, 'public', 'favicon.png')
    ];
    for (const p of candidatePaths) {
        if (fs.existsSync(p)) {
            return res.sendFile(p);
        }
    }
    return res.status(204).end();
});

app.use(express.static(path.join(__dirname, 'dist')));
app.use(express.static(path.join(__dirname, 'public')));

// Catch-all: qualquer rota que não seja API ou arquivo estático volta para o index.html
app.get('*', (req, res) => {
    if (!req.path.startsWith('/api')) {
        const indexPath = path.resolve(__dirname, 'dist', 'index.html');
        if (fs.existsSync(indexPath)) {
            try {
                let html = fs.readFileSync(indexPath, 'utf-8');
                const protocol = req.headers['x-forwarded-proto'] || req.protocol || 'http';
                const host = req.headers['x-forwarded-host'] || req.get('host') || 'localhost:3000';
                const baseUrl = `${protocol}://${host}`;
                
                // Injetar URL absoluta para og:image e twitter:image (exigência de bots do WhatsApp/Facebook)
                html = html.replace(/content="\/fotos\/vprimage11_entrada\.jpg"/g, `content="${baseUrl}/fotos/vprimage11_entrada.jpg"`);
                return res.setHeader('Content-Type', 'text/html; charset=utf-8').send(html);
            } catch (err) {
                return res.sendFile(indexPath);
            }
        }
        res.status(404).send('Index HTML não encontrado.');
    } else {
        res.status(404).json({ error: 'Endpoint de API não encontrado' });
    }
});

// --- ROTINAS AUTOMATICAS (US-032, US-074, US-018) ---
// Ligadas so com ROTINAS_AUTOMATICAS=true. Todas sao idempotentes: rodar duas vezes
// no mesmo dia, ou em duas copias do servidor, nao duplica nada.
//  - todo dia: processa as saidas que venceram (US-032);
//  - no dia 1, logo depois da meia-noite de Brasilia: fecha o consumo do mes que
//    terminou (US-074) e cria as faturas mensais como rascunho (US-018). A emissao no
//    Asaas so e automatica com FATURA_EMISSAO_AUTOMATICA=true; sem ela o administrador revisa e emite.
const ROTINAS_AUTOMATICAS = process.env.ROTINAS_AUTOMATICAS === 'true';
let ultimoDiaDeRotina = '';

async function rodaRotinasDoDia(dia: string) {
    try {
        const saidas = await processaSaidasVencidas();
        console.log(`[rotina ${dia}] saidas processadas: ${saidas.processados}, principais trocados: ${saidas.promovidos}`);
    } catch (err: any) {
        console.warn(`[rotina ${dia}] saidas:`, err?.message);
    }
    if (!dia.endsWith('-01')) return;
    const mesQueTerminou = mesAnterior(dia).slice(0, 7);
    try {
        const fechamento = await fechaConsumoDoMes(mesQueTerminou);
        console.log(`[rotina ${dia}] consumo de ${mesQueTerminou}: ${fechamento.fechados} fechados, ${fechamento.pulados.length} pulados`);
    } catch (err: any) {
        console.warn(`[rotina ${dia}] consumo:`, err?.message);
    }
    try {
        const faturas = await criaFaturasMensais(dia, FATURA_EMISSAO_AUTOMATICA);
        console.log(`[rotina ${dia}] faturas de ${faturas.competencia}: ${faturas.criadas} criadas, ${faturas.jaExistiam} ja existiam, ${faturas.puladas.length} puladas`);
    } catch (err: any) {
        console.warn(`[rotina ${dia}] faturas:`, err?.message);
    }
}

function agendaRotinas() {
    if (!ROTINAS_AUTOMATICAS) {
        console.log('Rotinas automaticas desligadas (ROTINAS_AUTOMATICAS != true).');
        return;
    }
    const verifica = () => {
        const dia = hoje();
        if (ultimoDiaDeRotina === dia) return;
        ultimoDiaDeRotina = dia;
        rodaRotinasDoDia(dia).catch((err) => console.error('Rotina do dia falhou:', err?.message));
    };
    setInterval(verifica, 10 * 60 * 1000);
    verifica();
}

app.listen(Number(port), host, () => {
    console.log(`--------------------------------------------------`);
    console.log(`MoronaVila (v1.5) rodando em http://${host}:${port}`);
    console.log(`Ambiente: ${process.env.NODE_ENV || 'production'}`);
    console.log(`Schema: ${process.env.CONTROL_TOWER_SCHEMA_NAME || 'custom_moronavila'}`);
    console.log(`--------------------------------------------------`);
    agendaRotinas();
});


