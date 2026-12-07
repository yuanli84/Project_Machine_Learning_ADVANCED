import React from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/be-vietnam-pro/400.css";
import "@fontsource/be-vietnam-pro/500.css";
import "@fontsource/be-vietnam-pro/600.css";
import "@fontsource/be-vietnam-pro/700.css";
import "./styles.css";
import { Overlay } from "./overlay/Overlay";
import { Panel } from "./panel/Panel";

// Một bản build, hai cửa sổ: #/overlay là phụ đề nổi, còn lại là bảng điều khiển.
const isOverlay = window.location.hash.startsWith("#/overlay");

createRoot(document.getElementById("root")!).render(
  <React.StrictMode>{isOverlay ? <Overlay /> : <Panel />}</React.StrictMode>,
);
