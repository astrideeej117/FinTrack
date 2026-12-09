
// Shared API communication

async function apiRequest(endpoint, method = "GET", data = null) {

    const options = {
        method: method,
        headers: {
            "Accept": "application/json"
        }
    };

    if (data !== null) {
        options.headers["Content-Type"] = "application/json";
        options.body = JSON.stringify(data);
    }

    const response = await fetch("/api" + endpoint, options);

    if (!response.ok) {

        const error = await response.json().catch(() => ({}));

        let detail = error.detail;

        if (Array.isArray(detail)) {
            detail = detail.map(item => item.msg).join("; ");
        }

        throw new Error(
            detail || `Request failed: ${response.status}`
        );
    }

    if (response.status === 204) {
        return null;
    }

    return await response.json();
}


// Shared currency formatter

function formatCurrency(amountCents) {

    return new Intl.NumberFormat("en-CA", {
        style: "currency",
        currency: "CAD"
    }).format(amountCents / 100);
}
