// Live "used / max" counter under every textarea that has a maxlength
(function () {
    document.querySelectorAll('textarea[maxlength]').forEach(field => {
        const counter = document.createElement('div');
        counter.className = 'char-count';
        field.after(counter);

        function update() {
            counter.textContent = field.value.length + ' / ' + field.maxLength;
        }

        field.addEventListener('input', update);
        // Also covers text the browser restores after Back or a reload
        window.addEventListener('pageshow', update);
        update();
    });
})();
