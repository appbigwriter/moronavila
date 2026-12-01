-- =====================================================================
-- Remove as colunas do softphone de residents (US-084)
-- =====================================================================
-- NAO APLICADA. Depende de 20261125_fase1_01 (view residents_directory) e de
-- 20261202_12_unidades_ramal.sql, que leva o ramal para rooms.ramal.
--
-- O softphone saiu do sistema (US-079). O ramal passa a ser da unidade
-- (rooms.ramal). Antes de aplicar, confira se algum ramal de morador que nao
-- foi copiado pela migracao 12 (morador com ramal diferente do colega de
-- unidade) precisa ser digitado na tela Unidades:
--
--   SELECT r.name, x.softphone_extension
--     FROM residents x JOIN rooms r ON r.id = x.room_id
--    WHERE coalesce(x.softphone_extension, '') <> '' AND r.ramal IS DISTINCT FROM x.softphone_extension;
--
-- Os dados das tres colunas sao apagados. Faca backup antes.
-- =====================================================================

-- 1. A view do diretorio deixa de expor o ramal do morador
DROP VIEW IF EXISTS residents_directory;
CREATE VIEW residents_directory AS
SELECT id, name, photo_url, instagram, room_id, bed_identifier,
       role, status, unit_role, entry_date
  FROM residents
 WHERE auth.uid() IS NOT NULL
   AND (role = 'Administrador' OR mv_ocupa_vaga(status, role));
REVOKE ALL ON residents_directory FROM PUBLIC, anon;
GRANT SELECT ON residents_directory TO authenticated;

-- 2. Colunas
ALTER TABLE residents DROP COLUMN IF EXISTS softphone_extension;
ALTER TABLE residents DROP COLUMN IF EXISTS softphone_enabled;
ALTER TABLE residents DROP COLUMN IF EXISTS softphone_display_name;
