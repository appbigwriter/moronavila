-- =====================================================================
-- FASE 1 - SEGURANCA DO BANCO, UNIDADES E PAPEIS, REGULAMENTO VERSIONADO
-- PRD: RF-01..03 (M1), RF-10..14 (M2), RF-70..73 (M8)
-- =====================================================================
-- ANTES DE RODAR
--   1. Rode 20261125_fase1_00_diagnostico.sql.
--   2. Ajuste o SET search_path abaixo para o schema onde "residents" e
--      uma TABELA (public ou custom_moronavila). Todo o resto do arquivo
--      usa nomes sem schema e segue essa escolha.
--   3. Garanta que pelo menos um administrador tem role = 'Administrador'
--      e auth_id preenchido. Depois desta migracao, o painel deixa de
--      reconhecer administradores pelo e-mail.
--   4. Faca backup (Database > Backups) antes de aplicar em producao.
--
-- O QUE MUDA
--   - Fim do acesso "USING (true)": cada tabela passa a ter regras por
--     papel (anonimo, morador, administrador). O servidor (service_role e
--     conexoes PG diretas) continua com acesso total.
--   - O anonimo (site publico) so le quartos, fotos, moveis, descricao,
--     condicoes de locacao e o regulamento vigente.
--   - O morador le e edita o proprio cadastro, mas nao consegue mudar
--     papel, status, bloqueio, internet, quarto, valores nem e-mail.
--   - Outros moradores aparecem so pela view residents_directory, sem
--     CPF, RG, telefone, enderecos ou contatos.
--   - MAC unico e normalizado em devices.
--   - Unidade = quarto (rooms, exceto areas comuns): ate 2 moradores
--     ativos, 1 principal, preco para 1 e para 2 moradores.
--   - Regulamento versionado (rules) e aceite registrado com hash do
--     texto, IP e navegador (rule_acceptances), gravado so pelo servidor.
-- =====================================================================

BEGIN;

SET LOCAL search_path TO public;   -- troque para custom_moronavila se o diagnostico indicar

-- Para se "residents" nao for TABELA neste schema (view, por exemplo):
-- nesse caso o RLS precisa ir no schema das tabelas de verdade.
-- Se os DOIS schemas tiverem tabelas reais com dados em uso, rode este
-- arquivo duas vezes, uma com cada search_path.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.tables
                    WHERE table_schema = current_schema()
                      AND table_name = 'residents'
                      AND table_type = 'BASE TABLE') THEN
        RAISE EXCEPTION 'residents nao e uma tabela no schema %. Ajuste o search_path.', current_schema();
    END IF;
END $$;

-- ---------------------------------------------------------------------
-- 1. Funcoes auxiliares
-- ---------------------------------------------------------------------
-- SECURITY DEFINER: leem residents sem cair nas proprias politicas (evita
-- recursao). "SET search_path FROM CURRENT" fixa o schema escolhido acima.
CREATE OR REPLACE FUNCTION mv_current_resident_id() RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path FROM CURRENT AS $$
    SELECT id FROM residents WHERE auth_id = auth.uid() LIMIT 1
$$;

CREATE OR REPLACE FUNCTION mv_is_admin() RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path FROM CURRENT AS $$
    SELECT EXISTS (
        SELECT 1 FROM residents
        WHERE auth_id = auth.uid()
          AND role = 'Administrador'
          AND coalesce(habilitado, true)
    )
$$;

-- Verdadeiro quando quem executa nao e o navegador (anon/authenticated):
-- service_role, postgres ou funcoes SECURITY DEFINER.
CREATE OR REPLACE FUNCTION mv_is_server() RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT current_user NOT IN ('anon', 'authenticated')
$$;

REVOKE ALL ON FUNCTION mv_current_resident_id() FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION mv_is_admin() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION mv_current_resident_id() TO authenticated, service_role;
GRANT EXECUTE ON FUNCTION mv_is_admin() TO authenticated, service_role;

-- ---------------------------------------------------------------------
-- 2. Unidades e papeis (RF-10..14)
-- ---------------------------------------------------------------------
ALTER TABLE rooms ADD COLUMN IF NOT EXISTS price_one numeric(10,2);
ALTER TABLE rooms ADD COLUMN IF NOT EXISTS price_two numeric(10,2);
UPDATE rooms SET price_one = rent_value WHERE price_one IS NULL AND rent_value IS NOT NULL;

