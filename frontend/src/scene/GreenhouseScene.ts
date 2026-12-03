import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { CSS2DObject, CSS2DRenderer } from "three/examples/jsm/renderers/CSS2DRenderer.js";
import { CONTRACT, DeviceStates, GreenhouseSnapshot, WeatherMode } from "../types";

export type CameraPreset = "overview" | "iso" | "interior" | "roof" | "utility";

const MODEL_URL = "/models/berrytwin_greenhouse.glb?v=20261130-v2";

const CAMERA_PRESETS: Record<
  CameraPreset,
  { pos: [number, number, number]; target: [number, number, number] }
> = {
  overview: { pos: [22.0, 12.8, 22.5], target: [-0.8, 1.3, -1.5] },
  iso: { pos: [11.2, 6.4, 12.2], target: [0, 1.5, 0] },
  interior: { pos: [0.0, 1.72, 5.1], target: [0, 1.25, -2.5] },
  roof: { pos: [-9.8, 7.6, -10.2], target: [0, 2.4, 0] },
  utility: { pos: [-6.4, 3.6, -8.8], target: [-1.6, 1.3, -4.8] },
};

const ATMOSPHERE_PALETTES: Record<
  WeatherMode,
  {
    zenith: number;
    horizon: number;
    ground: number;
    fog: number;
    fogDensity: number;
    sun: number;
    hemiSky: number;
    hemiGround: number;
    exposure: number;
  }
> = {
  sunny: {
    zenith: 0x1b4f9c,
    horizon: 0xa2cde8,
    ground: 0x3a5240,
    fog: 0x93bdd9,
    fogDensity: 0.004,
    sun: 0xfff7e6,
    hemiSky: 0xe0f2fe,
    hemiGround: 0x364f39,
    exposure: 1.12,
  },
  heatwave: {
    zenith: 0x2563a8,
    horizon: 0xf2c99e,
    ground: 0x4c4230,
    fog: 0xd8b896,
    fogDensity: 0.0046,
    sun: 0xffd08a,
    hemiSky: 0xffedd5,
    hemiGround: 0x4a3f2f,
    exposure: 1.18,
  },
  rainy: {
    zenith: 0x26374b,
    horizon: 0x627890,
    ground: 0x243038,
    fog: 0x52677d,
    fogDensity: 0.0068,
    sun: 0xcbd5e1,
    hemiSky: 0x94a3b8,
    hemiGround: 0x273633,
    exposure: 0.98,
  },
  snow: {
    zenith: 0x1b2f4d,
    horizon: 0x7b9cbb,
    ground: 0x2b3e50,
    fog: 0x6988a8,
    fogDensity: 0.006,
    sun: 0xdbeafe,
    hemiSky: 0xbfdbfe,
    hemiGround: 0x334155,
    exposure: 1.04,
  },
  night: {
    zenith: 0x050a14,
    horizon: 0x12233d,
    ground: 0x080f18,
    fog: 0x0b1628,
    fogDensity: 0.0052,
    sun: 0x7c97b8,
    hemiSky: 0x334e70,
    hemiGround: 0x0f172a,
    exposure: 0.95,
  },
};

function createSignCanvasTexture(): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = 1024;
  canvas.height = 512;
  const ctx = canvas.getContext("2d")!;

  const grad = ctx.createLinearGradient(0, 0, 1024, 512);
  grad.addColorStop(0, "#0b1929");
  grad.addColorStop(1, "#0f2933");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 1024, 512);

  // Subtle accent bar
  ctx.fillStyle = "#10b981";
  ctx.fillRect(42, 48, 12, 416);

  ctx.fillStyle = "#6ee7b7";
  ctx.font = "bold 34px 'PingFang SC', 'Microsoft YaHei', sans-serif";
  ctx.fillText("HUAWEI CLOUD · AGENTARTS", 82, 102);

  ctx.fillStyle = "#ffffff";
  ctx.font = "bold 86px 'PingFang SC', 'Microsoft YaHei', sans-serif";
  ctx.fillText("莓智控 · BerryTwin", 82, 224);

  ctx.fillStyle = "#cbd5e1";
  ctx.font = "600 42px 'PingFang SC', 'Microsoft YaHei', sans-serif";
  ctx.fillText("01号 文洛式设施草莓智慧温室", 82, 315);

  ctx.fillStyle = "#38bdf8";
  ctx.font = "500 30px 'PingFang SC', 'Microsoft YaHei', sans-serif";
  ctx.fillText("数字孪生闭环调控  |  物理级防幻觉安全护栏", 82, 405);

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.flipY = false;
  tex.anisotropy = 4;
  return tex;
}

