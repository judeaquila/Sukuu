/* LearnSasa in-app notifications: bell dropdown, live polling, toasts. */
(function () {
  "use strict";

  const menu = document.getElementById("notification-menu");
  if (!menu) return;

  const bell = document.getElementById("notification-bell");
  const panel = document.getElementById("notification-panel");
  const badge = document.getElementById("notification-badge");
  const list = document.getElementById("notification-list");
  const markAllForm = document.getElementById("notification-mark-all-form");
  const toasts = document.getElementById("notification-toasts");

  const feedUrl = menu.dataset.feedUrl;
  if (!bell || !panel || !feedUrl) return;

  const REFRESH_MS = 10000;

  let latestId = parseInt(menu.dataset.latestId || "0", 10) || 0;
  let isOpen = false;

  // A notification for the chat currently on screen would duplicate the
  // message that the chat's own polling is already showing.
  const pathMatch = window.location.pathname.match(/^\/community\/([^/]+)\//);
  const activeCommunitySlug = pathMatch ? decodeURIComponent(pathMatch[1]) : "";

  function csrfToken() {
    const input = menu.querySelector("input[name='csrfmiddlewaretoken']");
    if (input && input.value) return input.value;
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  }

  function setOpen(open) {
    isOpen = open;
    panel.classList.toggle("hidden", !open);
    bell.setAttribute("aria-expanded", open ? "true" : "false");
    // Keep the dropdown clear while it is open; pending toasts return on close.
    if (toasts) toasts.classList.toggle("hidden", open);
  }

  function setBadge(count) {
    const total = Math.max(0, Number(count) || 0);
    if (badge) {
      badge.textContent = total > 99 ? "99+" : String(total);
      badge.classList.toggle("hidden", total <= 0);
    }
    bell.setAttribute(
      "aria-label",
      total > 0 ? `Notifications (${total} unread)` : "Notifications"
    );
    if (markAllForm) markAllForm.classList.toggle("hidden", total <= 0);
  }

  function applyPayload(data) {
    if (!data) return;
    if (typeof data.unread_count !== "undefined") setBadge(data.unread_count);
    if (typeof data.html === "string" && list) list.innerHTML = data.html;
    if (typeof data.latest_id !== "undefined") {
      latestId = Math.max(latestId, Number(data.latest_id) || 0);
    }
  }

  function showToast(item) {
    if (!toasts) return;
    const id = Number(item.id) || 0;
    if (!id || !item.unread) return;
    if (item.community_slug && item.community_slug === activeCommunitySlug) return;
    if (toasts.querySelector(`[data-toast-id="${id}"]`)) return;

    const card = document.createElement("div");
    card.className =
      "pointer-events-auto relative flex items-start gap-3 rounded-2xl border border-brand/20 bg-white p-3.5 pr-9 shadow-xl shadow-gray-900/10";
    card.dataset.toastId = String(id);
    card.setAttribute("role", "status");

    const avatar = document.createElement("span");
    avatar.className =
      "mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-gold text-xs font-extrabold text-gray-900";
    avatar.textContent = String(item.actor || "?").trim().charAt(0).toUpperCase() || "?";

    const link = document.createElement("a");
    link.href = item.url || "#";
    link.className = "min-w-0 flex-1 text-left";

    const headline = document.createElement("span");
    headline.className = "block text-xs leading-5 text-gray-600";
    const actor = document.createElement("strong");
    actor.className = "font-bold text-gray-900";
    actor.textContent = item.actor || "Someone";
    const community = document.createElement("strong");
    community.className = "font-semibold text-brand";
    community.textContent = item.community || "a community group";
    headline.append(actor, " sent a message in ", community);

    link.append(headline);
    if (item.excerpt) {
      const excerpt = document.createElement("span");
      excerpt.className = "mt-0.5 line-clamp-2 block text-xs leading-5 text-gray-500";
      excerpt.textContent = item.excerpt;
      link.append(excerpt);
    }

    const close = document.createElement("button");
    close.type = "button";
    close.className =
      "absolute right-2 top-2 rounded-lg p-1 text-gray-400 transition hover:bg-gray-100 hover:text-gray-600";
    close.setAttribute("aria-label", "Dismiss notification");
    close.innerHTML =
      '<svg class="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2"><path stroke-linecap="round" stroke-linejoin="round" d="M6 18 18 6M6 6l12 12"/></svg>';
    close.addEventListener("click", () => card.remove());

    card.append(avatar, link, close);
    toasts.append(card);
    window.setTimeout(() => card.remove(), 9000);
  }

  async function refresh() {
    try {
      const response = await fetch(feedUrl, {
        headers: {
          "X-Requested-With": "XMLHttpRequest",
          Accept: "application/json",
        },
        credentials: "same-origin",
      });
      if (!response.ok) return;
      const data = await response.json();
      const previousLatest = latestId;
      applyPayload(data);
      if (Array.isArray(data.notifications)) {
        data.notifications
          .filter((item) => (Number(item.id) || 0) > previousLatest)
          .sort((a, b) => Number(a.id) - Number(b.id))
          .forEach(showToast);
      }
    } catch (error) {
      /* Network hiccups are fine; the next poll will retry. */
    }
  }

  bell.addEventListener("click", (event) => {
    event.stopPropagation();
    setOpen(!isOpen);
  });

  panel.addEventListener("click", (event) => event.stopPropagation());

  document.addEventListener("click", (event) => {
    if (isOpen && !menu.contains(event.target)) setOpen(false);
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && isOpen) {
      setOpen(false);
      bell.focus();
    }
  });

  if (markAllForm) {
    markAllForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const button = markAllForm.querySelector("button");
      if (button) button.disabled = true;
      try {
        const response = await fetch(markAllForm.action, {
          method: "POST",
          headers: {
            "X-Requested-With": "XMLHttpRequest",
            Accept: "application/json",
            "X-CSRFToken": csrfToken(),
          },
          body: new FormData(markAllForm),
          credentials: "same-origin",
        });
        if (response.ok) {
          applyPayload(await response.json());
        }
      } catch (error) {
        /* Let the next poll correct the state. */
      } finally {
        if (button) button.disabled = false;
      }
    });
  }

  window.setInterval(() => {
    if (!document.hidden) refresh();
  }, REFRESH_MS);

  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) refresh();
  });
})();
