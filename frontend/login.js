
(() => {

    const el = id => document.getElementById(id);

    let registering = false;

    const email = el("email");
    const password = el("password");
    const confirmation = el("password-confirmation");
    const confirmationGroup = el("confirmation-group");

    const submit = el("submit-button");
    const toggle = el("switch-mode");
    const message = el("login-message");
    const matchMessage = el("password-match");


    // Check whether passwords match

    function validatePasswords() {

        if (!registering) return true;

        if (!confirmation.value) {

            matchMessage.textContent = "";

            return false;
        }

        const match =
            password.value === confirmation.value;

        matchMessage.textContent = match
            ? "Passwords match."
            : "Passwords do not match.";

        matchMessage.className = match
            ? "password-valid"
            : "password-invalid";

        return match;
    }


    password.addEventListener(
        "input",
        validatePasswords
    );

    confirmation.addEventListener(
        "input",
        validatePasswords
    );


    // Show or hide passwords

    el("show-password").addEventListener(
        "change",
        event => {

            const type = event.target.checked
                ? "text"
                : "password";

            password.type = type;
            confirmation.type = type;
        }
    );


    // Switch between login and registration

    toggle.addEventListener("click", () => {

        registering = !registering;

        el("form-title").textContent = registering
            ? "Create an account"
            : "Welcome back";

        submit.textContent = registering
            ? "Create Account"
            : "Log in";

        toggle.textContent = registering
            ? "Log in"
            : "Create an account";

        el("switch-label").textContent = registering
            ? "Already registered?"
            : "New to FinTrack?";

        el("password-hint").hidden = !registering;

        confirmationGroup.hidden = !registering;

        confirmation.required = registering;
        confirmation.disabled = !registering;

        password.autocomplete = registering
            ? "new-password"
            : "current-password";

        password.minLength = registering ? 15 : 1;

        password.value = "";
        confirmation.value = "";

        password.type = "password";
        confirmation.type = "password";

        el("show-password").checked = false;

        message.textContent = "";
        matchMessage.textContent = "";
    });


    // Submit login or registration

    el("account-form").addEventListener(
        "submit",
        async event => {

            event.preventDefault();

            message.textContent = "";

            if (registering) {

                if (password.value.length < 15) {

                    message.textContent =
                        "Use at least 15 characters.";

                    return;
                }

                if (!validatePasswords()) {

                    message.textContent =
                        "Passwords do not match.";

                    return;
                }
            }


            // Prepare request body

            const credentials = {
                email: email.value.trim(),
                password: password.value
            };

            if (registering) {

                credentials.password_confirmation =
                    confirmation.value;
            }


            submit.disabled = true;
            toggle.disabled = true;

            try {

                const endpoint = registering
                    ? "/api/auth/register"
                    : "/api/auth/login";

                const response = await fetch(endpoint, {

                    method: "POST",

                    credentials: "same-origin",

                    headers: {
                        "Content-Type": "application/json"
                    },

                    body: JSON.stringify(credentials)
                });

                const data = await response.json()
                    .catch(() => ({}));

                if (!response.ok) {

                    const detail = Array.isArray(data.detail)
                        ? data.detail.map(item => item.msg)
                            .join("; ")
                        : data.detail;

                    throw new Error(
                        detail ||
                        "Request failed: " + response.status
                    );
                }

                window.location.replace("/");

            } catch (error) {

                message.textContent = error.message;

            } finally {

                submit.disabled = false;
                toggle.disabled = false;
            }
        }
    );

})();
