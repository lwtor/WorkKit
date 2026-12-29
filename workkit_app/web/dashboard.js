document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-a]");
  if (!b) {
    if (!e.target.closest("aside,#menu")) setDrawer(false);
    return;
  }
  if ($("modal").open && $("error")) $("error").textContent = "";
  b.disabled = true;
  try {
    await dispatch(b.dataset.a);
  } catch (ex) {
    err(ex);
  } finally {
    b.disabled = false;
  }
});
function setDrawer(open) {
  const rail = $("rail");
  rail.classList.toggle("open", open);
  $("menu").setAttribute("aria-expanded", String(open));
  $("shade").hidden = !open;
  document.querySelector("main").inert = open;
  if (open) rail.querySelector("button.on")?.focus();
}
$("menu").onclick = () => setDrawer(true);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !$("shade").hidden) {
    setDrawer(false);
    $("menu").focus();
  }
});
matchMedia("(max-width:800px)").addEventListener("change", () =>
  setDrawer(false),
);
$("reloadPage").onclick = () => location.reload();
$("refresh").onclick = () =>
  sessionExpired() ? location.reload() : refresh().catch(err);

window.onhashchange = syncRoute;
refresh().catch(err);
setInterval(async () => {
  if (
    !sessionExpired() &&
    !$("modal").open &&
    !document.hidden &&
    data &&
    !$("projectBody")?.shadowRoot &&
    (!data.stats.ready || ["home", "tokens"].includes(page()))
  ) {
    try {
      let x = await api("meter");
      if (x.updated != data.stats.updated || x.error != data.stats.error) {
        data.stats = x;
        render();
      }
    } catch {}
  }
}, 3500);
setInterval(() => {
  if (
    document.visibilityState == "visible" &&
    !sessionExpired() &&
    !$("modal").open &&
    !$("projectBody")?.shadowRoot &&
    !$("q") &&
    !$("shelfQuery")?.value &&
    (!data?.job?.op || data.job.done)
  )
    refresh().catch(err);
}, 60000);
