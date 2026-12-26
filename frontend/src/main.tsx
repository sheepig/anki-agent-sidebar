import { render } from "preact";
import { App } from "@/App";
import { initBridge } from "@/lib/bridge";
import "./index.css";

initBridge();

function mount() {
  const root = document.getElementById("sidder-app");
  if (root) {
    render(<App />, root);
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", mount);
} else {
  mount();
}