function createCabinetCanvasTexture(): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 384;
  const ctx = canvas.getContext("2d")!;

  ctx.fillStyle = "#06121d";
  ctx.fillRect(0, 0, 512, 384);

  ctx.fillStyle = "#0ea5e9";
  ctx.fillRect(0, 0, 512, 54);
  ctx.fillStyle = "#fff";
  ctx.font = "bold 24px sans-serif";
  ctx.fillText("BerryTwin IoT PLC  ONLINE", 20, 36);

  ctx.fillStyle = "#10b981";
  ctx.font = "bold 28px monospace";
  ctx.fillText("TEMP  21.5 C    HUM  62%", 28, 122);
  ctx.fillStyle = "#38bdf8";
  ctx.fillText("LUX  18000     CO2  820", 28, 178);
  ctx.fillStyle = "#f59e0b";
  ctx.fillText("GUARDRAIL: ACTIVE", 28, 246);

  // Mini bar graph
  const bars = [120, 175, 140, 210, 165, 225, 195];
  bars.forEach((h, i) => {
    ctx.fillStyle = i % 2 === 0 ? "#10b981" : "#38bdf8";
    ctx.fillRect(32 + i * 64, 360 - h * 0.4, 42, h * 0.4);
  });

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.flipY = false;
  return tex;
}

export class GreenhouseScene {
  private container: HTMLElement;
  private renderer: THREE.WebGLRenderer;
  private labelRenderer: CSS2DRenderer;
  private scene: THREE.Scene;
  private camera: THREE.PerspectiveCamera;
  private controls: OrbitControls;
  private clock = new THREE.Clock();
  private rafId = 0;

  private sunLight: THREE.DirectionalLight;
  private hemiLight: THREE.HemisphereLight;
  private weatherMode: WeatherMode = "sunny";
  private labelsVisible = true;
  private skyUniforms: {
    uZenithColor: { value: THREE.Color };
    uHorizonColor: { value: THREE.Color };
    uGroundColor: { value: THREE.Color };
  } | null = null;

  // Contract-bound 3D objects & materials
  private growLightMat: THREE.MeshStandardMaterial | null = null;
  private heaterCoilMat: THREE.MeshStandardMaterial | null = null;
  private dripLedMat: THREE.MeshStandardMaterial | null = null;
  private villageWindowMat: THREE.MeshStandardMaterial | null = null;
  private lampGlowMat: THREE.MeshStandardMaterial | null = null;
  private fanBlades: THREE.Object3D[] = [];
  private roofVents: { obj: THREE.Object3D; targetRad: number }[] = [];

  // Dynamic visual effects
  private growLights: THREE.PointLight[] = [];
  private heaterLights: THREE.PointLight[] = [];
  private dropletPoints: THREE.Points | null = null;
  private airflowPoints: THREE.Points | null = null;
  private rainLines: THREE.LineSegments | null = null;
  private snowPoints: THREE.Points | null = null;

  // 3D CSS2D floating telemetry badges
  private labelGroup = new THREE.Group();
  private hubLabelEl!: HTMLDivElement;
  private soilLabelEl!: HTMLDivElement;
  private ventLabelEl!: HTMLDivElement;

  private fanSpeed = 0;
  private deviceStates: DeviceStates = {
    grow_light: "OFF",
    exhaust_fan: "OFF",
    roof_vent: "CLOSED",
    drip_pump: "OFF",
    heater: "OFF",
  };

  private camTransition = {
    active: false,
    pos: new THREE.Vector3(),
    target: new THREE.Vector3(),
  };