ALTER TABLE residents ADD COLUMN IF NOT EXISTS unit_role text;
DO $$ BEGIN
    ALTER TABLE residents ADD CONSTRAINT residents_unit_role_check
        CHECK (unit_role IS NULL OR unit_role IN ('principal', 'segundo'));
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- Status que NAO ocupam vaga na unidade
CREATE OR REPLACE FUNCTION mv_ocupa_vaga(p_status text, p_role text) RETURNS boolean
LANGUAGE sql IMMUTABLE AS $$
    SELECT coalesce(p_role, 'Morador') <> 'Administrador'
       AND coalesce(p_status, '') NOT IN ('Inativo', 'Candidato', 'Pendente', 'Saiu')
$$;

-- Preenche o papel de quem ja mora: o mais antigo da unidade e o principal
WITH ordem AS (
    SELECT id, row_number() OVER (PARTITION BY room_id ORDER BY entry_date NULLS LAST, created_at) AS n
    FROM residents
    WHERE room_id IS NOT NULL AND mv_ocupa_vaga(status, role) AND unit_role IS NULL
)
UPDATE residents r
SET unit_role = CASE WHEN o.n = 1 THEN 'principal' ELSE 'segundo' END
FROM ordem o
WHERE r.id = o.id
  AND NOT EXISTS (SELECT 1 FROM residents p WHERE p.room_id = r.room_id AND p.unit_role = 'principal');

-- Regras da unidade: no maximo 2 moradores ativos e 1 principal
CREATE OR REPLACE FUNCTION mv_residents_unidade() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path FROM CURRENT AS $$
DECLARE
    v_outros int;
    v_tem_principal boolean;
    v_area_comum boolean;
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.room_id IS DISTINCT FROM OLD.room_id
       AND NEW.unit_role IS NOT DISTINCT FROM OLD.unit_role THEN
        NEW.unit_role := NULL;
    END IF;

    IF NEW.room_id IS NULL OR NOT mv_ocupa_vaga(NEW.status, NEW.role) THEN
        NEW.unit_role := CASE WHEN NEW.room_id IS NULL THEN NULL ELSE NEW.unit_role END;
        RETURN NEW;
    END IF;

    SELECT coalesce(is_common_area, false) INTO v_area_comum FROM rooms WHERE id = NEW.room_id;
    IF v_area_comum THEN
        RAISE EXCEPTION 'Area comum nao pode ter moradores.' USING ERRCODE = 'check_violation';
    END IF;

    SELECT count(*), coalesce(bool_or(unit_role = 'principal'), false)
      INTO v_outros, v_tem_principal
      FROM residents
     WHERE room_id = NEW.room_id
       AND id <> NEW.id
       AND mv_ocupa_vaga(status, role);

    IF v_outros >= 2 THEN
        RAISE EXCEPTION 'A unidade ja tem 2 moradores ativos.' USING ERRCODE = 'check_violation';
    END IF;

    IF NEW.unit_role IS NULL THEN
        NEW.unit_role := CASE WHEN v_tem_principal THEN 'segundo' ELSE 'principal' END;
    ELSIF NEW.unit_role = 'principal' AND v_tem_principal THEN
        RAISE EXCEPTION 'A unidade ja tem um morador principal.' USING ERRCODE = 'check_violation';
    END IF;

    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_residents_unidade ON residents;
CREATE TRIGGER trg_residents_unidade
    BEFORE INSERT OR UPDATE OF room_id, status, role, unit_role ON residents
    FOR EACH ROW EXECUTE FUNCTION mv_residents_unidade();

-- ---------------------------------------------------------------------
-- 3. Campos que o morador nao pode mudar sozinho (RF-02)
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION mv_residents_protege() RETURNS trigger
LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
DECLARE
    protegidos text[] := ARRAY[
        'role', 'status', 'habilitado', 'motivo_bloqueio',
        'internet_active', 'internet_renewal_date',
        'room_id', 'bed_identifier', 'unit_role', 'entry_date',
        'rent_value', 'cleaning_fee', 'extras_value',
        'email', 'auth_id'
    ];
    col text;
