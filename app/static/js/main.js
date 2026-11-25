const menuToggle = document.querySelector('.menu-toggle');
const navLinks = document.querySelector('.nav-links');
const searchToggle = document.querySelector('.search-toggle');
const searchForm = document.querySelector('.search-bar');
const searchInput = document.querySelector('#marketplace-search');

function closeMenu() {
    if (!menuToggle || !navLinks) return;
    navLinks.classList.remove('open');
    menuToggle.setAttribute('aria-expanded', 'false');
}

function closeSearch() {
    if (!searchToggle || !searchForm) return;
    searchForm.classList.remove('open');
    searchToggle.setAttribute('aria-expanded', 'false');
    searchToggle.setAttribute('aria-label', 'Open search');
}

if (menuToggle && navLinks) {
    menuToggle.addEventListener('click', () => {
        const isOpen = navLinks.classList.toggle('open');
        menuToggle.setAttribute('aria-expanded', String(isOpen));

        if (isOpen) {
            closeSearch();
        }
    });

    navLinks.addEventListener('click', (event) => {
        if (event.target.closest('a')) {
            closeMenu();
        }
    });
}

if (searchToggle && searchForm) {
    searchToggle.addEventListener('click', () => {
        const isOpen = searchForm.classList.toggle('open');
        searchToggle.setAttribute('aria-expanded', String(isOpen));
        searchToggle.setAttribute('aria-label', isOpen ? 'Close search' : 'Open search');

        if (isOpen) {
            closeMenu();
            searchInput?.focus();
        }
    });
}

window.addEventListener('resize', () => {
    if (window.innerWidth > 900) {
        closeMenu();
        closeSearch();
    }
});