  private onLoadStatus?: (status: "loading" | "ready" | "error", msg?: string) => void;

  constructor(
    container: HTMLElement,
    onLoadStatus?: (status: "loading" | "ready" | "error", msg?: string) => void
  ) {
    this.container = container;
    this.onLoadStatus = onLoadStatus;

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(ATMOSPHERE_PALETTES.sunny.fog);
    this.scene.fog = new THREE.FogExp2(
      ATMOSPHERE_PALETTES.sunny.fog,
      ATMOSPHERE_PALETTES.sunny.fogDensity
    );

    const w = container.clientWidth || window.innerWidth;
    const h = container.clientHeight || window.innerHeight;
    this.camera = new THREE.PerspectiveCamera(42, w / h, 0.1, 320);
    this.camera.position.set(...CAMERA_PRESETS.overview.pos);

    this.renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.setSize(w, h);
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = ATMOSPHERE_PALETTES.sunny.exposure;
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    container.appendChild(this.renderer.domElement);

    // CSS2D floating labels layer (pointer-events: none so OrbitControls stays buttery smooth)
    this.labelRenderer = new CSS2DRenderer();
    this.labelRenderer.setSize(w, h);
    this.labelRenderer.domElement.style.position = "absolute";
    this.labelRenderer.domElement.style.inset = "0";
    this.labelRenderer.domElement.style.pointerEvents = "none";
    this.labelRenderer.domElement.style.overflow = "hidden";
    container.appendChild(this.labelRenderer.domElement);

    const pmrem = new THREE.PMREMGenerator(this.renderer);
    this.scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    pmrem.dispose();

    this.hemiLight = new THREE.HemisphereLight(
      ATMOSPHERE_PALETTES.sunny.hemiSky,
      ATMOSPHERE_PALETTES.sunny.hemiGround,
      0.95
    );
    this.scene.add(this.hemiLight);

    this.sunLight = new THREE.DirectionalLight(ATMOSPHERE_PALETTES.sunny.sun, 2.2);
    this.sunLight.position.set(16, 26, 14);
    this.sunLight.castShadow = true;
    this.sunLight.shadow.mapSize.set(2048, 2048);
    this.sunLight.shadow.camera.near = 2;
    this.sunLight.shadow.camera.far = 80;
    this.sunLight.shadow.camera.left = -22;
    this.sunLight.shadow.camera.right = 22;
    this.sunLight.shadow.camera.top = 22;
    this.sunLight.shadow.camera.bottom = -22;
    this.sunLight.shadow.bias = -0.0005;
    this.scene.add(this.sunLight);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.07;
    this.controls.maxPolarAngle = Math.PI * 0.485;
    this.controls.minDistance = 2.5;
    this.controls.maxDistance = 62;
    this.controls.target.set(...CAMERA_PRESETS.overview.target);
    this.controls.addEventListener("start", () => {
      this.camTransition.active = false;
    });

    this.createSkyDome();
    this.applyWeatherAtmosphere("sunny");
    this.createAuxiliaryEffects();
    this.createWeatherSystems();
    this.createFloatingLabels();
    this.loadModel();
    window.addEventListener("resize", this.handleResize);
    this.animate();
  }

  private createSkyDome(): void {
    const pal = ATMOSPHERE_PALETTES.sunny;
    this.skyUniforms = {
      uZenithColor: { value: new THREE.Color(pal.zenith) },
      uHorizonColor: { value: new THREE.Color(pal.horizon) },
      uGroundColor: { value: new THREE.Color(pal.ground) },
    };
    const skyGeo = new THREE.SphereGeometry(125, 32, 20);
    const skyMat = new THREE.ShaderMaterial({
      uniforms: this.skyUniforms,
      side: THREE.BackSide,
      depthWrite: false,
      fog: false,
      vertexShader: `
        varying vec3 vWorldPosition;
        void main() {
          vec4 worldPos = modelMatrix * vec4(position, 1.0);
          vWorldPosition = worldPos.xyz;
          gl_Position = projectionMatrix * viewMatrix * worldPos;
        }
      `,
      fragmentShader: `
        uniform vec3 uZenithColor;
        uniform vec3 uHorizonColor;
        uniform vec3 uGroundColor;
        varying vec3 vWorldPosition;
        void main() {
          float h = normalize(vWorldPosition).y;
          vec3 sky = mix(uHorizonColor, uZenithColor, pow(clamp(h, 0.0, 1.0), 0.55));
          vec3 below = mix(uHorizonColor, uGroundColor, smoothstep(0.0, -0.25, h));
          vec3 col = h >= 0.0 ? sky : below;
          gl_FragColor = vec4(col, 1.0);
        }
      `,
    });
    const skyMesh = new THREE.Mesh(skyGeo, skyMat);
    skyMesh.name = "procedural_sky_dome";
    skyMesh.renderOrder = -10;
    this.scene.add(skyMesh);
  }

