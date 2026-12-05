document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".flash").forEach((el) => {
    setTimeout(() => { if (el.isConnected) el.classList.add("fade-out"); }, 5000);
  });
});
