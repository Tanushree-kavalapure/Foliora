const root = document.documentElement;
root.dataset.theme = localStorage.getItem("theme") ||
  (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");

document.getElementById("theme").addEventListener("click", () => {
  root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
  localStorage.setItem("theme", root.dataset.theme);
});

document.getElementById("menu").addEventListener("click", (e) => {
  const open = document.getElementById("links").classList.toggle("open");
  e.target.setAttribute("aria-expanded", open);
});

// Loading state: block double submits. Deferred so the clicked button's value is still sent.
document.addEventListener("submit", (e) => {
  if (e.target.dataset.confirm && !confirm(e.target.dataset.confirm)) return e.preventDefault();
  if (e.submitter?.hasAttribute("data-download")) return; // the page stays open
  setTimeout(() => e.target.querySelectorAll("button").forEach((b) => (b.disabled = true)));
});
window.addEventListener("pageshow", () =>
  document.querySelectorAll("button:disabled").forEach((b) => (b.disabled = false)));

setTimeout(() => document.querySelectorAll(".toast").forEach((t) => t.remove()), 5000);

// Hide a cover image that does not exist.
document.querySelectorAll("img[data-optional]").forEach((img) => {
  const hide = () => (img.hidden = true);
  img.addEventListener("error", hide);
  if (img.complete && !img.naturalWidth) hide();
});

// Distance filter: ask for the browser's location when a radius is entered.
document.querySelector("[data-near]")?.addEventListener("change", (e) => {
  navigator.geolocation?.getCurrentPosition(({ coords }) => {
    e.target.form.elements.lat.value = coords.latitude;
    e.target.form.elements.lng.value = coords.longitude;
  }, () => alert("Location is needed to filter by distance."));
});