  private applyWeatherAtmosphere(mode: WeatherMode): void {
    const pal = ATMOSPHERE_PALETTES[mode] ?? ATMOSPHERE_PALETTES.sunny;
    this.scene.background = new THREE.Color(pal.fog);
    this.scene.fog = new THREE.FogExp2(pal.fog, pal.fogDensity);
    this.sunLight.color.setHex(pal.sun);
    this.hemiLight.color.setHex(pal.hemiSky);
    this.hemiLight.groundColor.setHex(pal.hemiGround);
    this.renderer.toneMappingExposure = pal.exposure;
    if (this.skyUniforms) {
      this.skyUniforms.uZenithColor.value.setHex(pal.zenith);
      this.skyUniforms.uHorizonColor.value.setHex(pal.horizon);
      this.skyUniforms.uGroundColor.value.setHex(pal.ground);
    }
  }

  private createAuxiliaryEffects(): void {
    const rowXs = [-2.95, -1.3, 1.3, 2.95];
    for (const rx of rowXs) {
      const pl = new THREE.PointLight(0xd938ff, 0, 9.5, 1.3);
      pl.position.set(rx, 2.08, 0);
      this.scene.add(pl);
      this.growLights.push(pl);
    }

    const heaterCoords: [number, number, number][] = [
      [2.85, 0.55, -4.65],
      [-2.85, 0.55, 4.65],
    ];
    for (const [hx, hy, hz] of heaterCoords) {
      const hl = new THREE.PointLight(0xff5511, 0, 6.5, 1.4);
      hl.position.set(hx, hy, hz);
      this.scene.add(hl);
      this.heaterLights.push(hl);
    }

    // Drip irrigation droplets
    const dropCount = 240;
    const dropPos = new Float32Array(dropCount * 3);
    for (let i = 0; i < dropCount; i++) {
      const rx = rowXs[i % 4];
      dropPos[i * 3] = rx + (Math.random() - 0.5) * 0.24;
      dropPos[i * 3 + 1] = 0.92 + Math.random() * 0.24;
      dropPos[i * 3 + 2] = (Math.random() - 0.5) * 8.4;
    }
    const dropGeo = new THREE.BufferGeometry();
    dropGeo.setAttribute("position", new THREE.BufferAttribute(dropPos, 3));
    this.dropletPoints = new THREE.Points(
      dropGeo,
      new THREE.PointsMaterial({ color: 0x38bdf8, size: 0.065, transparent: true, opacity: 0.85 })
    );
    this.dropletPoints.visible = false;
    this.scene.add(this.dropletPoints);

    // Exhaust airflow particles
    const airCount = 120;
    const airPos = new Float32Array(airCount * 3);
    for (let i = 0; i < airCount; i++) {
      const fx = i % 2 === 0 ? -2.0 : 2.0;
      const ang = Math.random() * Math.PI * 2;
      const rad = Math.random() * 0.42;
      airPos[i * 3] = fx + Math.cos(ang) * rad;
      airPos[i * 3 + 1] = 1.8 + Math.sin(ang) * rad;
      airPos[i * 3 + 2] = -6.0 - Math.random() * 2.2;
    }
    const airGeo = new THREE.BufferGeometry();
    airGeo.setAttribute("position", new THREE.BufferAttribute(airPos, 3));
    this.airflowPoints = new THREE.Points(
      airGeo,
      new THREE.PointsMaterial({ color: 0xa5f3fc, size: 0.055, transparent: true, opacity: 0.65 })
    );
    this.airflowPoints.visible = false;
    this.scene.add(this.airflowPoints);
  }

