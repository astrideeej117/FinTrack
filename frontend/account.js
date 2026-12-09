(() => {
    const el = id => document.getElementById(id);
    const button = el('logout-button'), email = el('account-email'), message = el('account-message');
    if (!button) return;
    function showError(error) {
        if (message) { message.textContent = error.message; message.className = 'negative'; }
        else alert(error.message);
    }
    async function post(endpoint, body) {
        const options = {method:'POST', credentials:'same-origin'};
        if (body) { options.headers = {'Content-Type':'application/json'}; options.body = JSON.stringify(body); }
        const response = await fetch('/api/auth/' + endpoint, options);
        if (response.status === 401 && endpoint === 'logout') return;
        if (!response.ok) {
            const data = await response.json().catch(() => ({}));
            throw new Error(Array.isArray(data.detail) ? data.detail.map(x => x.msg).join('; ') : data.detail || 'Request failed: ' + response.status);
        }
    }
    button.addEventListener('click', async () => {
        button.disabled = true;
        try { await post('logout'); window.location.replace('/login.html'); }
        catch (error) { showError(error); button.disabled = false; }
    });
    fetch('/api/auth/me', {credentials:'same-origin'}).then(async response => {
        if (response.status === 401) { window.location.replace('/login.html'); return; }
        if (!response.ok) throw new Error('Unable to load account');
        const account = await response.json(); if (email) email.textContent = account.email;
    }).catch(showError);
    // Reuse existing settings form styling; no settings.html edits required.
    const section = document.createElement('div');
    section.className = 'password-section';
    section.innerHTML = `<h3>Change Password</h3><p>Changing your password signs you out of all devices.</p>
        <form id="change-password-form" class="wealth-form">
          <div class="form-group"><label for="current-password">Current password</label><input id="current-password" type="password" autocomplete="current-password" maxlength="128" required></div>
          <div class="form-group"><label for="new-password">New password</label><input id="new-password" type="password" autocomplete="new-password" minlength="15" maxlength="128" required></div>
          <div class="form-group"><label for="confirm-new-password">Confirm new password</label><input id="confirm-new-password" type="password" autocomplete="new-password" minlength="15" maxlength="128" required></div>
          <button type="submit" class="primary-button">Update Password</button>
        </form><p id="change-password-message" role="status"></p>`;
    (message || button.closest('.settings-row') || button).after(section);
    const form = el('change-password-form'), status = el('change-password-message'), submit = form.querySelector('button');
    form.addEventListener('submit', async event => {
        event.preventDefault(); status.textContent = ''; status.className = 'negative';
        if (el('new-password').value !== el('confirm-new-password').value) { status.textContent = 'Passwords do not match.'; return; }
        submit.disabled = true;
        try {
            await post('change-password', {current_password:el('current-password').value, password:el('new-password').value, password_confirmation:el('confirm-new-password').value});
            form.reset(); window.location.replace('/login.html');
        } catch (error) { status.textContent = error.message; }
        finally { submit.disabled = false; }
    });
})();
