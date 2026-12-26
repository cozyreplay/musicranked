// Update popup: shown when GitHub has a newer release, and on demand from Settings and Debug
window.MusicRankedUpdate = (function () {
    const popup = document.getElementById('updatePopup');
    const text = document.getElementById('updateText');
    const notes = document.getElementById('updateNotes');
    const install = document.getElementById('updateInstall');
    const later = document.getElementById('updateLater');
    const SNOOZE_KEY = 'musicUpdateLater';
    const DAY = 24 * 60 * 60 * 1000;

    let release = null;
    let example = false;
    let busy = false;

    function show(info, isExample) {
        if (busy) return;
        release = info;
        example = isExample;
        text.textContent = 'MusicRanked ' + info.latest + ' is ready to install. You have ' + info.current + '.';
        notes.textContent = info.notes;
        install.hidden = false;
        install.disabled = later.disabled = false;
        install.textContent = 'Install';
        later.textContent = 'Later';
        popup.classList.add('open');
        later.focus();  // Enter picks the safe answer
    }

    function close() {
        if (busy) return;
        popup.classList.remove('open');
    }

    function postpone() {
        if (!example && release) {
            localStorage.setItem(SNOOZE_KEY, JSON.stringify({ version: release.latest, until: Date.now() + DAY }));
        }
        close();
    }

    function snoozed(version) {
        try {
            const saved = JSON.parse(localStorage.getItem(SNOOZE_KEY));
            return saved.version === version && Date.now() < saved.until;
        } catch (e) {
            return false;
        }
    }

    async function request(url, options) {
        const response = await fetch(url, options);
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || 'Something went wrong.');
        return data;
    }

    // Reload once the restarted server answers with the new version
    async function waitForRestart(version) {
        for (let attempt = 0; attempt < 60; attempt++) {
            await new Promise(resolve => setTimeout(resolve, 1000));
            try {
                if ((await request('/updates/version')).version === version) {
                    location.reload();
                    return;
                }
            } catch (e) { /* still restarting */ }
        }
        finish('The app did not come back. Start it again, then reload this page.');
    }

    function finish(message) {
        busy = false;
        text.textContent = message;
        install.hidden = true;
        later.disabled = false;
        later.textContent = 'Close';
        release = null;
    }

    install.addEventListener('click', async function () {
        if (example) {
            finish('This is only an example. Nothing was installed.');
            return;
        }
        busy = true;
        install.disabled = later.disabled = true;
        install.textContent = 'Installing…';
        try {
            const result = await request('/updates/install', { method: 'POST' });
            if (result.restarting) {
                text.textContent = 'Installed. Restarting MusicRanked…';
                waitForRestart(result.version);
            } else {
                finish('Installed. Close MusicRanked and start it again to finish.');
            }
        } catch (e) {
            busy = false;
            text.textContent = e.message;
            install.disabled = later.disabled = false;
            install.textContent = 'Try again';
        }
    });

    later.addEventListener('click', postpone);
    popup.addEventListener('click', e => { if (e.target === popup) postpone(); });
    document.addEventListener('keydown', e => {
        if (e.key === 'Escape' && popup.classList.contains('open')) postpone();
    });

    // Manual checks skip the server cache and ignore "Later"
    async function check(manual) {
        const info = await request('/updates/check' + (manual ? '?force=1' : ''));
        if (info.available && (manual || !snoozed(info.latest))) show(info, false);
        return info;
    }

    check(false).catch(() => { /* offline: stay quiet */ });

    return {
        check: check,
        example: () => show({
            current: popup.dataset.current,
            latest: '9.9.9',
            notes: '• A sample release note\n• Another improvement'
        }, true)
    };
})();
