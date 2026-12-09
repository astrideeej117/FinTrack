(() => {
    const el = id => document.getElementById(id);
    const email = el('email'), password = el('password'), confirmation = el('password-confirmation');
    const token = el('token'), message = el('login-message'), submit = el('submit-button');
    const toggle = el('switch-mode'), forgot = el('forgot-link'), resend = el('resend-link');
    const modes = {
        login: ['Welcome back', 'Log in', ''],
        register: ['Create an account', 'Create account', 'Verify your email before you can sign in.'],
        verify: ['Verify your email', 'Verify email', 'Paste the token from your email and enter your account password.'],
        forgot: ['Forgot password?', 'Request recovery token', 'Enter your account email to request a password reset.'],
        reset: ['Reset password', 'Reset password', 'Paste your recovery token and choose a new password.']
    };
    let mode = 'login', busy = false;
    function showMessage(text, success = false) {
        message.textContent = text;
        message.classList.toggle('success', success);
    }
    function group(id, field, visible) {
        el(id).hidden = !visible;
        field.disabled = !visible;
        field.required = visible;
    }
    function checkMatch() {
        if (confirmation.disabled) return true;
        const match = password.value === confirmation.value && !!confirmation.value;
        el('password-match').textContent = confirmation.value ? (match ? 'Passwords match.' : 'Passwords do not match.') : '';
        el('password-match').className = match ? 'valid' : 'invalid';
        return match;
    }
    function setMode(next) {
        mode = next;
        const [title, button, hint] = modes[mode];
        const newPassword = mode === 'register' || mode === 'reset';
        el('form-title').textContent = title;
        submit.textContent = button;
        el('mode-hint').textContent = hint;
        el('mode-hint').hidden = !hint;
        group('password-group', password, mode !== 'forgot');
        group('confirmation-group', confirmation, newPassword);
        group('token-group', token, mode === 'verify' || mode === 'reset');
        el('password-hint').hidden = !newPassword;
        el('show-group').hidden = mode === 'forgot';
        password.minLength = newPassword ? 15 : 1;
        password.autocomplete = newPassword ? 'new-password' : 'current-password';
        el('password-label').textContent = mode === 'reset' ? 'New password' : 'Password';
        toggle.textContent = mode === 'login' ? 'Create an account' : 'Back to login';
        el('switch-label').textContent = mode === 'login' ? 'New to FinTrack?' : '';
        forgot.hidden = mode !== 'login' && mode !== 'verify' && mode !== 'reset';
        resend.hidden = mode !== 'verify';
        password.value = confirmation.value = token.value = '';
        password.type = confirmation.type = 'password';
        el('show-password').checked = false;
        checkMatch();
        showMessage('');
    }
    async function request(endpoint, body) {
        const response = await fetch('/api/auth/' + endpoint, {
            method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
            const detail = Array.isArray(data.detail) ? data.detail.map(x => x.msg).join('; ') : data.detail;
            throw new Error(detail || 'Request failed: ' + response.status);
        }
        return data;
    }
    function setBusy(value) {
        busy = value;
        submit.disabled = toggle.disabled = forgot.disabled = resend.disabled = value;
    }
    toggle.addEventListener('click', () => setMode(mode === 'login' ? 'register' : 'login'));
    forgot.addEventListener('click', () => setMode('forgot'));
    password.addEventListener('input', checkMatch);
    confirmation.addEventListener('input', checkMatch);
    el('show-password').addEventListener('change', event => {
        password.type = confirmation.type = event.target.checked ? 'text' : 'password';
    });
    resend.addEventListener('click', async () => {
        if (busy || !email.reportValidity() || !password.reportValidity()) return;
        setBusy(true);
        try {
            const data = await request('login', {email: email.value.trim(), password: password.value});
            if (!data.verification_required) { window.location.replace('/'); return; }
            showMessage('Check your inbox. A new token can be requested once per minute.', true);
        } catch (error) { showMessage(error.message); }
        finally { setBusy(false); }
    });
    el('account-form').addEventListener('submit', async event => {
        event.preventDefault();
        if (busy) return;
        showMessage('');
        if (!checkMatch()) { showMessage('Passwords do not match.'); return; }
        const body = {email: email.value.trim()};
        if (!password.disabled) body.password = password.value;
        if (!confirmation.disabled) body.password_confirmation = confirmation.value;
        if (!token.disabled) body.token = token.value.trim();
        const endpoint = {login:'login', register:'register', verify:'verify', forgot:'forgot-password', reset:'reset-password'}[mode];
        setBusy(true);
        try {
            const data = await request(endpoint, body);
            if (mode === 'register' || (mode === 'login' && data.verification_required)) {
                const wasRegister = mode === 'register';
                setMode('verify');
                showMessage(wasRegister ? 'If registration can proceed, check your inbox. Already registered? Log in or reset your password.' : 'Check your inbox for a verification token.', true);
            } else if (mode === 'forgot') {
                setMode('reset'); showMessage(data.message, true);
            } else if (mode === 'verify' || mode === 'reset') {
                setMode('login'); showMessage(data.message, true);
            } else { window.location.replace('/'); }
        } catch (error) { showMessage(error.message); }
        finally { setBusy(false); }
    });
    setMode('login');
})();