BEGIN
    IF mv_is_server() OR mv_is_admin() THEN
        RETURN NEW;
    END IF;

    IF TG_OP = 'INSERT' THEN
        -- Auto cadastro pelo navegador: sempre candidato, sem acesso,
        -- com o e-mail do proprio login e sem valores definidos pela casa
        NEW.auth_id := auth.uid();
        NEW.email := lower(trim(auth.jwt() ->> 'email'));
        NEW.motivo_bloqueio := 'Aguardando aprovação da administração.';
        NEW.internet_renewal_date := NULL;
        NEW.bed_identifier := NULL;
        NEW.rent_value := 0;
        NEW.cleaning_fee := 0;
        NEW.extras_value := 0;
        NEW.role := 'Morador';
        NEW.status := 'Candidato';
        NEW.habilitado := false;
        NEW.internet_active := false;
        NEW.room_id := NULL;
        NEW.unit_role := NULL;
        RETURN NEW;
    END IF;

    FOREACH col IN ARRAY protegidos LOOP
        IF (to_jsonb(NEW) -> col) IS DISTINCT FROM (to_jsonb(OLD) -> col) THEN
            RAISE EXCEPTION 'Somente a administracao pode alterar o campo %.', col
                USING ERRCODE = 'insufficient_privilege';
        END IF;
    END LOOP;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_residents_protege ON residents;
CREATE TRIGGER trg_residents_protege
    BEFORE INSERT OR UPDATE ON residents
    FOR EACH ROW EXECUTE FUNCTION mv_residents_protege();

-- Vinculo do login ao cadastro feito antes (substitui o UPDATE pelo
-- navegador e a rota aberta /api/link-auth-id). So vale para e-mail
-- confirmado e cadastro ainda sem login.
CREATE OR REPLACE FUNCTION mv_claim_resident() RETURNS SETOF residents
LANGUAGE plpgsql SECURITY DEFINER SET search_path FROM CURRENT AS $$
DECLARE
    v_email text;
BEGIN
    SELECT lower(trim(email)) INTO v_email
      FROM auth.users
     WHERE id = auth.uid() AND email_confirmed_at IS NOT NULL;
    IF v_email IS NULL THEN
        RETURN;
    END IF;
    RETURN QUERY
        UPDATE residents SET auth_id = auth.uid()
         WHERE auth_id IS NULL
           AND lower(trim(email)) = v_email
           AND role <> 'Administrador'
        RETURNING *;
END $$;
REVOKE ALL ON FUNCTION mv_claim_resident() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION mv_claim_resident() TO authenticated;

-- Diretorio de moradores para outros moradores (sem dados pessoais).
-- A view roda com o dono (ignora RLS) e filtra o que pode ser visto.
CREATE OR REPLACE VIEW residents_directory AS
SELECT id, name, photo_url, instagram, room_id, bed_identifier,
       role, status, unit_role, entry_date, softphone_extension
  FROM residents
 WHERE auth.uid() IS NOT NULL
   AND (role = 'Administrador' OR mv_ocupa_vaga(status, role));
REVOKE ALL ON residents_directory FROM PUBLIC, anon;
GRANT SELECT ON residents_directory TO authenticated;

-- ---------------------------------------------------------------------
-- 4. Dispositivos: MAC unico e normalizado
-- ---------------------------------------------------------------------
-- Aceita AA-BB-.., AA:BB:.., AABB.CCDD.EEFF e AABBCCDDEEFF
CREATE OR REPLACE FUNCTION mv_mac_normaliza(p text) RETURNS text
LANGUAGE sql IMMUTABLE AS $$
    SELECT CASE
        WHEN length(h) = 12 THEN regexp_replace(h, '(..)(?!$)', '\1:', 'g')
        ELSE lower(trim(p))
    END
    FROM (SELECT lower(regexp_replace(coalesce(p, ''), '[^0-9A-Fa-f]', '', 'g')) AS h) x
$$;

UPDATE devices SET mac_address = mv_mac_normaliza(mac_address)
 WHERE mac_address IS DISTINCT FROM mv_mac_normaliza(mac_address);

