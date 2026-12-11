// Booking Mini App: service -> doctor and time -> patient details -> done.
// Every API call carries Telegram's signed initData so the server knows who is booking.
(() => {
  const tg = window.Telegram?.WebApp;
  const cfg = window.APP_CONFIG || {};
  const initData = tg?.initData || "";
  const $ = (id) => document.getElementById(id);

  const state = { services: [], service: null, doctor: null, days: [], day: null, slot: null };

  tg?.ready();
  tg?.expand();

  // ---------- helpers ----------
  const money = (n) => `${n.toLocaleString("ru-RU").replace(/,/g, " ")} so'm`;
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  async function api(path, options = {}) {
    const res = await fetch(path, {
      ...options,
      headers: { "Content-Type": "application/json", "X-Telegram-Init-Data": initData, ...(options.headers || {}) },
    });
    if (!res.ok) {
      let message = "Xatolik yuz berdi. Qaytadan urinib ko'ring.";
      try {
        const body = await res.json();
        if (typeof body.detail === "string") message = body.detail;
        else if (Array.isArray(body.detail)) message = body.detail.map((d) => d.msg.replace(/^Value error, /, "")).join(". ");
      } catch (_) { /* keep default */ }
      throw new Error(message);
    }
    return res.status === 204 ? null : res.json();
  }

  // Funnel step: our own analytics + GTM dataLayer (+ Pixel for key steps).
  function track(name, properties = {}) {
    api("/api/events", { method: "POST", body: JSON.stringify({ name, properties }) }).catch(() => {});
    window.dataLayer?.push({ event: name, ...properties });
  }

  function cookie(name) {
    return document.cookie.split("; ").find((c) => c.startsWith(name + "="))?.split("=")[1] || null;
  }

  // Meta click id: from the _fbc cookie, or built from ?fbclid= in the landing URL.
  function fbc() {
    const fromCookie = cookie("_fbc");
    if (fromCookie) return fromCookie;
    const fbclid = new URLSearchParams(location.search).get("fbclid");
    return fbclid ? `fb.1.${Date.now()}.${fbclid}` : null;
  }

  // ---------- navigation ----------
  const screens = ["services", "slots", "form", "done"];
  function show(name) {
    screens.forEach((s) => $(`screen-${s}`).classList.toggle("hidden", s !== name));
    const index = Math.min(screens.indexOf(name), 2);
    [...$("steps").children].forEach((el, i) => el.classList.toggle("on", i <= index));
    if (tg?.BackButton) (name === "slots" || name === "form") ? tg.BackButton.show() : tg.BackButton.hide();
    window.scrollTo(0, 0);
  }
  tg?.BackButton?.onClick(() => {
    if (!$("screen-form").classList.contains("hidden")) show("slots");
    else show("services");
  });

  // ---------- step 1: services ----------
  async function loadServices() {
    state.services = await api("/api/services");
    $("services").innerHTML = state.services.map((s) => `
      <button class="service" data-id="${s.id}">
        <div class="row"><span>${esc(s.name)}</span><span class="price">${money(s.price)}</span></div>
        <div class="desc">${esc(s.description)} · ${s.duration_minutes} daqiqa</div>
      </button>`).join("");
  }

  $("services").addEventListener("click", (e) => {
    const btn = e.target.closest(".service");
    if (!btn) return;
    state.service = state.services.find((s) => s.id === Number(btn.dataset.id));
    track("service_selected", { service: state.service.name, value: state.service.price });
    if (window.fbq) fbq("track", "ViewContent", { content_name: state.service.name, value: state.service.price, currency: cfg.currency });
    $("slots-title").textContent = state.service.name;
    renderDoctors();
    selectDoctor(state.service.doctors[0]);
    show("slots");
  });

  // ---------- step 2: doctor, day, time ----------
  function renderDoctors() {
    $("doctors").innerHTML = state.service.doctors.map((d) =>
      `<button class="chip" data-id="${d.id}">👨‍⚕️ ${esc(d.full_name)}</button>`).join("");
  }

  async function selectDoctor(doctor) {
    state.doctor = doctor;
    [...$("doctors").children].forEach((el) => el.classList.toggle("on", Number(el.dataset.id) === doctor.id));
    $("days").innerHTML = "";
    $("times").innerHTML = '<div class="muted">Yuklanmoqda…</div>';
    state.days = await api(`/api/doctors/${doctor.id}/slots`);
    if (!state.days.length) {
      $("times").innerHTML = '<div class="muted">Yaqin 7 kunda bo\'sh vaqt yo\'q.</div>';
      return;
    }
    $("days").innerHTML = state.days.map((d) => `<button class="chip" data-date="${d.date}">${esc(d.label)}</button>`).join("");
    selectDay(state.days[0].date);
  }

  function selectDay(date) {
    state.day = state.days.find((d) => d.date === date);
    [...$("days").children].forEach((el) => el.classList.toggle("on", el.dataset.date === date));
    $("times").innerHTML = state.day.times.map((t) => `<button class="time" data-start="${t.start_at}">${t.label}</button>`).join("");
  }

  $("doctors").addEventListener("click", (e) => {
    const chip = e.target.closest(".chip");
    if (chip) selectDoctor(state.service.doctors.find((d) => d.id === Number(chip.dataset.id)));
  });
  $("days").addEventListener("click", (e) => {
    const chip = e.target.closest(".chip");
    if (chip) selectDay(chip.dataset.date);
  });
  $("times").addEventListener("click", (e) => {
    const btn = e.target.closest(".time");
    if (!btn) return;
    state.slot = state.day.times.find((t) => t.start_at === btn.dataset.start);
    track("slot_selected", { service: state.service.name, doctor: state.doctor.full_name });
    tg?.HapticFeedback?.selectionChanged();
    $("summary").innerHTML = summaryHtml({
      Xizmat: state.service.name,
      Shifokor: state.doctor.full_name,
      Sana: state.day.label,
      Vaqt: state.slot.label,
      Narx: money(state.service.price),
    });
    const user = tg?.initDataUnsafe?.user;
    const nameInput = $("form").elements.patient_name;
    if (user && !nameInput.value) nameInput.value = [user.first_name, user.last_name].filter(Boolean).join(" ");
    show("form");
  });

  function summaryHtml(rows) {
    return Object.entries(rows).map(([k, v]) => `<div><span>${esc(k)}</span><span>${esc(v)}</span></div>`).join("");
  }

  // ---------- step 3: patient details ----------
  $("form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.target;
    const eventId = crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random();
    $("form-error").classList.add("hidden");
    $("submit").disabled = true;
    try {
      const booking = await api("/api/bookings", {
        method: "POST",
        body: JSON.stringify({
          doctor_id: state.doctor.id,
          start_at: state.slot.start_at,
          patient_name: form.elements.patient_name.value,
          phone: form.elements.phone.value,
          comment: form.elements.comment.value,
          event_id: eventId,
          fbp: cookie("_fbp"),
          fbc: fbc(),
        }),
      });
      // Same eventID as the server's Conversions API event, so Meta counts it once.
      if (window.fbq) fbq("track", "Schedule", { value: booking.price, currency: booking.currency, content_name: booking.service }, { eventID: booking.event_id });
      window.dataLayer?.push({ event: "booking_created", event_id: booking.event_id, value: booking.price, currency: booking.currency, service: booking.service });
      tg?.HapticFeedback?.notificationOccurred("success");
      $("done-details").innerHTML = summaryHtml({
        Xizmat: booking.service, Shifokor: booking.doctor, Sana: booking.date, Vaqt: booking.time, Narx: money(booking.price),
      });
      show("done");
    } catch (err) {
      $("form-error").textContent = err.message;
      $("form-error").classList.remove("hidden");
      tg?.HapticFeedback?.notificationOccurred("error");
      if (/band/.test(err.message)) selectDoctor(state.doctor); // slot was taken: refresh times
    } finally {
      $("submit").disabled = false;
    }
  });

  $("close").addEventListener("click", () => (tg?.close ? tg.close() : show("services")));

  // ---------- start ----------
  track("webapp_open");
  loadServices().catch((err) => {
    $("services").innerHTML = `<div class="error">${esc(err.message)}</div>`;
  });
})();
