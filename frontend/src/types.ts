import contractJson from "../../shared/contract.json";

export const CONTRACT = contractJson;

export type SensorKey = keyof typeof contractJson.sensors;
export type DeviceId = keyof typeof contractJson.devices;
export type PresetId = keyof typeof contractJson.demo_presets;
export type GrowthStage = (typeof contractJson.growth_stages)[number];
export type WeatherMode = "sunny" | "rainy" | "snow" | "heatwave" | "night";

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
  ai_autopilot: boolean;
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
