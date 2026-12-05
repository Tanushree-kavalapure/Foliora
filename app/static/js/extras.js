// Charts, maps and QR scanning. Each part runs only on pages that have its element.
const dataOf = (id) => JSON.parse(document.getElementById(id).textContent);

if (document.getElementById("report-data") && window.Chart) {
  const r = dataOf("report-data");
  const chart = (id, type, labels, datasets) =>
    new Chart(document.getElementById(id), { type, data: { labels, datasets } });
  chart("trend", "line", r.months, [
    { label: "Donated", data: r.donated, borderColor: "#c99a3e" },
    { label: "Borrowed", data: r.borrowed, borderColor: "#2f7a5e" }]);
  chart("genres", "bar", r.genres.map((g) => g[0]),
    [{ label: "Borrows by genre", data: r.genres.map((g) => g[1]), backgroundColor: "#2f7a5e" }]);
  chart("places", "bar", r.institutions.map((i) => i[0]), [
    { label: "Borrows", data: r.institutions.map((i) => i[1]), backgroundColor: "#2f7a5e" },
    { label: "Donations", data: r.institutions.map((i) => i[2]), backgroundColor: "#c99a3e" }]);
}

const mapBox = document.getElementById("map");
if (mapBox && window.L) {
  const places = dataOf("map-data");
  const map = L.map(mapBox).setView(places.length ? [places[0].lat, places[0].lng] : [15.85, 74.5], 9);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    { attribution: "&copy; OpenStreetMap contributors" }).addTo(map);
  places.forEach((p) => {
    const label = document.createElement("div"); // textContent prevents script injection
    label.textContent = `${p.name} (${p.city})` + (p.available === null ? "" : `: ${p.available} available`);
    L.marker([p.lat, p.lng]).addTo(map).bindPopup(label);
  });
}

if (document.getElementById("reader") && window.Html5QrcodeScanner) {
  const scanner = new Html5QrcodeScanner("reader", { fps: 10, qrbox: 230 });
  scanner.render((text) => {
    const found = text.match(/\/passport\/(\d+)/);
    if (found) { scanner.clear(); location.href = `/librarian/copy/${found[1]}`; }
  });
}

document.querySelectorAll("[data-print]").forEach((b) => b.addEventListener("click", () => print()));
