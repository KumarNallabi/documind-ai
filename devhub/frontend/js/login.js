const API_BASE = window.DEVHUB_CONFIG.API_BASE;

let registerMode = false;

const form = document.getElementById("authForm");
const title = document.getElementById("formTitle");
const switchText = document.getElementById("switchText");
const switchMode = document.getElementById("switchMode");

const nameInput = document.getElementById("name");
const emailInput = document.getElementById("email");
const passwordInput = document.getElementById("password");

const submitBtn = document.getElementById("submitBtn");


// ----------------------------
// Toggle Login/Register
// ----------------------------

switchMode.addEventListener("click", function (e) {

    e.preventDefault();

    registerMode = !registerMode;

    if (registerMode) {

        title.innerText = "Register";

        submitBtn.innerText = "Register";

        nameInput.style.display = "block";

        switchText.innerHTML =
            'Already have an account? <a href="#" id="switchMode">Login</a>';

    } else {

        title.innerText = "Login";

        submitBtn.innerText = "Login";

        nameInput.style.display = "none";

        switchText.innerHTML =
            'New user? <a href="#" id="switchMode">Register</a>';

    }

    // Rebind click because innerHTML recreates the link
    document.getElementById("switchMode").addEventListener("click", arguments.callee);

});


// ----------------------------
// Submit
// ----------------------------

form.addEventListener("submit", async function (e) {

    e.preventDefault();

    const email = emailInput.value.trim();
    const password = passwordInput.value.trim();

    try {

        // ---------------- REGISTER ----------------

        if (registerMode) {

            const name = nameInput.value.trim();

            const registerResponse = await fetch(
                API_BASE + "/api/auth/register",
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

            const registerData = await registerResponse.json();

            if (!registerResponse.ok) {

                alert(registerData.detail || "Registration failed");

                return;
            }

            alert("Registration Successful!");

        }


        // ---------------- LOGIN ----------------

        const loginResponse = await fetch(
            API_BASE + "/api/auth/login",
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    email,
                    password
                })
            }
        );

        const loginData = await loginResponse.json();

        if (!loginResponse.ok) {

            alert(loginData.detail || "Login failed");

            return;

        }

        localStorage.setItem(
            "devhub_token",
            loginData.token
        );

        if (loginData.user) {
            localStorage.setItem(
                "devhub_user",
                JSON.stringify(loginData.user)
            );
        }

        window.location.href = "index.html";

    }

    catch (err) {

        console.error(err);

        alert("Cannot connect to backend.");

    }

});