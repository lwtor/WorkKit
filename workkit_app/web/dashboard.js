document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-a]");
  if (!b) return;
  closeOptions();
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
function closeOptions() {
  if ($("options").matches(":popover-open")) $("options").hidePopover();
}
$("reloadPage").onclick = () => location.reload();
$("refresh").onclick = () => {
  closeOptions();
  sessionExpired() ? location.reload() : refresh().catch(err);
};

window.onhashchange = syncRoute;
window.addEventListener("popstate", () => {
  if (bookScope() && $("projectBody")?.shadowRoot && taskScope === bookScope())
    syncRoute(true);
});
refresh().catch(err);
setInterval(async () => {
  if (
    !sessionExpired() &&
    !$("modal").open &&
    !document.hidden &&
    data &&
    !$("projectBody")?.shadowRoot &&
    page() === "tokens"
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
