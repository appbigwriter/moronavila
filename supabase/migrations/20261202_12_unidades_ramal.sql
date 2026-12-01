-- =====================================================================
-- Unidades: ramal por unidade (US-028)
-- =====================================================================
-- NAO APLICADA. Depende de 20261125_fase1_01 (rooms com price_one e price_two).
-- O ramal passa a ser dado da unidade, nao do morador (ver US-084).
-- Nenhum preco e definido aqui: price_one e price_two seguem os que o
-- administrador cadastra na tela Unidades.
-- =====================================================================

ALTER TABLE rooms ADD COLUMN IF NOT EXISTS ramal text;

-- O ramal nao se repete entre unidades
CREATE UNIQUE INDEX IF NOT EXISTS rooms_ramal_unico ON rooms (ramal) WHERE ramal IS NOT NULL AND ramal <> '';

-- Quem ja tinha ramal no cadastro do morador leva o ramal para a unidade
-- (so quando a unidade ainda nao tem ramal e o morador e o unico a ter um naquela unidade)
UPDATE rooms r
   SET ramal = x.ext
  FROM (
      SELECT room_id, max(softphone_extension) AS ext
        FROM residents
       WHERE room_id IS NOT NULL AND coalesce(softphone_extension, '') <> ''
       GROUP BY room_id
      HAVING count(DISTINCT softphone_extension) = 1
  ) x
 WHERE r.id = x.room_id AND r.ramal IS NULL
   AND NOT EXISTS (SELECT 1 FROM rooms o WHERE o.ramal = x.ext);