  private randomExteriorPos(): [number, number, number] {
    for (let k = 0; k < 8; k++) {
      const x = (Math.random() - 0.5) * 24;
      const z = (Math.random() - 0.5) * 26;
      const y = Math.random() * 11 + 0.5;
      // Keep weather strictly outside the glasshouse envelope
      if (Math.abs(x) > 4.35 || Math.abs(z) > 6.35 || y > 4.45) {
        return [x, y, z];
      }
    }
    return [7.5, 9.0, 7.5];
  }

  private createWeatherSystems(): void {
    // Exterior slanted rain streaks
    const rainCount = 340;
    const rainPos = new Float32Array(rainCount * 6);
    for (let i = 0; i < rainCount; i++) {
      const [x, y, z] = this.randomExteriorPos();
      rainPos[i * 6] = x;
      rainPos[i * 6 + 1] = y;
      rainPos[i * 6 + 2] = z;
      rainPos[i * 6 + 3] = x - 0.07;
      rainPos[i * 6 + 4] = y - 0.45;
      rainPos[i * 6 + 5] = z;
    }
    const rainGeo = new THREE.BufferGeometry();
    rainGeo.setAttribute("position", new THREE.BufferAttribute(rainPos, 3));
    this.rainLines = new THREE.LineSegments(
      rainGeo,
      new THREE.LineBasicMaterial({ color: 0x7dd3fc, transparent: true, opacity: 0.45 })
    );
    this.rainLines.visible = false;
    this.scene.add(this.rainLines);

    // Exterior cold-wave snowflakes
    const snowCount = 360;
    const snowPos = new Float32Array(snowCount * 3);
    for (let i = 0; i < snowCount; i++) {
      const [x, y, z] = this.randomExteriorPos();
      snowPos[i * 3] = x;
      snowPos[i * 3 + 1] = y;
      snowPos[i * 3 + 2] = z;
    }
    const snowGeo = new THREE.BufferGeometry();
    snowGeo.setAttribute("position", new THREE.BufferAttribute(snowPos, 3));
    this.snowPoints = new THREE.Points(
      snowGeo,
      new THREE.PointsMaterial({ color: 0xe0f2fe, size: 0.095, transparent: true, opacity: 0.85 })
    );
    this.snowPoints.visible = false;
    this.scene.add(this.snowPoints);
  }

  private createFloatingLabels(): void {
    this.scene.add(this.labelGroup);

    const makeAnchor = (cls: string, pos: [number, number, number]): HTMLDivElement => {
      const div = document.createElement("div");
      div.className = `css3d-badge ${cls}`;
      const obj = new CSS2DObject(div);
      obj.position.set(...pos);
      this.labelGroup.add(obj);
      return div;
    };

    // Blender (0, 0, 2.38) -> Three (0, 2.38, 0)
    this.hubLabelEl = makeAnchor("hub", [0, 2.45, 0]);
    // Blender (-1.30, -2.20, 1.42) -> Three (-1.30, 1.42, 2.20)
    this.soilLabelEl = makeAnchor("soil", [-1.3, 1.42, 2.2]);
    // Roof ridge center
    this.ventLabelEl = makeAnchor("vent", [0, 4.65, 0]);
  }

  public setLabelsVisible(visible: boolean): void {
    this.labelsVisible = visible;
    this.labelGroup.visible = visible;
    this.labelRenderer.domElement.style.display = visible ? "block" : "none";
  }

