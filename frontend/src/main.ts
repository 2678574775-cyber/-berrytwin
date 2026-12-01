import "./styles.css";
import { DashboardView } from "./views/DashboardView";
import { MobileView } from "./views/MobileView";
import { TraceView } from "./views/TraceView";

const appRoot = document.querySelector<HTMLElement>("#app");
if (!appRoot) {
  throw new Error("Missing #app mount point");
}

const searchParams = new URLSearchParams(window.location.search);
const isTraceRoute =
  window.location.pathname.startsWith("/trace") || searchParams.get("view") === "trace";
const isMobileRoute =
  window.location.pathname.startsWith("/mobile") || searchParams.get("view") === "mobile";

if (isTraceRoute) {
  document.title = "莓智控 BerryTwin — 草莓可信生长溯源护照";
  new TraceView(appRoot);
} else if (isMobileRoute) {
  document.title = "莓智控 BerryTwin — 手机 AI 智控与产销终端";
  new MobileView(appRoot);
} else {
  new DashboardView(appRoot);
}
