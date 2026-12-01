export enum RoomType {
  BEDROOM = 'Quarto',
  SUITE = 'Suíte',
  STUDIO = 'Studio',
  APARTMENT = 'Apartamento',
  KITCHEN = 'Cozinha',
  LIVING_ROOM = 'Sala de Estar',
  BATHROOM = 'Banheiro',
  LAUNDRY = 'Lavanderia',
  BALCONY = 'Varanda',
  OTHER = 'Outro',
  COMMON_AREA = 'Área Comum'
}

export enum PaymentStatus {
  PAID = 'Pago',
  PENDING = 'Pendente',
  OVERDUE = 'Atrasado'
}

export enum MaintenanceStatus {
  OPEN = 'Aberto',
  IN_PROGRESS = 'Em Andamento',
  RESOLVED = 'Resolvido'
}

export enum UserRole {
  ADMIN = 'Administrador',
  RESIDENT = 'Morador'
}

export interface Furniture {
  id: string;
  room_id?: string;
  name: string;
  description?: string;
  condition: 'Novo' | 'Bom' | 'Regular' | 'Ruim';
  purchase_date?: string;
  serial_number?: string;
}

export interface Resident {
  id: string;
  auth_id?: string;
  unit_role?: 'principal' | 'segundo' | null;
  /** So no cadastro: versao do regulamento aceita (nao e coluna de residents) */
  rules_version?: string | null;
  /** So no cadastro: codigo do convite do segundo morador (link do e-mail) */
  convite_codigo?: string | null;
  name: string;
  email: string;
  phone: string;
  birth_date?: string;
  entry_date: string;
  origin_address?: string; // Endereço anterior
  work_address?: string;   // Endereço de trabalho (empresa)
  photo_url?: string;
  instagram?: string;
  facebook?: string;
  document_front_url?: string;
  document_back_url?: string;
  document_urls?: string[];
  desired_room_type?: string;
  password?: string;
  mac_address?: string;
  mac_address_pc?: string;
  room_id?: string;
  role: UserRole;
  status: string; // 'Ativo', 'Inativo', 'Candidato'
  habilitado?: boolean;
  motivo_bloqueio?: string;
  internet_active: boolean;
  internet_renewal_date?: string;
  rent_value?: number;
  cleaning_fee?: number;
  extras_value?: number;
  bed_identifier?: string;
  asaas_customer_id?: string | null;
  autocadastro_rede?: boolean;
  data_aviso_saida?: string | null;
  data_saida?: string | null;
  biometria_status?: 'ausente' | 'pendente' | 'aprovada' | 'reprovada';
  biometria_foto_path?: string | null;
  
  // Novos campos para Prospecção/Pré-cadastro
  cpf?: string;
  rg?: string;
  family_address?: string;
  emergency_contact_name?: string;
  emergency_contact_phone?: string;
  occupation?: string;
  company?: string;
  university?: string;
  course?: string;
}

export type ResidentMessageChannel = 'note' | 'voice' | 'package';

export type ResidentMessageCategory =
  | 'payment'
  | 'maintenance'
  | 'cleaning'
  | 'admin'
  | 'internet'
  | 'softphone'
  | 'package'
  | 'voice'
  | 'general';

export interface ResidentMessage {
  id: string;
  resident_id: string;
  channel: ResidentMessageChannel;
  category: ResidentMessageCategory;
  title: string;
  body: string;
  created_at: string;
  read_at?: string | null;
  resolved_at?: string | null;
  related_entity_type?: string | null;
  related_entity_id?: string | null;
  metadata?: Record<string, any> | null;
}

