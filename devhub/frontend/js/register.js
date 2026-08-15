const API_BASE = window.DEVHUB_CONFIG.API_BASE;

document
.getElementById("registerBtn")
.addEventListener("click", register);

async function register() {

    const name = document.getElementById("name").value.trim();

    const email = document.getElementById("email").value.trim();

    const password = document.getElementById("password").value;

    if (!name || !email || !password) {

        alert("Please fill all fields");

        return;
    }

    try {

        const response = await fetch(
            `${API_BASE}/api/auth/register`,
            {
                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify({

                    name,

                    email,

                    password

                })
            }
        );

        const data = await response.json();

        if (!response.ok) {

            alert(data.detail);

            return;
        }

        localStorage.setItem(
            "devhub_token",
            data.token
        );

        if (data.user) {
            localStorage.setItem(
                "devhub_user",
                JSON.stringify(data.user)
            );
        }

        alert("Registration Successful!");

        window.location.href = "index.html";

    }

    catch (err) {

        console.error(err);

        alert("Registration Failed");

    }

}


































