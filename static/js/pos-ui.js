(function () {
  "use strict";

  const sidebar = document.getElementById("posSidebar");
  const backdrop = document.getElementById("posSidebarBackdrop");
  const toggleBtn = document.getElementById("posSidebarToggle");
  const closeBtn = document.getElementById("posSidebarClose");

  function openSidebar() {
    if (!sidebar) return;
    sidebar.classList.add("open");
    if (backdrop) backdrop.classList.add("show");
    document.body.classList.add("overflow-hidden");
  }

  function closeSidebar() {
    if (!sidebar) return;
    sidebar.classList.remove("open");
    if (backdrop) backdrop.classList.remove("show");
    document.body.classList.remove("overflow-hidden");
  }

  if (toggleBtn) {
    toggleBtn.addEventListener("click", function () {
      if (sidebar && sidebar.classList.contains("open")) {
        closeSidebar();
      } else {
        openSidebar();
      }
    });
  }

  if (closeBtn) {
    closeBtn.addEventListener("click", closeSidebar);
  }

  if (backdrop) {
    backdrop.addEventListener("click", closeSidebar);
  }

  window.addEventListener("resize", function () {
    if (window.innerWidth >= 992) {
      closeSidebar();
    }
  });

  // Initialize Bootstrap Toasts automatically
  document.querySelectorAll(".toast").forEach(function (toastEl) {
    if (window.bootstrap && window.bootstrap.Toast) {
      const toast = new window.bootstrap.Toast(toastEl, { delay: 4500 });
      toast.show();
    }
  });

  // Global Confirmation Modal Handler via [data-pos-confirm]
  const confirmModalEl = document.getElementById("posConfirmModal");
  const confirmMessageEl = document.getElementById("posConfirmMessage");
  const confirmSubmitBtn = document.getElementById("posConfirmSubmitBtn");
  let pendingTriggerEl = null;

  document.addEventListener("click", function (event) {
    const trigger = event.target.closest("[data-pos-confirm]");
    if (!trigger) return;

    event.preventDefault();
    pendingTriggerEl = trigger;
    const message =
      trigger.getAttribute("data-pos-confirm") ||
      "Are you sure you want to proceed with this action?";

    if (confirmMessageEl) {
      confirmMessageEl.textContent = message;
    }

    if (confirmModalEl && window.bootstrap && window.bootstrap.Modal) {
      const modalInstance = window.bootstrap.Modal.getOrCreateInstance(confirmModalEl);
      modalInstance.show();
    }
  });

  if (confirmSubmitBtn) {
    confirmSubmitBtn.addEventListener("click", function () {
      if (!pendingTriggerEl) return;

      if (pendingTriggerEl.tagName === "A" && pendingTriggerEl.href) {
        window.location.href = pendingTriggerEl.href;
      } else if (pendingTriggerEl.form) {
        pendingTriggerEl.form.submit();
      } else if (typeof pendingTriggerEl.click === "function") {
        const cloneTarget = pendingTriggerEl;
        pendingTriggerEl = null;
        cloneTarget.removeAttribute("data-pos-confirm");
        cloneTarget.click();
      }

      if (confirmModalEl && window.bootstrap && window.bootstrap.Modal) {
        const modalInstance = window.bootstrap.Modal.getInstance(confirmModalEl);
        if (modalInstance) modalInstance.hide();
      }
    });
  }

  // Global Loading & CSRF Helpers for Fetch API
  window.PosUI = {
    setLoading: function (isLoading) {
      const overlay = document.getElementById("posLoadingOverlay");
      if (!overlay) return;
      if (isLoading) {
        overlay.classList.add("show");
      } else {
        overlay.classList.remove("show");
      }
    },
    getCsrfToken: function () {
      const name = "csrftoken=";
      const parts = document.cookie.split(";");
      for (let i = 0; i < parts.length; i += 1) {
        const part = parts[i].trim();
        if (part.indexOf(name) === 0) {
          return decodeURIComponent(part.substring(name.length));
        }
      }
      const input = document.querySelector('input[name="csrfmiddlewaretoken"]');
      return input ? input.value : "";
    },
  };
})();