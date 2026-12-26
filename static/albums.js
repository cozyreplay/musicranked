(function () {
    const savedSize = localStorage.getItem('musicAlbumSize') || '100';
    document.documentElement.style.setProperty('--album-scale', savedSize / 100);

    // Sort
    const sortSelect = document.getElementById('sortSelect');
    if (sortSelect) {
        const current = new URL(window.location.href).searchParams.get('sort');
        if (current) sortSelect.value = current;
        sortSelect.addEventListener('change', function () {
            const url = new URL(window.location.href);
            url.searchParams.set('sort', this.value);
            window.location.href = url.toString();
        });
    }

    // Search, relisten and tag filters; an album must match all that are active
    const searchInput = document.getElementById('albumSearch');
    const albums = document.querySelectorAll('#albumContainer .album');
    const pills = document.querySelectorAll('.tag-pill');
    const selected = new Set();
    const noMatches = document.getElementById('noMatches');

    function applyFilters() {
        const query = searchInput ? searchInput.value.toLowerCase().trim() : '';
        const relistenOnly = !!sortSelect && sortSelect.value === 'relisten';
        let shown = 0;
        albums.forEach(album => {
            const title = album.getAttribute('data-title') || '';
            const artist = album.getAttribute('data-artist') || '';
            const tags = (album.getAttribute('data-tags') || '').split(',');
            const matches = (title.includes(query) || artist.includes(query))
                && [...selected].every(tag => tags.includes(tag))
                && (!relistenOnly || album.hasAttribute('data-relisten'));
            album.style.display = matches ? '' : 'none';
            if (matches) shown++;
        });
        // An empty library is not a filtering result
        if (noMatches) noMatches.hidden = shown > 0 || albums.length === 0;
    }

    if (searchInput) searchInput.addEventListener('input', applyFilters);

    pills.forEach(pill => {
        pill.addEventListener('click', function () {
            const tag = this.dataset.tag;
            if (!tag) selected.clear();            // "All"
            else if (!selected.delete(tag)) selected.add(tag);
            pills.forEach(p => {
                const on = p.dataset.tag ? selected.has(p.dataset.tag) : selected.size === 0;
                p.setAttribute('aria-pressed', on);
            });
            applyFilters();
        });
    });

    // The dropdown reloads the page, so apply its choice on load
    applyFilters();

    // Star fills
    document.querySelectorAll('.stars-fill').forEach(el => {
        el.style.width = el.dataset.pct + '%';
    });

    // Options menus
    function closeMenus() {
        document.querySelectorAll('.options-menu.open').forEach(m => m.classList.remove('open'));
    }

    document.addEventListener('click', function (e) {
        const btn = e.target.closest('.options-btn');
        if (btn) {
            const menu = btn.parentElement.querySelector('.options-menu');
            const wasOpen = menu.classList.contains('open');
            closeMenus();
            if (!wasOpen) menu.classList.add('open');
            return;
        }
        if (!e.target.closest('.options-menu')) closeMenus();
    });

    document.addEventListener('click', function (e) {
        if (e.target.closest('.delete-open')) closeMenus();
    });

    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') closeMenus();
    });
})();
