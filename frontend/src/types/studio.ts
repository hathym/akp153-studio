export interface ActionTypeMeta {
  id: string;
  label: string;
  category: string;
}

export interface ProfileTemplateMeta {
  id: string;
  name: string;
  description: string;
}

export interface SlotStyle {
  title: string;
  subtitle: string;
  icon: string;
  image: string;
  bg: string;
  bg2: string;
  accent: string;
  fg: string;
  border: boolean;
  font_size?: 'sm' | 'md' | 'lg';
  text_align?: 'top' | 'middle' | 'bottom';
  show_title?: boolean;
  icon_scale?: number;
  emoji?: string;
}

export interface MultiStep {
  type: string;
  params: Record<string, unknown>;
  delay_ms: number;
}

export interface SlotAction {
  type: string;
  params: Record<string, unknown>;
}

export interface SlotConfig {
  action: SlotAction;
  style: SlotStyle;
  toggle_enabled: boolean;
  style_on: SlotStyle;
  action_on: SlotAction;
  long_press_enabled?: boolean;
  long_press_ms?: number;
  action_long?: SlotAction;
  folder_slots?: Record<string, SlotConfig>;
  folder_name?: string;
}

export interface DeckPage {
  id: string;
  name: string;
  slots: Record<string, SlotConfig>;
}

export interface DeckProfile {
  id: string;
  name: string;
  app_match: string;
  pages: DeckPage[];
}

export interface LlmConfig {
  base_url: string;
  api_key: string;
  model: string;
  vision_model: string;
  temperature: number;
  max_tokens: number;
  system_prompt: string;
}

export interface LlmTestResult {
  ok: boolean;
  models: string[];
  count?: number;
  error?: string;
}

export interface ObsConfig {
  host: string;
  port: number;
  password: string;
  tally_enabled?: boolean;
}

export interface ObsTallyState {
  connected: boolean;
  recording: boolean;
  streaming: boolean;
  current_scene: string;
  muted_inputs: string[];
  known_audio_inputs?: string[];
  chapter_count?: number;
}

export interface AudioSession {
  process: string;
  volume: number;
  muted: boolean;
}

export interface CompanionNetworkInfo {
  lan_ip: string;
  port: number;
  lan_enabled: boolean;
  companion_url: string;
  qr_svg: string;
}

export interface ObsInfo {
  connected: boolean;
  error?: string;
  obs_version?: string;
  ws_version?: string;
  current_scene?: string;
  scenes?: string[];
  inputs?: string[];
  recording?: boolean;
  streaming?: boolean;
}

export interface AudioDevice {
  id: string;
  name: string;
  is_default: boolean;
}

export interface IconPackItem {
  ref: string;
  name: string;
  url: string;
}

export interface IconPack {
  id: string;
  name: string;
  author: string;
  source: 'studio' | 'ajazz' | string;
  count: number;
  icons: IconPackItem[];
}

export interface FolderBreadcrumb {
  depth: number;
  name: string;
}

export interface StudioConfig {
  version: number;
  brightness: number;
  sleep_timeout_min: number;
  auto_switch: boolean;
  wallpaper?: string;
  screensaver?: string;
  preferred_device_serial?: string;
  lan_access?: boolean;
  open_in_browser?: boolean;
  obs?: ObsConfig;
  llm?: LlmConfig;
  active_profile_id: string;
  profiles: DeckProfile[];
}

export interface DeviceInfo {
  name: string;
  serial: string;
  vid?: string;
  pid?: string;
  protocol_version?: number;
  [key: string]: unknown;
}

export interface DeviceStatus {
  connected: boolean;
  asleep: boolean;
  info: DeviceInfo | null;
  error: string;
  brightness: number;
  available_devices?: DeviceInfo[];
}

export interface LogEntry {
  ts: string;
  level: 'ok' | 'info' | 'warn' | 'error' | string;
  message: string;
}

export interface StudioMeta {
  action_types: ActionTypeMeta[];
  builtin_icons: string[];
  profile_templates?: ProfileTemplateMeta[];
}

export interface StudioState {
  device: DeviceStatus;
  config: StudioConfig;
  active_profile_id: string;
  active_page_index: number;
  active_page_id: string;
  active_slots?: Record<string, SlotConfig>;
  folder_breadcrumbs?: FolderBreadcrumb[];
  previews: Record<string, string>;
  toggles: Record<string, boolean>;
  pressed: number[];
  logs: LogEntry[];
  icons: string[];
  icon_packs?: IconPack[];
  start_with_windows?: boolean;
  obs_tally?: ObsTallyState;
  meta: StudioMeta;
}

export type WsStatus = 'online' | 'reconnecting' | 'offline';
