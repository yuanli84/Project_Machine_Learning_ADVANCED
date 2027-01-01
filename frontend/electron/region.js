// Cửa sổ chọn vùng: kéo chuột vẽ khung, thả chuột thì trả về toạ độ theo tỉ lệ 0..1 của màn hình.
const box = document.getElementById("box");
const size = document.getElementById("size");
let start = null;

function rect(e) {
  const x0 = Math.min(start.x, e.clientX), y0 = Math.min(start.y, e.clientY);
  const x1 = Math.max(start.x, e.clientX), y1 = Math.max(start.y, e.clientY);
  return { x0, y0, x1, y1 };
}

window.addEventListener("mousedown", (e) => {
  if (e.button !== 0) return;
  start = { x: e.clientX, y: e.clientY };
  box.style.display = "block";
});

window.addEventListener("mousemove", (e) => {
  if (!start) return;
  const r = rect(e);
  Object.assign(box.style, { left: `${r.x0}px`, top: `${r.y0}px`, width: `${r.x1 - r.x0}px`, height: `${r.y1 - r.y0}px` });
  size.textContent = `${Math.round(r.x1 - r.x0)} × ${Math.round(r.y1 - r.y0)}`;
});

window.addEventListener("mouseup", (e) => {
  if (!start) return;
  const r = rect(e);
  start = null;
  const w = window.innerWidth, h = window.innerHeight;
  // Vùng quá nhỏ thường là bấm nhầm: cho vẽ lại.
  if ((r.x1 - r.x0) / w < 0.02 || (r.y1 - r.y0) / h < 0.02) { box.style.display = "none"; return; }
  window.regionPicker.done([r.x0 / w, r.y0 / h, r.x1 / w, r.y1 / h]);
});

window.addEventListener("keydown", (e) => { if (e.key === "Escape") window.regionPicker.done(null); });
