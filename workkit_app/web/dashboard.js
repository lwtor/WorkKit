document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-a]");
  if (!b) {
    if (!e.target.closest("aside,#menu")) $("rail").classList.remove("open");
    return;
  }
  b.disabled = true;
  try {
    await dispatch(b.dataset.a);
  } catch (ex) {
    err(ex);
  } finally {
    b.disabled = false;
  }
});
$("menu").onclick = () => $("rail").classList.toggle("open");
$("refresh").onclick = () => refresh().catch(err);
window.onhashchange = () => {
  taskPage = memPage = 1;
  memScope = filter = q = "";
  scrollTo(0, 0);
  render();
};
refresh().catch(err);
setInterval(async () => {
  if (
    !$("modal").open &&
    !document.hidden &&
    data &&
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
    !$("modal").open &&
    !$("q") &&
    (!data?.job?.op || data.job.done)
  )
    refresh().catch(err);
}, 60000);
