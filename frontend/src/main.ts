import "./styles.css";
import { DashboardView } from "./views/DashboardView";
import { MobileView } from "./views/MobileView";

const appRoot = document.querySelector<HTMLElement>("#app");
if (!appRoot) {
  throw new Error("Missing #app mount point");
}

const isMobileRoute =
  window.location.pathname.startsWith("/mobile") ||
  new URLSearchParams(window.location.search).get("view") === "mobile";

if (isMobileRoute) {
  document.title = "莓智控 BerryTwin — 手机安全审批与看图诊病 H5";
  new MobileView(appRoot);
} else {
  new DashboardView(appRoot);
}
