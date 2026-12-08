// Cover picker, shared by the add form (index) and the replace-cover forms (edit)
(function () {
    const modal = document.getElementById('coverModal');
    if (!modal) return;
    const status = document.getElementById('coverStatus');
    const results = document.getElementById('coverResults');
    const versions = { explicit: 'Explicit', cleaned: 'Clean' };
    let onPick = null;
    let latest = 0;   // lets a slow, outdated search be ignored

    function closeModal() {
        modal.classList.remove('open');
        latest++;
    }

    function line(tag, text) {
        const el = document.createElement(tag);
        el.textContent = text;
        return el;
    }

    // Year, track count and version, to tell editions apart
    function describe(match) {
        const details = [match.year, match.tracks && match.tracks + ' tracks', versions[match.version]];
        return details.filter(Boolean).join(' · ');
    }

    async function search(title, artist) {
        const response = await fetch('/cover_search?' + new URLSearchParams({ title, artist }));
        if (!response.ok) throw new Error(response.status);
        return (await response.json()).results;
    }

    function option(match) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'cover-option';
        const img = document.createElement('img');
        img.src = match.cover_url;
        img.alt = '';
        button.append(img, line('strong', match.title), line('span', match.artist),
            line('small', describe(match)));
        button.addEventListener('click', function () {
            closeModal();
            onPick(match);
        });
        return button;
    }

    async function openPicker(title, artist, pick) {
        const request = ++latest;
        onPick = pick;
        results.replaceChildren();
        status.textContent = 'Searching…';
        modal.classList.add('open');
        try {
            const matches = await search(title, artist);
            if (request !== latest) return;
            status.textContent = matches.length ? '' : 'No matches found.';
            results.append(...matches.map(option));
        } catch (e) {
            if (request === latest) status.textContent = 'Cover search failed. Please try again.';
        }
    }

    // Dropdown of matching albums under the title field
    function suggestAlbums(fields, setCover) {
        const input = fields.title;
        const list = document.getElementById('suggestions');
        const DELAY = 2000;       // wait for a pause in typing so iTunes doesn't rate limit
        const cache = new Map();  // repeat searches don't hit iTunes again
        let timer = null;
        let current = 0;          // lets a slow, outdated search be ignored
        let matches = [];
        let active = -1;

        function close() {
            clearTimeout(timer);
            current++;
            matches = [];
            active = -1;
            list.hidden = true;
            input.setAttribute('aria-expanded', 'false');
            input.removeAttribute('aria-activedescendant');
        }

        function open(...children) {
            list.replaceChildren(...children);
            list.hidden = false;
            input.setAttribute('aria-expanded', 'true');
        }

        function message(text) {
            const el = line('div', text);
            el.className = 'suggestion-status';
            open(el);
        }

        function choose(match) {
            input.value = match.title;
            fields.artist.value = match.artist;
            setCover(match);
            close();
        }

        function highlight(index) {
            active = index;
            [...list.children].forEach((row, i) => row.setAttribute('aria-selected', i === active));
            input.setAttribute('aria-activedescendant', list.children[active].id);
            list.children[active].scrollIntoView({ block: 'nearest' });
        }

        function row(match, i) {
            const el = document.createElement('div');
            el.className = 'suggestion';
            el.id = 'suggestion-' + i;
            el.setAttribute('role', 'option');
            el.setAttribute('aria-selected', 'false');
            const img = document.createElement('img');
            img.src = match.cover_url;
            img.alt = '';
            const text = document.createElement('span');
            text.append(line('strong', match.title), line('small', match.artist), line('small', describe(match)));
            el.append(img, text);
            el.addEventListener('click', () => choose(match));
            return el;
        }

        async function show(title, artist) {
            const request = ++current;
            const key = JSON.stringify([title, artist]).toLowerCase();
            try {
                if (!cache.has(key)) {
                    message('Searching…');
                    cache.set(key, await search(title, artist));
                }
                if (request !== current) return;
                matches = cache.get(key);
                if (matches.length) open(...matches.map(row));
                else message('No matches found.');
            } catch (e) {
                if (request === current) message('Search unavailable. You can keep typing.');
            }
        }

        input.addEventListener('input', function () {
            close();
            const title = input.value.trim();
            if (title.length < 2) return;
            timer = setTimeout(() => show(title, fields.artist.value.trim()), DELAY);
        });

        input.addEventListener('keydown', function (e) {
            if (e.key === 'Escape') return close();
            if (!matches.length) return;
            if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
                e.preventDefault();
                const step = e.key === 'ArrowDown' ? 1 : -1;
                const from = active < 0 && step < 0 ? 0 : active;
                highlight((from + step + matches.length) % matches.length);
            } else if (e.key === 'Enter' && active >= 0) {
                e.preventDefault();   // pick the album instead of submitting the form
                choose(matches[active]);
            }
        });

        // Keep focus in the field while the list is clicked or scrolled
        list.addEventListener('mousedown', e => e.preventDefault());
        input.addEventListener('blur', close);
    }

    // Add form: the pick is saved with the album
    const addForm = document.querySelector('form.add-form');
    if (addForm) {
        const fields = addForm.elements;
        const preview = addForm.querySelector('.cover-preview');

        // No argument clears the pick
        function setCover(match) {
            const url = match ? match.cover_url : '';
            fields.cover_url.value = url;
            fields.release_date.value = (match && match.release_date) || '';
            fields.track_count.value = (match && match.tracks) || '';
            preview.hidden = !url;
            if (url) preview.src = url;
        }

        addForm.querySelector('.cover-open').addEventListener('click', function () {
            const title = fields.title.value.trim();
            const artist = fields.artist.value.trim();
            // Point at whichever field is still empty
            if (!title) return fields.title.reportValidity() && fields.title.focus();
            if (!artist) return fields.artist.reportValidity() && fields.artist.focus();
            openPicker(title, artist, setCover);
        });

        // A cover picked for one album must not carry over to another
        [fields.title, fields.artist].forEach(field => field.addEventListener('input', () => setCover()));

        suggestAlbums(fields, setCover);
    }

    // Edit page: picking a cover saves it straight away
    document.querySelectorAll('#albumContainer .cover-open').forEach(button => {
        button.addEventListener('click', function () {
            const form = button.closest('form');
            openPicker(button.dataset.title, button.dataset.artist, match => {
                form.elements.cover_url.value = match.cover_url;
                form.submit();
            });
        });
    });

    modal.addEventListener('click', function (e) {
        if (e.target === modal || e.target.closest('.cancel-cover')) closeModal();
    });

    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') closeModal();
    });
})();