  public updateTelemetryOverlay(snap: GreenhouseSnapshot): void {
    this.applyDeviceStates(snap.devices);
    this.setWeatherMode(snap.weather_mode);
    this.applyAmbientLight(snap.sensors.light_intensity);

    if (!this.labelsVisible) return;

    this.hubLabelEl.innerHTML = `
      <div class="b-title">STATION 01 · ${snap.telemetry_source === "hardware" ? "LIVE IOT" : "SIM"}</div>
      <div class="b-val">${snap.sensors.temperature.toFixed(1)}°C / ${snap.sensors.humidity.toFixed(0)}%RH / VPD ${snap.agronomy.vpd_kpa.toFixed(2)} kPa (${snap.agronomy.vpd_status})</div>
    `;

    this.soilLabelEl.innerHTML = `
      <div class="b-title">SUBSTRATE 02</div>
      <div class="b-val">含水 ${snap.sensors.soil_moisture.toFixed(1)}%</div>
    `;

    const ventPending = snap.approvals.some(
      (a) => a.status === "PENDING" && a.device_id === "roof_vent"
    );
    const anyPending = snap.approvals.find((a) => a.status === "PENDING");
    if (ventPending) {
      this.ventLabelEl.className = "css3d-badge vent alert";
      this.ventLabelEl.innerHTML = `GUARDRAIL BLOCK · 顶窗待人工审批`;
    } else if (anyPending) {
      this.ventLabelEl.className = "css3d-badge vent alert";
      this.ventLabelEl.innerHTML = `PENDING ${anyPending.approval_id} · ${anyPending.device_label}`;
    } else {
      this.ventLabelEl.className = `css3d-badge vent ${snap.devices.roof_vent === "OPEN" ? "open" : ""}`;
      this.ventLabelEl.innerHTML = `ROOF VENT · ${snap.devices.roof_vent === "OPEN" ? "开启 38°" : "闭合防风"}`;
    }
  }

  public setWeatherMode(mode: WeatherMode): void {
    if (this.weatherMode === mode) return;
    this.weatherMode = mode;

    if (this.rainLines) this.rainLines.visible = mode === "rainy";
    if (this.snowPoints) this.snowPoints.visible = mode === "snow";

    const isDarkOutdoor = mode === "night" || mode === "snow" || mode === "rainy";
    if (this.villageWindowMat) {
      this.villageWindowMat.emissiveIntensity = mode === "night" ? 2.4 : isDarkOutdoor ? 1.5 : 0.15;
    }
    if (this.lampGlowMat) {
      this.lampGlowMat.emissiveIntensity = mode === "night" ? 3.2 : isDarkOutdoor ? 1.8 : 0.35;
    }

    this.applyWeatherAtmosphere(mode);
  }

