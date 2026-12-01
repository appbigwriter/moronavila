-- Esboço mínimo do que a fase 1 do banco cria (só para o teste descartável). Roles do Supabase: service_role também.
CREATE ROLE service_role;
CREATE ROLE anon; CREATE ROLE authenticated;
CREATE TABLE rooms (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), is_common_area boolean, cleaning_fee numeric, is_blocked_for_repairs boolean);
CREATE TABLE residents (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), room_id uuid, status text, role text, unit_role text, cleaning_fee numeric, entry_date date, exit_date date);
CREATE FUNCTION mv_is_admin() RETURNS boolean LANGUAGE sql AS 'select true';
CREATE FUNCTION mv_current_resident_id() RETURNS uuid LANGUAGE sql AS 'select null::uuid';
CREATE FUNCTION mv_is_server() RETURNS boolean LANGUAGE sql AS 'select true';
CREATE FUNCTION mv_ocupa_vaga(text,text) RETURNS boolean LANGUAGE sql AS 'select true';