DO $$
DECLARE v_lista text;
BEGIN
    SELECT string_agg(mac_address, ', ') INTO v_lista
      FROM (SELECT mac_address FROM devices GROUP BY 1 HAVING count(*) > 1) d;
    IF v_lista IS NOT NULL THEN
        RAISE EXCEPTION 'MACs repetidos em devices: %. Apague as duplicatas e rode de novo.', v_lista;
    END IF;
END $$;

CREATE UNIQUE INDEX IF NOT EXISTS devices_mac_address_unico ON devices (mac_address);

CREATE OR REPLACE FUNCTION mv_devices_normaliza() RETURNS trigger
LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
BEGIN
    NEW.mac_address := mv_mac_normaliza(NEW.mac_address);
    -- Valida so MAC novo ou alterado: linhas antigas fora do padrao
    -- continuam podendo ser aprovadas ou bloqueadas.
    IF (TG_OP = 'INSERT' OR NEW.mac_address IS DISTINCT FROM OLD.mac_address)
       AND NEW.mac_address !~ '^([0-9a-f]{2}:){5}[0-9a-f]{2}$' THEN
        RAISE EXCEPTION 'MAC invalido: %', NEW.mac_address USING ERRCODE = 'check_violation';
    END IF;

    IF NOT (mv_is_server() OR mv_is_admin()) THEN
        IF TG_OP = 'INSERT' THEN
            NEW.status := 'Pendente';
        ELSIF NEW.resident_id IS DISTINCT FROM OLD.resident_id THEN
            RAISE EXCEPTION 'Somente a administracao pode transferir aparelhos.'
                USING ERRCODE = 'insufficient_privilege';
        ELSIF NEW.mac_address IS DISTINCT FROM OLD.mac_address THEN
            NEW.status := 'Pendente';       -- trocou o aparelho: volta para aprovacao
        ELSE
            NEW.status := OLD.status;       -- morador nao aprova o proprio aparelho
        END IF;
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_devices_normaliza ON devices;
CREATE TRIGGER trg_devices_normaliza
    BEFORE INSERT OR UPDATE ON devices
    FOR EACH ROW EXECUTE FUNCTION mv_devices_normaliza();