  private loadModel(): void {
    this.onLoadStatus?.("loading");
    const loader = new GLTFLoader();
    loader.load(
      MODEL_URL,
      (gltf) => {
        const root = gltf.scene;
        const signTex = createSignCanvasTexture();
        const cabTex = createCabinetCanvasTexture();

        root.traverse((obj) => {
          if (obj instanceof THREE.Mesh) {
            obj.castShadow = obj.name !== "greenhouse_glass";
            obj.receiveShadow = true;

            const materials = Array.isArray(obj.material) ? obj.material : [obj.material];
            for (const m of materials) {
              if (!(m instanceof THREE.MeshStandardMaterial)) continue;
              if (m.name === "Mat_Glass") {
                m.transparent = true;
                m.opacity = 0.16;
                m.depthWrite = false;
                m.side = THREE.DoubleSide;
                m.roughness = 0.08;
              } else if (m.name === "Mat_GrowLight") {
                this.growLightMat = m;
                m.emissive = new THREE.Color(0xe028fa);
                m.emissiveIntensity = 0;
              } else if (m.name === "Mat_HeaterGlow") {
                this.heaterCoilMat = m;
                m.emissive = new THREE.Color(0xff3d05);
                m.emissiveIntensity = 0;
              } else if (m.name === "Mat_DripPump_LED") {
                this.dripLedMat = m;
                m.emissive = new THREE.Color(0x10b981);
                m.emissiveIntensity = 0;
              } else if (m.name === "Mat_Water_Tank") {
                m.transparent = true;
                m.opacity = 0.85;
              } else if (m.name === "Mat_River_Water") {
                m.transparent = true;
                m.opacity = 0.76;
                m.roughness = 0.08;
              } else if (m.name === "Mat_Village_Window") {
                this.villageWindowMat = m;
                m.emissive = new THREE.Color(0xffb84d);
                m.emissiveIntensity = 0.15;
              } else if (m.name === "Mat_Lamp_Glow") {
                this.lampGlowMat = m;
                m.emissive = new THREE.Color(0xffd773);
                m.emissiveIntensity = 0.35;
              } else if (m.name === "Mat_Sign_Screen") {
                m.map = signTex;
                m.emissiveMap = signTex;
                m.emissive = new THREE.Color(0xffffff);
                m.emissiveIntensity = 0.65;
                m.needsUpdate = true;
              } else if (m.name === "Mat_Cabinet_Screen") {
                m.map = cabTex;
                m.emissiveMap = cabTex;
                m.emissive = new THREE.Color(0xffffff);
                m.emissiveIntensity = 0.85;
                m.needsUpdate = true;
              }
            }
          }
        });

        for (const name of CONTRACT.devices.exhaust_fan.rotating_nodes) {
          const found = root.getObjectByName(name);
          if (found) this.fanBlades.push(found);
        }

        const ventAngles = CONTRACT.devices.roof_vent.open_angles_three_z_deg as Record<string, number>;
        for (const [name, deg] of Object.entries(ventAngles)) {
          const found = root.getObjectByName(name);
          if (found) {
            this.roofVents.push({ obj: found, targetRad: THREE.MathUtils.degToRad(deg) });
          }
        }

        this.scene.add(root);
        this.applyDeviceStates(this.deviceStates);
        this.onLoadStatus?.("ready");
      },
      undefined,
      (err) => {
        console.error("Failed to load GLB:", err);
        this.onLoadStatus?.("error", "3D 模型加载失败，请确认 /models/berrytwin_greenhouse.glb 存在。");
      }
    );
  }

  public applyDeviceStates(states: DeviceStates): void {
    this.deviceStates = { ...states };

    const glOn = states.grow_light === "ON";
    if (this.growLightMat) {
      this.growLightMat.emissiveIntensity = glOn ? 6.5 : 0;
    }
    for (const pl of this.growLights) {
      pl.intensity = glOn ? 4.4 : 0;
    }

    const heatOn = states.heater === "ON";
    if (this.heaterCoilMat) {
      this.heaterCoilMat.emissiveIntensity = heatOn ? 9.5 : 0;
    }
    for (const hl of this.heaterLights) {
      hl.intensity = heatOn ? 3.8 : 0;
    }

    const dripOn = states.drip_pump === "ON";
    if (this.dripLedMat) {
      this.dripLedMat.emissiveIntensity = dripOn ? 7.0 : 0;
    }
    if (this.dropletPoints) {
      this.dropletPoints.visible = dripOn;
    }

    if (this.airflowPoints) {
      this.airflowPoints.visible = states.exhaust_fan === "ON";
    }
  }

  public applyAmbientLight(lightIntensityLux: number): void {
    const modeScale =
      this.weatherMode === "night"
        ? 0.35
        : this.weatherMode === "rainy"
        ? 0.55
        : this.weatherMode === "snow"
        ? 0.65
        : this.weatherMode === "heatwave"
        ? 1.28
        : 1.0;
    const norm = THREE.MathUtils.clamp(lightIntensityLux / 25000, 0.25, 1.15);
    this.sunLight.intensity = (0.9 + norm * 1.4) * modeScale;
    this.hemiLight.intensity = (0.55 + norm * 0.45) * Math.max(0.55, modeScale);
  }

  public setCameraPreset(preset: CameraPreset): void {
    const cfg = CAMERA_PRESETS[preset];
    this.camTransition.pos.set(...cfg.pos);
    this.camTransition.target.set(...cfg.target);
    this.camTransition.active = true;
  }

  private handleResize = (): void => {
    const w = this.container.clientWidth || window.innerWidth;
    const h = this.container.clientHeight || window.innerHeight;
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(w, h);
    this.labelRenderer.setSize(w, h);
  };