export interface Device {
  id: string;
  resident_id: string | null;
  visitor_id?: string | null;
  device_type: 'Celular' | 'Computador' | 'Tablet' | 'TV' | 'Console' | 'Outro';
  mac_address: string;
  ip_address?: string;
  connected_time?: string;
  bandwidth_usage?: number;
  /** Trafego do mes em bytes, informado pelo roteador (telemetria) */
  bytes_mes?: number;
  ultimo_contato?: string | null;
  origem?: 'manual' | 'autocadastro' | 'admin' | 'visitante';
  motivo_bloqueio?: string | null;
  status: 'Pendente' | 'Ativo' | 'Bloqueado';
  created_at: string;
}

export interface RoomMedia {
  id: string;
  room_id?: string;
  url: string;
  type: 'image' | 'video';
  storage_path?: string;
  is_marketing?: boolean;
}

export interface Room {
  id: string;
  name: string;
  type: RoomType;
  capacity: number;
  furniture: Furniture[];
  residents?: Resident[];
  media: RoomMedia[];
  description?: string;
  rent_value: number;
  /** Preco da unidade para 1 e para 2 moradores (cobranca mensal) */
  price_one?: number | null;
  price_two?: number | null;
  /** Ramal da unidade (dado da unidade, nao do morador) */
  ramal?: string | null;
  cleaning_fee?: number;
  extras_value?: number;
  
  // Novos campos para Prospecção
  is_common_area: boolean;
  is_blocked_for_repairs: boolean;
  availability_status: 'Disponível' | 'Ocupado' | 'Indisponível' | 'Finalizando reparos' | 'Em desocupação até' | string;
}

export interface Payment {
  id: string;
  resident_id: string;
  amount: number;
  due_date: string;
  payment_date?: string;
  status: PaymentStatus;
  description: string;
  month: string;
  type?: string;
  external_id?: string;
  pix_qr_code?: string;
  pix_copy_paste?: string;
  billing_type?: string;
  expiration_date?: string;
}

export interface MaintenanceRequest {
  id: string;
  title: string;
  description: string;
  room_id: string;
  requested_by?: string;
  status: MaintenanceStatus;
  created_at: string;
  cost?: number;
  photo_url?: string;
}

export interface Complaint {
  id: string;
  resident_id: string;
  title: string;
  description: string;
  created_at: string;
  is_anonymous: boolean;
  status: string;
}

export interface LaundrySchedule {
  id: string;
  resident_id: string;
  date: string;
  start_time: string;
  end_time: string;
  status: 'Agendado' | 'Concluído' | 'Cancelado';
  created_at?: string;
}

export interface NoticeComment {
  id: string;
  notice_id: string;
  resident_id: string;
  text: string;
  created_at: string;
}

export interface Notice {
  id: string;
  title: string;
  content: string;
  category: 'Importante' | 'Regra' | 'Evento' | 'Geral';
  author_id: string;
  created_at: string;
  is_pinned: boolean;
  is_general: boolean;
  notice_comments?: NoticeComment[];
}

export interface CalendarEvent {
  id: string;
  title: string;
  description?: string;
  date: string;
  start_time?: string;
  end_time?: string;
  location?: string;
  type: 'Limpeza' | 'Reunião' | 'Festa' | 'Manutenção' | 'Outro';
  residentIds: string[];
}

export interface InternetConfig {
  provider: string;
  plan: string;
  password?: string;
  monthlyCost: number;
  dueDate: number;
}

export interface PropertyDescription {
  id: string;
  main_text: string;
  main_media: string[]; // URLs de imagem/vídeo principal
  gallery_media: string[]; // URLs da galeria geral
  rooms_text: string;
  location_text: string;
  location_media: string[];
  amenities_text: string;
  amenities_media: string[];
  rules_text: string; // Código de conduta
  updated_at?: string;
}

export interface RentalConditions {
  id: string;
  property_id?: string;
  deposit_months: number; // Qtd meses de calção
  cleaning_fee_fixed: number;
  pro_rata_enabled: boolean;
  rules_summary: string; // Resumo das regras de aluguel
  calculation_instructions: string; // Texto instrutivo no form
  updated_at?: string;
}
