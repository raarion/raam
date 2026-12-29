(() => {
  const $ = (s) => document.querySelector(s);
  const all = (s) => [...document.querySelectorAll(s)];
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;

  const toggle = $(".nav__toggle"), menu = $(".nav__links");
  toggle?.addEventListener("click", () => toggle.setAttribute("aria-expanded", menu.classList.toggle("open")));
  menu?.addEventListener("click", (e) => { if (e.target.closest("a")) { menu.classList.remove("open"); toggle.setAttribute("aria-expanded", "false"); } });

  // paralaks: jendela mendatar saat digulir, miring halus mengikuti kursor
  const frame = $(".window"), ticket = $(".ticket");
  const onScroll = () => {
    $(".nav")?.classList.toggle("scrolled", scrollY > 10);
    if (calm) return;
    if (frame && innerWidth > 860) frame.style.setProperty("--lift", `${Math.max(0, 7 - scrollY / 60)}deg`);
    if (ticket && innerWidth > 860) {
      const box = ticket.parentElement.getBoundingClientRect();
      ticket.style.setProperty("--drift", `${(box.top + box.height / 2 - innerHeight / 2) * 0.08}px`);
    }
  };
  addEventListener("scroll", () => requestAnimationFrame(onScroll), { passive: true });
  onScroll();
  const stage = $("[data-tilt]");
  if (stage && !calm && matchMedia("(pointer: fine)").matches) {
    stage.addEventListener("pointermove", (e) => {
      const r = stage.getBoundingClientRect();
      frame.style.setProperty("--rx", `${((e.clientX - r.left) / r.width - 0.5) * 4}deg`);
      frame.style.setProperty("--ry", `${(0.5 - (e.clientY - r.top) / r.height) * 3}deg`);
    });
    stage.addEventListener("pointerleave", () => { frame.style.setProperty("--rx", "0deg"); frame.style.setProperty("--ry", "0deg"); });
  }

  const press = (group, chosen) => group.forEach((b) => b.setAttribute("aria-pressed", b === chosen));
  const shot = $("#shot"), tabs = all("[data-shot]");
  tabs.forEach((tab) => tab.addEventListener("click", () => { press(tabs, tab); shot.src = tab.dataset.shot; shot.alt = "RAAM: " + tab.textContent; }));

  const steps = all(".step"), state = $("#state");
  steps.forEach((step) => step.addEventListener("click", () => {
    press(steps, step);
    state.textContent = step.dataset.state;
    state.classList.remove("pop"); void state.offsetWidth; state.classList.add("pop");
  }));

  $("#copy")?.addEventListener("click", async (e) => {
    const button = e.currentTarget, label = button.textContent;
    try { await navigator.clipboard.writeText($("#cmd").textContent); button.textContent = button.dataset.done; }
    catch { getSelection().selectAllChildren($("#cmd")); }
    setTimeout(() => (button.textContent = label), 1600);
  });
})();
