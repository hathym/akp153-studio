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
  condition?: string;
  operator?: string;
  variable?: string;
  compare?: string;
  continue_on_error?: boolean;
}

export interface SlotAction {
  type: string;
  params: Record<string, unknown>;
}

export interface ButtonWidget {
  id: string;
  kind: string;
  layout: 'badge' | 'progress_bar' | 'subtitle' | 'ring' | 'background' | 'full';
  enabled?: boolean;
  position?: string;
  color?: string;
  opacity?: number;
  font_size?: number;
  refresh?: number;
  x?: number;
  y?: number;
  maximum?: number;
  warning?: number;
  critical?: number;
  warning_color?: string;
  critical_color?: string;
  city?: string;
  unit?: string;
  timezone?: string;
  label?: string;
  text?: string;
  name?: string;
  input?: string;
  duration_sec?: number;
  code?: string;
  interval_sec?: number;
  counter?: boolean;
  follow_press?: boolean;
}

export interface SlotConfig {
  widgets?: ButtonWidget[];
  shortcut?: string;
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

export interface ProfileSchedule {
  time: string;
  days: number[];
  enabled?: boolean;
}

export interface DeckProfile {
  schedules?: ProfileSchedule[];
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

export interface PluginActionStateDef {
  image: string;
  title: string;
  show_title: boolean;
  title_color: string;
  title_alignment: string;
}

export interface PluginActionDef {
  uuid: string;
  name: string;
  tooltip: string;
  icon: string;
  icon_url: string;
  property_inspector_path: string;
  controllers: string[];
  supports_keypad: boolean;
  visible_in_actions_list: boolean;
  user_title_enabled: boolean;
  disable_automatic_states: boolean;
  states: PluginActionStateDef[];
}

export interface InstalledPlugin {
  id: string;
  uuid: string;
  name: string;
  description: string;
  author: string;
  version: string;
  category: string;
  icon_url: string;
  sdk_version: number;
  code_path: string;
  runtime_kind: 'nodejs' | 'native' | 'html' | 'unsupported' | string;
  nodejs_version: string;
  os_platforms: string[];
  warnings: string[];
  actions: PluginActionDef[];
  enabled: boolean;
  auto_start: boolean;
  source: string;
  status: 'stopped' | 'starting' | 'running' | 'crashed' | 'error' | 'unsupported' | string;
  connected: boolean;
  pid: number | null;
  last_error: string;
}

export interface PluginNodeRuntime {
  available: boolean;
  executable: string;
  version: string;
  major: number;
  managed: boolean;
}

export interface PluginsState {
  plugins: InstalledPlugin[];
  runtime: {
    node: PluginNodeRuntime;
    svg_supported: boolean;
    ws_port: number;
  };
}

export interface ExternalPluginCandidate {
  id: string;
  uuid: string;
  name: string;
  author: string;
  version: string;
  runtime_kind: string;
  source: string;
  path: string;
  already_installed: boolean;
  actions_count: number;
}

export interface PluginLogEntry {
  ts: string;
  stream: string;
  message: string;
}

export interface PluginPiBootstrap {
  ok: boolean;
  port: number;
  uuid: string;
  register_event: string;
  info: Record<string, unknown>;
  action_info: Record<string, unknown>;
}

export interface OpenActionCatalogItem {
  id: string;
  name: string;
  author: string;
  description: string;
  repository: string;
  download_url: string;
  icon_url: string;
  installed: boolean;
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
  companion_token?: string;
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

export interface SupportStatus {
  setup_complete: boolean;
  automatic: boolean;
  current: string;
  latest: string;
  checked_at: number;
  available: boolean;
  url: string;
}

export interface DiagnosticReport {
  version: string;
  platform: string;
  packaged: boolean;
  python: string;
  usb: string;
  detected: number;
  protocol: number | null;
  obs: 'off' | 'disconnected' | 'connected';
  plugins: { installed: number; running: number; errors: number };
  node_major: number;
  companion: boolean;
  recent_errors: number;
}

export interface StudioMeta {
  local_admin?: boolean;
  native_shortcuts?: boolean;
  action_types: ActionTypeMeta[];
  builtin_icons: string[];
  profile_templates?: ProfileTemplateMeta[];
}

export interface StudioState {
  variables?: Record<string, string>;
  device: DeviceStatus;
  config: StudioConfig;
  active_profile_id: string;
  active_page_index: number;
  active_page_id: string;
  folder_path: number[];
  recovery_notice?: string;
  active_slots?: Record<string, SlotConfig>;
  folder_breadcrumbs?: FolderBreadcrumb[];
  live_display?: string | null;
  previews: Record<string, string>;
  toggles: Record<string, boolean>;
  pressed: number[];
  logs: LogEntry[];
  icons: string[];
  icon_packs?: IconPack[];
  start_with_windows?: boolean;
  obs_tally?: ObsTallyState;
  plugins_state?: PluginsState;
  meta: StudioMeta;
}

export type WsStatus = 'online' | 'reconnecting' | 'offline';
