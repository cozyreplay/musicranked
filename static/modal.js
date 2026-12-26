(function () {
    const modal = document.getElementById('deleteModal');
    if (!modal) return;
    const form = document.getElementById('deleteModalForm');
    const next = document.getElementById('deleteModalNext');
    const title = document.getElementById('deleteModalTitle');

    function closeModal() { modal.classList.remove('open'); }

    document.addEventListener('click', function (e) {
        const openBtn = e.target.closest('.delete-open');
        if (openBtn) {
            form.action = '/delete/' + openBtn.dataset.id;
            next.value = openBtn.dataset.next;
            title.textContent = openBtn.dataset.title;
            modal.classList.add('open');
        } else if (e.target === modal || e.target.closest('.cancel-delete')) {
            closeModal();
        }
    });

    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') closeModal();
    });
})();
