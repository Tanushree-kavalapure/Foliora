// Map, QR scanning and label printing. Each part runs only where its element exists.
const mapBox = document.getElementById("map");
if (mapBox && window.L) {
  const places = JSON.parse(document.getElementById("map-data").textContent);
  const map = L.map(mapBox).setView([15.85, 74.55], 12);
  if (places.length) map.fitBounds(places.map((p) => [p.lat, p.lng]), { maxZoom: 16, padding: [30, 30] });
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    { attribution: "&copy; OpenStreetMap contributors" }).addTo(map);
  places.forEach((p) => {
    const label = document.createElement("div"); // textContent prevents script injection
    label.textContent = `${p.name}: ${p.available} available`;
    L.marker([p.lat, p.lng]).addTo(map).bindPopup(label);
  });
}

if (document.getElementById("reader") && window.Html5QrcodeScanner) {
  const scanner = new Html5QrcodeScanner("reader", { fps: 10, qrbox: 230 });
  scanner.render((text) => {
    const found = text.match(/\/book\/(\d+)/);
    if (found) { scanner.clear(); location.href = `/book/${found[1]}`; }
  });
}

document.querySelectorAll("[data-print]").forEach((b) => b.addEventListener("click", () => print()));