-- ---------------------------------------------------------------------
-- 5. Regulamento versionado e aceite (RF-70..73)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS rules (
    version      text PRIMARY KEY,
    title        text NOT NULL,
    content      text NOT NULL,
    content_hash text GENERATED ALWAYS AS (md5(content)) STORED,
    is_current   boolean NOT NULL DEFAULT false,
    published_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS rules_uma_vigente ON rules (is_current) WHERE is_current;

-- Texto publicado nao muda: nova redacao = nova versao
CREATE OR REPLACE FUNCTION mv_rules_imutavel() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.content IS DISTINCT FROM OLD.content OR NEW.version IS DISTINCT FROM OLD.version THEN
        RAISE EXCEPTION 'Versao publicada nao pode ser alterada. Publique uma nova versao.';
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_rules_imutavel ON rules;
CREATE TRIGGER trg_rules_imutavel BEFORE UPDATE ON rules
    FOR EACH ROW EXECUTE FUNCTION mv_rules_imutavel();

CREATE TABLE IF NOT EXISTS rule_acceptances (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    resident_id   uuid NOT NULL REFERENCES residents(id) ON DELETE CASCADE,
    rules_version text NOT NULL REFERENCES rules(version),
    content_hash  text NOT NULL,
    accepted_at   timestamptz NOT NULL DEFAULT now(),
    ip            text,
    user_agent    text,
    UNIQUE (resident_id, rules_version)
);

-- ---------------------------------------------------------------------
-- 6. Permissoes (RF-01): so nas tabelas deste sistema. A instancia pode
--    ser compartilhada com outros projetos, entao nada de REVOKE no
--    schema inteiro.
-- ---------------------------------------------------------------------
DO $$
DECLARE
    t text;
    tabelas text[] := ARRAY[
        'rooms', 'residents', 'devices', 'furniture', 'room_media', 'payments',
        'maintenance_requests', 'complaints', 'notices', 'notice_comments',
        'calendar_events', 'calendar_event_residents', 'laundry_schedules',
        'property_description', 'rental_conditions', 'resident_messages',
        'rules', 'rule_acceptances'
    ];
    publicas text[] := ARRAY[
        'rooms', 'furniture', 'room_media', 'property_description',
        'rental_conditions', 'rules'
    ];
    p record;
BEGIN
    FOREACH t IN ARRAY tabelas LOOP
        IF to_regclass(t) IS NULL THEN
            RAISE NOTICE 'Tabela % nao existe neste schema; ignorada.', t;
            CONTINUE;
        END IF;

        -- Remove todas as politicas antigas (inclusive as USING (true))
        FOR p IN SELECT policyname FROM pg_policies
                  WHERE schemaname = current_schema() AND tablename = t LOOP
            EXECUTE format('DROP POLICY %I ON %I', p.policyname, t);
        END LOOP;

        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('REVOKE ALL ON %I FROM anon', t);
        EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON %I TO authenticated', t);
        EXECUTE format('GRANT ALL ON %I TO service_role', t);

        -- Administrador pode tudo em todas
        EXECUTE format(
            'CREATE POLICY mv_admin_tudo ON %I FOR ALL TO authenticated USING (mv_is_admin()) WITH CHECK (mv_is_admin())', t);

        IF t = ANY (publicas) THEN
            EXECUTE format('GRANT SELECT ON %I TO anon', t);
            EXECUTE format('CREATE POLICY mv_leitura_publica ON %I FOR SELECT TO anon, authenticated USING (true)', t);
        END IF;
    END LOOP;
END $$;

-- rule_acceptances: o navegador so le; quem grava e o servidor
REVOKE INSERT, UPDATE, DELETE ON rule_acceptances FROM authenticated;
CREATE POLICY mv_proprio_ler ON rule_acceptances FOR SELECT TO authenticated
    USING (resident_id = mv_current_resident_id());

-- residents: o proprio cadastro (o trigger protege os campos sensiveis)
CREATE POLICY mv_proprio_ler ON residents FOR SELECT TO authenticated
    USING (auth_id = auth.uid());
CREATE POLICY mv_proprio_criar ON residents FOR INSERT TO authenticated
    WITH CHECK (auth_id = auth.uid());
CREATE POLICY mv_proprio_editar ON residents FOR UPDATE TO authenticated
    USING (auth_id = auth.uid()) WITH CHECK (auth_id = auth.uid());

-- devices: o morador ve, cadastra, edita e apaga os proprios aparelhos
CREATE POLICY mv_proprio_ler ON devices FOR SELECT TO authenticated
    USING (resident_id = mv_current_resident_id());
CREATE POLICY mv_proprio_criar ON devices FOR INSERT TO authenticated
    WITH CHECK (resident_id = mv_current_resident_id());
CREATE POLICY mv_proprio_editar ON devices FOR UPDATE TO authenticated
    USING (resident_id = mv_current_resident_id())
    WITH CHECK (resident_id = mv_current_resident_id());
CREATE POLICY mv_proprio_apagar ON devices FOR DELETE TO authenticated
    USING (resident_id = mv_current_resident_id());

-- payments: so leitura das proprias cobrancas
CREATE POLICY mv_proprio_ler ON payments FOR SELECT TO authenticated
    USING (resident_id = mv_current_resident_id());

-- maintenance_requests: abre e acompanha os proprios chamados
CREATE POLICY mv_proprio_ler ON maintenance_requests FOR SELECT TO authenticated
    USING (requested_by = mv_current_resident_id());
CREATE POLICY mv_proprio_criar ON maintenance_requests FOR INSERT TO authenticated
    WITH CHECK (requested_by = mv_current_resident_id());

-- complaints: abre e acompanha as proprias reclamacoes
CREATE POLICY mv_proprio_ler ON complaints FOR SELECT TO authenticated
    USING (resident_id = mv_current_resident_id());
CREATE POLICY mv_proprio_criar ON complaints FOR INSERT TO authenticated
    WITH CHECK (resident_id = mv_current_resident_id());

-- notices e agenda: todos os logados leem; so admin escreve
CREATE POLICY mv_logado_ler ON notices FOR SELECT TO authenticated USING (true);
CREATE POLICY mv_logado_ler ON calendar_events FOR SELECT TO authenticated USING (true);
CREATE POLICY mv_logado_ler ON calendar_event_residents FOR SELECT TO authenticated USING (true);

-- notice_comments: todos leem; cada um cria, edita e apaga os seus
CREATE POLICY mv_logado_ler ON notice_comments FOR SELECT TO authenticated USING (true);
CREATE POLICY mv_proprio_criar ON notice_comments FOR INSERT TO authenticated
    WITH CHECK (resident_id = mv_current_resident_id());
CREATE POLICY mv_proprio_editar ON notice_comments FOR UPDATE TO authenticated
    USING (resident_id = mv_current_resident_id())
    WITH CHECK (resident_id = mv_current_resident_id());
CREATE POLICY mv_proprio_apagar ON notice_comments FOR DELETE TO authenticated
    USING (resident_id = mv_current_resident_id());

-- laundry_schedules: todos veem a agenda; cada um mexe nos seus horarios
CREATE POLICY mv_logado_ler ON laundry_schedules FOR SELECT TO authenticated USING (true);
CREATE POLICY mv_proprio_criar ON laundry_schedules FOR INSERT TO authenticated
    WITH CHECK (resident_id = mv_current_resident_id());
CREATE POLICY mv_proprio_editar ON laundry_schedules FOR UPDATE TO authenticated
    USING (resident_id = mv_current_resident_id())
    WITH CHECK (resident_id = mv_current_resident_id());
CREATE POLICY mv_proprio_apagar ON laundry_schedules FOR DELETE TO authenticated
    USING (resident_id = mv_current_resident_id());

-- resident_messages: le e marca como lida as proprias mensagens
CREATE POLICY mv_proprio_ler ON resident_messages FOR SELECT TO authenticated
    USING (resident_id = mv_current_resident_id());
CREATE POLICY mv_proprio_editar ON resident_messages FOR UPDATE TO authenticated
    USING (resident_id = mv_current_resident_id())
    WITH CHECK (resident_id = mv_current_resident_id());

-- ---------------------------------------------------------------------
-- 7. Storage do bucket room-media
--    Antes: qualquer pessoa, mesmo sem login, podia apagar ou trocar
--    fotos. Agora: leitura publica, envio por quem esta logado,
--    alteracao e exclusao so pela administracao.
-- ---------------------------------------------------------------------
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_policies
                WHERE schemaname = 'storage' AND tablename = 'objects'
                  AND policyname = 'Public Access'
                  AND qual ILIKE '%room-media%') THEN
        DROP POLICY "Public Access" ON storage.objects;
    END IF;
