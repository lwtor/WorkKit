const themePicker = $("theme");
const darkPreference = matchMedia("(prefers-color-scheme: dark)");
function applyTheme() {
  const dark =
    themePicker.value === "dark" ||
    (themePicker.value === "system" && darkPreference.matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
}
try {
  const saved = localStorage.getItem("workkit.theme");
  if (["dark", "light", "system"].includes(saved)) themePicker.value = saved;
} catch {}
themePicker.onchange = () => {
  applyTheme();
  try {
    localStorage.setItem("workkit.theme", themePicker.value);
  } catch {
    toast("仅对本次页面生效");
  }
};
darkPreference.addEventListener("change", applyTheme);
applyTheme();
