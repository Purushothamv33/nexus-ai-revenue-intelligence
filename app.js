const $ = (id) => document.getElementById(id);

const session = {
  token: localStorage.getItem("nexus_token"),
  role: localStorage.getItem("nexus_role"),
  email: localStorage.getItem("nexus_email"),
};

async function api(path, { method = "GET", json, form } = {}) {
  const headers = {};
  if (session.token) headers.Authorization = `Bearer ${session.token}`;

  let body;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  } else if (form !== undefined) {
    body = form;
  }

  const res = await fetch(path, { method, headers, body });
  const isJson = (res.headers.get("content-type") || "").includes("application/json");
  const data = isJson ? await res.json() : null;

  if (!res.ok) throw new Error(errorMessage(data?.detail, res.statusText));
  return data;
}

// FastAPI returns validation errors as a list; turn them into readable sentences.
function errorMessage(detail, fallback) {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        const field = (item.loc || []).slice(1).join(".");
        return field ? `${field}: ${item.msg}` : item.msg;
      })
      .join("; ");
  }
  return fallback || "Something went wrong";
}

function showJson(el, value) {
  el.textContent = JSON.stringify(value, null, 2);
}

async function runInto(el, fn) {
  el.textContent = "Working...";
  try {
    showJson(el, await fn());
  } catch (err) {
    el.textContent = "Error: " + err.message;
  }
}

function renderTable(container, columns, rows) {
  container.textContent = "";
  const table = document.createElement("table");
  const headRow = table.createTHead().insertRow();
  columns.forEach((name) => {
    const th = document.createElement("th");
    th.textContent = name;
    headRow.appendChild(th);
  });
  const body = table.createTBody();
  rows.slice(0, 200).forEach((row) => {
    const tr = body.insertRow();
    row.forEach((value) => {
      tr.insertCell().textContent = value === null ? "" : String(value);
    });
  });
  container.appendChild(table);
}

function setSession(data, email) {
  session.token = data.access_token;
  session.role = data.role;
  session.email = email;
  localStorage.setItem("nexus_token", data.access_token);
  localStorage.setItem("nexus_role", data.role);
  localStorage.setItem("nexus_email", email);
  renderSession();
}

function clearSession() {
  localStorage.removeItem("nexus_token");
  localStorage.removeItem("nexus_role");
  localStorage.removeItem("nexus_email");
  location.reload();
}

function renderSession() {
  const signedIn = Boolean(session.token);
  $("auth").hidden = signedIn;
  $("app").hidden = !signedIn;
  $("session").hidden = !signedIn;
  $("admin-card").hidden = session.role !== "admin";
  $("who").textContent = signedIn ? `${session.email} (${session.role})` : "";
}

$("register-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const email = fd.get("email");
  $("auth-msg").textContent = "";
  try {
    const data = await api("/api/auth/register", {
      method: "POST",
      json: {
        tenant_name: fd.get("tenant_name"),
        email,
        password: fd.get("password"),
      },
    });
    setSession(data, email);
  } catch (err) {
    $("auth-msg").textContent = err.message;
  }
});

$("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const email = fd.get("email");
  $("auth-msg").textContent = "";
  try {
    const data = await api("/api/auth/login", {
      method: "POST",
      json: { email, password: fd.get("password") },
    });
    setSession(data, email);
  } catch (err) {
    $("auth-msg").textContent = err.message;
  }
});

$("logout").addEventListener("click", clearSession);

$("upload-form").addEventListener("submit", (e) => {
  e.preventDefault();
  runInto($("upload-out"), () =>
    api("/api/data/upload", { method: "POST", form: new FormData(e.target) })
  );
});

$("btn-summary").addEventListener("click", () =>
  runInto($("analytics-out"), () => api("/api/analytics/summary"))
);
$("btn-forecast").addEventListener("click", () =>
  runInto($("analytics-out"), () => api("/api/analytics/forecast"))
);
$("btn-churn").addEventListener("click", () =>
  runInto($("analytics-out"), () => api("/api/analytics/churn"))
);

$("query-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const question = new FormData(e.target).get("question");
  $("query-sql").textContent = "Working...";
  $("query-table").textContent = "";
  try {
    const data = await api("/api/query", { method: "POST", json: { question } });
    $("query-sql").textContent = data.sql;
    renderTable($("query-table"), data.columns, data.rows);
  } catch (err) {
    $("query-sql").textContent = "Error: " + err.message;
  }
});

$("doc-upload-form").addEventListener("submit", (e) => {
  e.preventDefault();
  runInto($("doc-out"), () =>
    api("/api/documents", { method: "POST", form: new FormData(e.target) })
  );
});

$("ask-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const question = new FormData(e.target).get("question");
  runInto($("doc-out"), () => api("/api/documents/ask", { method: "POST", json: { question } }));
});

$("user-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  $("user-msg").textContent = "";
  try {
    const user = await api("/api/auth/users", {
      method: "POST",
      json: {
        email: fd.get("email"),
        password: fd.get("password"),
        role: fd.get("role"),
      },
    });
    $("user-msg").textContent = `Created ${user.email} as ${user.role}.`;
    e.target.reset();
  } catch (err) {
    $("user-msg").textContent = err.message;
  }
});

renderSession();
