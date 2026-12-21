(() => {
  const root = document.documentElement;
  try {
    root.dataset.theme = localStorage.getItem('theme') === 'light' ? 'light' : 'dark';
  } catch {
    // Keep the page's default theme when storage is unavailable.
  }

  document.addEventListener('DOMContentLoaded', () => {
    const button = document.getElementById('admin-theme-toggle');
    const update = () => {
      const next = root.dataset.theme === 'dark' ? 'light' : 'dark';
      button.firstElementChild.textContent = next === 'light' ? '☀️' : '🌙';
      button.setAttribute('aria-label', `Switch to ${next} theme`);
    };
    update();
    button.addEventListener('click', () => {
      root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
      try {
        localStorage.setItem('theme', root.dataset.theme);
      } catch {
        // The toggle still works for this page.
      }
      update();
    });
  });
})();
