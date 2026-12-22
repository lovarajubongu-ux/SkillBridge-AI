document.addEventListener("DOMContentLoaded", () => {
  const search = document.getElementById("dashboard-search");
  search?.addEventListener("input", () => {
    const query = search.value.trim().toLocaleLowerCase();
    document.querySelectorAll(".searchable-card").forEach((card) => {
      const text = `${card.dataset.search || ""} ${card.textContent}`.toLocaleLowerCase();
      card.classList.toggle("search-hidden", Boolean(query) && !text.includes(query));
    });
  });
});
