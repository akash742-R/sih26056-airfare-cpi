const API = ""; // Same origin (FastAPI serves both API and HTML)

function getUser() {
  const raw = localStorage.getItem("sih_user");
  return raw ? JSON.parse(raw) : null;
}

function logout() {
  localStorage.removeItem("sih_user");
  window.location.href = "/login.html";
}

function renderNavbar(activePage) {
  const user = getUser();
  const nav = document.getElementById("navbar");
  if (!nav) return;

  nav.innerHTML = `
    <div class="max-w-7xl mx-auto px-4 py-3 flex flex-wrap items-center justify-between gap-4">
      <a href="/index.html" class="flex items-center gap-2 font-bold text-lg text-white">
        <span class="bg-blue-600 px-2 py-1 rounded text-xs">SIH26056</span>
        AirfareCPI India
      </a>
      <div class="flex items-center gap-5 text-sm font-medium">
        <a href="/index.html" class="${activePage==='home'?'text-blue-400':'text-slate-300 hover:text-white'}">Live Tracker</a>
        <a href="/my-trips.html" class="${activePage==='trips'?'text-blue-400':'text-slate-300 hover:text-white'}">My Trips</a>
        ${user && user.role === 'admin' ? `<a href="/admin-cpi.html" class="${activePage==='admin'?'text-emerald-400':'text-emerald-300 hover:text-white'}">MoSPI Admin</a>` : ''}
        ${user
          ? `<span class="text-xs bg-slate-800 px-3 py-1.5 rounded-full text-slate-200">${user.name} (${user.role})</span>
             <button onclick="logout()" class="text-red-400 hover:text-red-300 text-xs">Logout</button>`
          : `<a href="/login.html" class="bg-blue-600 hover:bg-blue-500 text-white px-4 py-1.5 rounded-lg">Login / Sign Up</a>`
        }
      </div>
    </div>`;
}