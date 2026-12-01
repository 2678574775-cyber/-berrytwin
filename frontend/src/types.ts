import contractJson from "../../shared/contract.json";

export const CONTRACT = contractJson;

export type SensorKey = keyof typeof contractJson.sensors;
export type DeviceId = keyof typeof contractJson.devices;
export type PresetId = keyof typeof contractJson.demo_presets;
export type GrowthStage = (typeof contractJson.growth_stages)[number];
export type WeatherMode = "sunny" | "rainy" | "snow" | "heatwave" | "night";
export type RealRegionKey = "dandong" | "changfeng" | "wuhan" | "yantai";

export type SensorData = Record<SensorKey, number>;
export type SensorHistory = Record<SensorKey, number[]>;
export type DeviceStates = Record<DeviceId, string>;

export type ApprovalStatus = "PENDING" | "APPROVED" | "REJECTED";

export interface ApprovalTicket {
  approval_id: string;
  device_id: DeviceId;
  device_label: string;
  action: string;
  reason: string;
  risk_warning: string;
  status: ApprovalStatus;
  created_at: string;
  resolved_at?: string;
  resolved_by?: string;
  sensors_snapshot: SensorData;
}

export type LogLevel = "info" | "auto" | "guardrail" | "human" | "alert";

export interface LogEntry {
  id: string;
  time: string;
  tag: string;
  level: LogLevel;
  message: string;
}

export interface AgronomyMetrics {
  vpd_kpa: number;
  vpd_status: string;
  dew_point_c: number;
  dew_margin_c: number;
  condensation_risk: string;
  dli_mol: number;
  dli_target_mol: number;
  dli_progress_pct: number;
  ec_ms: number;
  ph: number;
  power_kw: number;
  daily_kwh: number;
  daily_cost_cny: number;
}

export interface RealWeatherInfo {
  region_key: RealRegionKey;
  region_name: string;
  source: string;
  observed_at: string;
  temperature_c: number;
  humidity_pct: number;
  wind_speed_kmh: number;
  solar_radiation_wm2: number;
  estimated_outdoor_lux: number;
  condition: string;
  mapped_weather_mode: WeatherMode;
  forecast_24h_min_c: number;
  forecast_24h_max_c: number;
  forecast_24h_rain_prob_pct: number;
  summary: string;
}

export interface ChatActionBadge {
  device_id: DeviceId;
  device_label: string;
  action: string;
  status: "EXECUTED" | "NEED_HUMAN_APPROVAL";
  approval_id?: string;
  risk_warning?: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  time: string;
  provider_label?: string;
  actions?: ChatActionBadge[];
}

export interface PesticideLock {
  active: boolean;
  disease: string;
  pesticide: string;
  interval_days: number;
  remaining_days: number;
  applied_at: string;
  unlock_date: string;
}

export interface VisualMetrics {
  green_ratio: number;
  red_ratio: number;
  white_on_green_ratio: number;
  brown_spot_ratio: number;
  brightness: number;
  width: number;
  height: number;
}

export interface DiagnosisAnalyzeResult {
  accepted: boolean;
  disease_suspected: string | null;
  confidence: number;
  visual_summary: string;
  reply: string;
  questions: string[];
  provider: string;
  provider_label: string;
}

export interface DiagnosisConfirmResult {
  confirmed: boolean;
  disease: string;
  recommended_pesticide: string | null;
  interval_days: number;
  reply: string;
  actions: ChatActionBadge[];
  provider: string;
  provider_label: string;
}

export interface MarketingPost {
  post_id: string;
  platform: "xiaohongshu" | "douyin" | "ecommerce";
  platform_label: string;
  sale_mode: "spot" | "preorder";
  requested_sale_mode: "spot" | "preorder";
  content: string;
  spot_blocked: boolean;
  sanitized_words: string[];
  status: "DRAFT" | "PUBLISHED";
  created_at: string;
  published_at: string | null;
  trace_batch_id: string;
}

export interface TracePassport {
  batch_id: string;
  greenhouse_name: string;
  growth_stage: GrowthStage;
  telemetry_source: "simulation" | "hardware";
  sensors: SensorData;
  agronomy: AgronomyMetrics;
  real_weather?: RealWeatherInfo | null;
  pesticide_lock?: PesticideLock | null;
  guardrail_blocks_count: number;
  agentarts_connected: boolean;
  published_posts: MarketingPost[];
  trace_verified: boolean;
  updated_at: string;
}

export interface GreenhouseSnapshot {
  growth_stage: GrowthStage;
  sensors: SensorData;
  history: SensorHistory;
  devices: DeviceStates;
  approvals: ApprovalTicket[];
  logs: LogEntry[];
  mode: "mock" | "live";
  backend_url: string;
  weather_mode: WeatherMode;
  weather_forecast?: string;
  real_weather?: RealWeatherInfo | null;
  agronomy: AgronomyMetrics;
  telemetry_source: "simulation" | "hardware";
  hardware_source_id?: string | null;
  ai_autopilot: boolean;
  agentarts_connected?: boolean;
  publish_webhook_connected?: boolean;
  pesticide_lock?: PesticideLock | null;
  trace_batch_id?: string;
  marketing_posts?: MarketingPost[];
  outdoor_temp: number;
  active_preset: PresetId | null;
  mock_weather_forecast?: string;
}

export const STAGE_OPTIMAL_RANGES: Record<
  string,
  Record<SensorKey, [number, number]>
> = {
  缓苗期: {
    temperature: [20, 26],
    humidity: [75, 85],
    light_intensity: [12000, 22000],
    co2: [600, 900],
    soil_moisture: [70, 80],
  },
  现蕾开花期: {
    temperature: [18, 24],
    humidity: [55, 70],
    light_intensity: [15000, 28000],
    co2: [700, 1000],
    soil_moisture: [62, 74],
  },
  果实膨大期: {
    temperature: [18, 25],
    humidity: [55, 70],
    light_intensity: [18000, 32000],
    co2: [800, 1100],
    soil_moisture: [65, 78],
  },
  成熟采收期: {
    temperature: [16, 22],
    humidity: [50, 65],
    light_intensity: [18000, 35000],
    co2: [700, 1000],
    soil_moisture: [58, 70],
  },
};