  private animate = (): void => {
    this.rafId = requestAnimationFrame(this.animate);
    const dt = Math.min(this.clock.getDelta(), 0.05);
    const elapsed = this.clock.elapsedTime;

    if (this.camTransition.active) {
      this.camera.position.lerp(this.camTransition.pos, 0.09);
      this.controls.target.lerp(this.camTransition.target, 0.09);
      if (this.camera.position.distanceTo(this.camTransition.pos) < 0.05) {
        this.camTransition.active = false;
      }
    }

    const targetFanSpeed = this.deviceStates.exhaust_fan === "ON" ? 13.5 : 0;
    this.fanSpeed = THREE.MathUtils.lerp(this.fanSpeed, targetFanSpeed, Math.min(1, dt * 4.0));
    if (this.fanSpeed > 0.01) {
      for (const blade of this.fanBlades) {
        blade.rotation.z += this.fanSpeed * dt;
      }
    }

    const ventOpen = this.deviceStates.roof_vent === "OPEN";
    for (const v of this.roofVents) {
      const goal = ventOpen ? v.targetRad : 0;
      v.obj.rotation.z = THREE.MathUtils.lerp(v.obj.rotation.z, goal, Math.min(1, dt * 4.5));
    }

    if (this.dropletPoints && this.dropletPoints.visible) {
      const attr = this.dropletPoints.geometry.getAttribute("position") as THREE.BufferAttribute;
      for (let i = 0; i < attr.count; i++) {
        let y = attr.getY(i) - dt * 0.45;
        if (y < 0.89) y = 1.15;
        attr.setY(i, y);
      }
      attr.needsUpdate = true;
    }

    if (this.airflowPoints && this.airflowPoints.visible) {
      const attr = this.airflowPoints.geometry.getAttribute("position") as THREE.BufferAttribute;
      for (let i = 0; i < attr.count; i++) {
        let z = attr.getZ(i) - dt * 2.8;
        if (z < -8.2) z = -6.0;
        attr.setZ(i, z);
      }
      attr.needsUpdate = true;
    }

    if (this.rainLines && this.rainLines.visible) {
      const attr = this.rainLines.geometry.getAttribute("position") as THREE.BufferAttribute;
      for (let i = 0; i < attr.count; i += 2) {
        let x = attr.getX(i) - dt * 1.4;
        let y = attr.getY(i) - dt * 11.5;
        let z = attr.getZ(i);
        const insideRoof = Math.abs(x) < 4.2 && Math.abs(z) < 6.2 && y < 4.35;
        if (y < 0.05 || insideRoof) {
          [x, y, z] = this.randomExteriorPos();
          y = 9.5 + Math.random() * 2.5;
        }
        attr.setXYZ(i, x, y, z);
        attr.setXYZ(i + 1, x - 0.07, y - 0.45, z);
      }
      attr.needsUpdate = true;
    }

    if (this.snowPoints && this.snowPoints.visible) {
      const attr = this.snowPoints.geometry.getAttribute("position") as THREE.BufferAttribute;
      for (let i = 0; i < attr.count; i++) {
        let x = attr.getX(i) + Math.sin(elapsed * 1.4 + i) * dt * 0.35;
        let y = attr.getY(i) - dt * 1.65;
        let z = attr.getZ(i) + Math.cos(elapsed * 1.1 + i) * dt * 0.25;
        const insideRoof = Math.abs(x) < 4.25 && Math.abs(z) < 6.25 && y < 4.4;
        if (y < 0.05 || insideRoof) {
          [x, y, z] = this.randomExteriorPos();
          y = 9.5 + Math.random() * 2.5;
        }
        attr.setXYZ(i, x, y, z);
      }
      attr.needsUpdate = true;
    }

    this.controls.update();
    this.renderer.render(this.scene, this.camera);
    if (this.labelsVisible) {
      this.labelRenderer.render(this.scene, this.camera);
    }
  };

  public dispose(): void {
    cancelAnimationFrame(this.rafId);
    window.removeEventListener("resize", this.handleResize);
    this.controls.dispose();
    this.renderer.dispose();
  }
}