END $$;

DROP POLICY IF EXISTS mv_room_media_ler ON storage.objects;
DROP POLICY IF EXISTS mv_room_media_enviar ON storage.objects;
DROP POLICY IF EXISTS mv_room_media_admin ON storage.objects;

CREATE POLICY mv_room_media_ler ON storage.objects FOR SELECT TO anon, authenticated
    USING (bucket_id = 'room-media');
CREATE POLICY mv_room_media_enviar ON storage.objects FOR INSERT TO authenticated
    WITH CHECK (bucket_id = 'room-media'
                AND (storage.foldername(name))[1] = 'profiles'
                AND mv_current_resident_id() IS NOT NULL);
CREATE POLICY mv_room_media_admin ON storage.objects FOR ALL TO authenticated
    USING (bucket_id = 'room-media' AND mv_is_admin())
    WITH CHECK (bucket_id = 'room-media' AND mv_is_admin());

COMMIT;

-- =====================================================================
-- DEPOIS DE RODAR: publique o regulamento vigente (uma vez por versao).
-- Copie o texto final, ja sem nenhum [definir], e rode:
--
--   INSERT INTO rules (version, title, content, is_current)
--   VALUES ('2.0', 'Regulamento MoronaVila', $texto$ ...texto completo... $texto$, false);
--   UPDATE rules SET is_current = false WHERE is_current;
--   UPDATE rules SET is_current = true  WHERE version = '2.0';
--
-- O cadastro so registra aceite quando existe uma versao vigente.
--
-- IMPORTANTE (Authentication > Sign In / Providers > Email): mantenha
-- "Confirm email" LIGADO. O vinculo automatico de login a cadastro
-- (mv_claim_resident) confia no e-mail confirmado.
-- =====================================================================
