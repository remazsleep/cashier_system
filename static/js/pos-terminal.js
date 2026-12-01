(function () {
  "use strict";

  const cfg = window.POS_CONFIG;
  const initialScript = document.getElementById("pos-initial-products");
  if (!cfg || !initialScript) return;

  const catalogMap = new Map();
  const initialProducts = JSON.parse(initialScript.textContent);
  initialProducts.forEach(function (p) {
    catalogMap.set(p.id, p);
  });

  // Cart state: Map<productId, { product, quantity, itemDiscount }>
  const cart = new Map();
  let selectedCategoryId = "";
  let searchDebounceTimer = null;
  let isSubmittingSale = false;

  const productGrid = document.getElementById("posProductGrid");
  const barcodeInput = document.getElementById("posBarcodeInput");
  const barcodeBtn = document.getElementById("posBarcodeBtn");
  const searchInput = document.getElementById("posProductSearchInput");
  const cartContainer = document.getElementById("posCartContainer");
  const orderDiscountInput = document.getElementById("posOrderDiscountInput");
  const subtotalDisplay = document.getElementById("posSubtotalDisplay");
  const discountDisplay = document.getElementById("posDiscountDisplay");
  const vatDisplay = document.getElementById("posVatDisplay");
  const grandTotalDisplay = document.getElementById("posGrandTotalDisplay");
  const openPaymentBtn = document.getElementById("posOpenPaymentBtn");
  const clearCartBtn = document.getElementById("posClearCartBtn");
  const feedbackBanner = document.getElementById("posFeedbackBanner");

  function showFeedback(message, type) {
    if (!feedbackBanner) return;
    feedbackBanner.className = "alert alert-" + (type || "info") + " pos-card py-2 px-3 mb-3 small";
    feedbackBanner.textContent = message;
    feedbackBanner.classList.remove("d-none");
    window.clearTimeout(feedbackBanner._hideTimer);
    feedbackBanner._hideTimer = window.setTimeout(function () {
      feedbackBanner.classList.add("d-none");
    }, 5500);
  }

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text == null ? "" : String(text);
    return div.innerHTML;
  }

  function renderProductGrid(products) {
    if (!productGrid) return;
    if (!products || products.length === 0) {
      productGrid.innerHTML =
        '<div class="col-12"><div class="pos-card pos-empty-state"><i class="bi bi-search"></i>' +
        '<div class="fw-semibold text-dark">No matching products</div></div></div>';
      return;
    }

    productGrid.innerHTML = products
      .map(function (p) {
        catalogMap.set(p.id, p);
        const outOfStock = !cfg.allowNegativeStock && p.current_stock <= 0;
        const thumbHtml = p.image_url
          ? '<img src="' + escapeHtml(p.image_url) + '" alt="' + escapeHtml(p.name) + '">'
          : '<i class="bi bi-box-seam fs-2 text-muted"></i>';
        const stockBadgeClass =
          p.current_stock <= 0
            ? "text-bg-danger-subtle text-danger"
            : p.current_stock <= p.minimum_stock
            ? "text-bg-warning-subtle text-warning"
            : "text-bg-success-subtle text-success";

        return (
          '<div class="col-6 col-md-4">' +
          '  <div class="pos-product-tile ' + (outOfStock ? "out-of-stock" : "") + '" data-product-id="' + p.id + '">' +
          "    <div>" +
          '      <div class="pos-product-thumb">' + thumbHtml + "</div>" +
          '      <div class="fw-semibold small text-dark text-truncate" title="' + escapeHtml(p.name) + '">' + escapeHtml(p.name) + "</div>" +
          '      <div class="small text-muted tabular-nums">' + escapeHtml(p.sku) + "</div>" +
          "    </div>" +
          '    <div class="d-flex align-items-center justify-content-between mt-2 pt-2 border-top">' +
          '      <span class="fw-bold text-primary small tabular-nums">' + cfg.currency + " " + escapeHtml(p.effective_price) + "</span>" +
          '      <span class="badge ' + stockBadgeClass + ' tabular-nums">' + p.current_stock + " in stock</span>" +
          "    </div>" +
          "  </div>" +
          "</div>"
        );
      })
      .join("");
  }

  function addProductToCart(product, incrementBy) {
    const qtyToAdd = incrementBy || 1;
    const existing = cart.get(product.id);
    const nextQty = (existing ? existing.quantity : 0) + qtyToAdd;

    if (!cfg.allowNegativeStock && nextQty > product.current_stock) {
      showFeedback(
        "Insufficient stock for " + product.name + " (available: " + product.current_stock + ").",
        "warning"
      );
      return;
    }

    cart.set(product.id, {
      product: product,
      quantity: nextQty,
      itemDiscount: existing ? existing.itemDiscount : "0.00"
    });
    syncCartWithBackend();
  }

  function renderCart(lines, totals) {
    if (!cartContainer) return;
    if (!lines || lines.length === 0) {
      cartContainer.innerHTML =
        '<div class="pos-empty-state py-4"><i class="bi bi-cart"></i>' +
        '<div class="fw-semibold text-dark small">Cart is empty</div>' +
        '<div class="small">Click a product card or scan a barcode to start a sale.</div></div>';
      subtotalDisplay.textContent = cfg.currency + " 0.00";
      discountDisplay.textContent = "- " + cfg.currency + " 0.00";
      vatDisplay.textContent = cfg.currency + " 0.00";
      grandTotalDisplay.textContent = cfg.currency + " 0.00";
      openPaymentBtn.disabled = true;
      openPaymentBtn.dataset.grandTotal = "0.00";
      return;
    }

    cartContainer.innerHTML = lines
      .map(function (line) {
        return (
          '<div class="p-2 border-bottom" data-cart-pid="' + line.product_id + '">' +
          '  <div class="d-flex justify-content-between align-items-start gap-2">' +
          "    <div>" +
          '      <div class="fw-semibold small">' + escapeHtml(line.product_name) + "</div>" +
          '      <div class="small text-muted tabular-nums">' + cfg.currency + " " + line.unit_price + " &times; " + line.quantity + " (VAT " + line.tax_rate + "%)</div>" +
          "    </div>" +
          '    <div class="text-end">' +
          '      <div class="fw-bold small tabular-nums">' + cfg.currency + " " + line.line_total + "</div>" +
          '      <button type="button" class="btn btn-link btn-sm text-danger p-0 small pos-remove-item" data-pid="' + line.product_id + '">Remove</button>' +
          "    </div>" +
          "  </div>" +
          '  <div class="d-flex align-items-center justify-content-between gap-2 mt-2">' +
          '    <div class="btn-group btn-group-sm" role="group">' +
          '      <button type="button" class="btn btn-light border pos-qty-dec" data-pid="' + line.product_id + '">-</button>' +
          '      <span class="btn btn-light border disabled text-dark fw-semibold tabular-nums">' + line.quantity + "</span>" +
          '      <button type="button" class="btn btn-light border pos-qty-inc" data-pid="' + line.product_id + '">+</button>' +
          "    </div>" +
          '    <div class="d-flex align-items-center gap-1">' +
          '      <span class="small text-muted">Disc:</span>' +
          '      <input type="number" class="form-control form-control-sm text-end tabular-nums pos-item-disc" style="width: 78px;" step="0.01" min="0.00" data-pid="' + line.product_id + '" value="' + line.item_discount + '"' + (cfg.canApplyDiscount ? "" : " disabled") + ">" +
          "    </div>" +
          "  </div>" +
          "</div>"
        );
      })
      .join("");

    subtotalDisplay.textContent = cfg.currency + " " + totals.subtotal;
    discountDisplay.textContent = "- " + cfg.currency + " " + totals.total_discount;
    vatDisplay.textContent = cfg.currency + " " + totals.tax_total;
    grandTotalDisplay.textContent = cfg.currency + " " + totals.grand_total;
    openPaymentBtn.disabled = false;
    openPaymentBtn.dataset.grandTotal = totals.grand_total;
  }

  function syncCartWithBackend() {
    if (cart.size === 0) {
      renderCart([], null);
      return;
    }

    const itemsPayload = [];
    cart.forEach(function (entry, pid) {
      itemsPayload.push({
        product_id: pid,
        quantity: entry.quantity,
        item_discount: entry.itemDiscount
      });
    });

    fetch(cfg.previewUrl, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": window.PosUI ? window.PosUI.getCsrfToken() : ""
      },
      body: JSON.stringify({
        items: itemsPayload,
        order_discount: orderDiscountInput ? orderDiscountInput.value : "0.00"
      })
    })
      .then(function (resp) {
        return resp.json().then(function (data) {
          return { ok: resp.ok, data: data };
        });
      })
      .then(function (result) {
        if (!result.ok || !result.data.ok) {
          showFeedback(result.data.error || "Unable to update cart totals.", "danger");
          return;
        }
        renderCart(result.data.lines, result.data.totals);
      })
      .catch(function (err) {
        console.error(err);
      });
  }

  function fetchProducts() {
    const params = new URLSearchParams();
    if (searchInput && searchInput.value.trim()) {
      params.set("q", searchInput.value.trim());
    }
    if (selectedCategoryId) {
      params.set("category", selectedCategoryId);
    }

    fetch(cfg.searchUrl + "?" + params.toString())
      .then(function (resp) {
        return resp.json();
      })
      .then(function (data) {
        if (data.ok) {
          renderProductGrid(data.products);
        }
      });
  }

  function lookupBarcode() {
    if (!barcodeInput) return;
    const code = barcodeInput.value.trim();
    if (!code) return;

    fetch(cfg.barcodeUrl + "?barcode=" + encodeURIComponent(code))
      .then(function (resp) {
        return resp.json().then(function (data) {
          return { ok: resp.ok, data: data };
        });
      })
      .then(function (result) {
        if (!result.ok || !result.data.ok) {
          showFeedback(result.data.error || "Barcode not found.", "warning");
          barcodeInput.select();
          return;
        }
        catalogMap.set(result.data.product.id, result.data.product);
        addProductToCart(result.data.product, 1);
        barcodeInput.value = "";
        barcodeInput.focus();
      });
  }

  renderProductGrid(initialProducts);

  if (productGrid) {
    productGrid.addEventListener("click", function (event) {
      const tile = event.target.closest(".pos-product-tile");
      if (!tile || tile.classList.contains("out-of-stock")) return;
      const pid = parseInt(tile.getAttribute("data-product-id"), 10);
      const product = catalogMap.get(pid);
      if (product) {
        addProductToCart(product, 1);
      }
    });
  }

  if (barcodeInput) {
    barcodeInput.addEventListener("keydown", function (event) {
      if (event.key === "Enter") {
        event.preventDefault();
        lookupBarcode();
      }
    });
  }

  if (barcodeBtn) {
    barcodeBtn.addEventListener("click", lookupBarcode);
  }

  document.addEventListener("keydown", function (event) {
    if (event.key === "F2" && barcodeInput) {
      event.preventDefault();
      barcodeInput.focus();
      barcodeInput.select();
    }
  });

  if (searchInput) {
    searchInput.addEventListener("input", function () {
      window.clearTimeout(searchDebounceTimer);
      searchDebounceTimer = window.setTimeout(fetchProducts, 220);
    });
  }

  document.querySelectorAll(".pos-cat-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      document.querySelectorAll(".pos-cat-btn").forEach(function (b) {
        b.classList.remove("btn-primary", "active");
        b.classList.add("btn-light", "border");
      });
      btn.classList.remove("btn-light", "border");
      btn.classList.add("btn-primary", "active");
      selectedCategoryId = btn.getAttribute("data-category-id") || "";
      fetchProducts();
    });
  });

  if (cartContainer) {
    cartContainer.addEventListener("click", function (event) {
      const incBtn = event.target.closest(".pos-qty-inc");
      const decBtn = event.target.closest(".pos-qty-dec");
      const remBtn = event.target.closest(".pos-remove-item");

      if (incBtn) {
        const pid = parseInt(incBtn.getAttribute("data-pid"), 10);
        const item = cart.get(pid);
        if (item) addProductToCart(item.product, 1);
      } else if (decBtn) {
        const pid = parseInt(decBtn.getAttribute("data-pid"), 10);
        const item = cart.get(pid);
        if (item) {
          if (item.quantity <= 1) {
            cart.delete(pid);
          } else {
            item.quantity -= 1;
          }
          syncCartWithBackend();
        }
      } else if (remBtn) {
        const pid = parseInt(remBtn.getAttribute("data-pid"), 10);
        cart.delete(pid);
        syncCartWithBackend();
      }
    });

    cartContainer.addEventListener("change", function (event) {
      const discInput = event.target.closest(".pos-item-disc");
      if (discInput) {
        const pid = parseInt(discInput.getAttribute("data-pid"), 10);
        const item = cart.get(pid);
        if (item) {
          item.itemDiscount = discInput.value || "0.00";
          syncCartWithBackend();
        }
      }
    });
  }

  if (orderDiscountInput) {
    orderDiscountInput.addEventListener("change", syncCartWithBackend);
  }

  if (clearCartBtn) {
    clearCartBtn.addEventListener("click", function () {
      cart.clear();
      if (orderDiscountInput) orderDiscountInput.value = "0.00";
      syncCartWithBackend();
    });
  }

  // Payment & Split-Payment Modal
  const paymentModalEl = document.getElementById("posPaymentModal");
  const paymentRowsContainer = document.getElementById("posPaymentRows");
  const addSplitBtn = document.getElementById("posAddSplitPaymentBtn");
  const modalAmountDue = document.getElementById("modalAmountDue");
  const modalTotalPaid = document.getElementById("modalTotalPaid");
  const modalBalanceStatus = document.getElementById("modalBalanceStatus");
  const paymentErrorBox = document.getElementById("posPaymentError");
  const completeSaleBtn = document.getElementById("posCompleteSaleBtn");
  const customerSelect = document.getElementById("posCustomerSelect");

  function recalculatePaymentModal() {
    const due = parseFloat(openPaymentBtn.dataset.grandTotal || "0") || 0;
    let paid = 0;
    paymentRowsContainer.querySelectorAll(".pos-pay-amount").forEach(function (inp) {
      paid += parseFloat(inp.value || "0") || 0;
    });
    modalTotalPaid.textContent = cfg.currency + " " + paid.toFixed(2);
    const diff = paid - due;
    if (diff >= -0.0001) {
      modalBalanceStatus.textContent = "Change: " + cfg.currency + " " + Math.max(0, diff).toFixed(2);
      modalBalanceStatus.className = "fw-bold text-success";
    } else {
      modalBalanceStatus.textContent = "Remaining: " + cfg.currency + " " + Math.abs(diff).toFixed(2);
      modalBalanceStatus.className = "fw-bold text-danger";
    }
  }

  function addPaymentLine(defaultMethod, defaultAmount) {
    const row = document.createElement("div");
    row.className = "row g-2 align-items-center pos-payment-row";
    row.innerHTML =
      '<div class="col-5">' +
      '  <select class="form-select form-select-sm pos-pay-method">' +
      '    <option value="cash"' + (defaultMethod === "cash" ? " selected" : "") + ">Cash</option>" +
      '    <option value="card"' + (defaultMethod === "card" ? " selected" : "") + ">Credit/Debit Card</option>" +
      '    <option value="bank_transfer"' + (defaultMethod === "bank_transfer" ? " selected" : "") + ">Bank Transfer</option>" +
      '    <option value="other"' + (defaultMethod === "other" ? " selected" : "") + ">Other</option>" +
      "  </select>" +
      "</div>" +
      '<div class="col-5">' +
      '  <input type="number" class="form-control form-control-sm text-end tabular-nums pos-pay-amount" step="0.01" min="0.01" value="' + defaultAmount + '">' +
      "</div>" +
      '<div class="col-2 text-end">' +
      '  <button type="button" class="btn btn-sm btn-outline-danger pos-remove-pay-row"><i class="bi bi-x"></i></button>' +
      "</div>";
    paymentRowsContainer.appendChild(row);
    recalculatePaymentModal();
  }

  if (openPaymentBtn && paymentModalEl) {
    openPaymentBtn.addEventListener("click", function () {
      if (paymentErrorBox) paymentErrorBox.classList.add("d-none");
      const due = openPaymentBtn.dataset.grandTotal || "0.00";
      modalAmountDue.textContent = cfg.currency + " " + due;
      paymentRowsContainer.innerHTML = "";
      addPaymentLine("cash", due);
      const modal = window.bootstrap.Modal.getOrCreateInstance(paymentModalEl);
      modal.show();
    });
  }

  if (addSplitBtn) {
    addSplitBtn.addEventListener("click", function () {
      addPaymentLine("card", "0.00");
    });
  }

  if (paymentRowsContainer) {
    paymentRowsContainer.addEventListener("input", recalculatePaymentModal);
    paymentRowsContainer.addEventListener("click", function (event) {
      const rem = event.target.closest(".pos-remove-pay-row");
      if (rem && paymentRowsContainer.children.length > 1) {
        rem.closest(".pos-payment-row").remove();
        recalculatePaymentModal();
      }
    });
  }

  if (completeSaleBtn && cfg.checkoutUrl) {
    completeSaleBtn.addEventListener("click", function () {
      if (isSubmittingSale) return;
      isSubmittingSale = true;
      completeSaleBtn.disabled = true;
      if (paymentErrorBox) paymentErrorBox.classList.add("d-none");

      const itemsPayload = [];
      cart.forEach(function (entry, pid) {
        itemsPayload.push({
          product_id: pid,
          quantity: entry.quantity,
          item_discount: entry.itemDiscount
        });
      });

      const paymentsPayload = [];
      paymentRowsContainer.querySelectorAll(".pos-payment-row").forEach(function (row) {
        paymentsPayload.push({
          method: row.querySelector(".pos-pay-method").value,
          amount: row.querySelector(".pos-pay-amount").value
        });
      });

      if (window.PosUI) window.PosUI.setLoading(true);

      fetch(cfg.checkoutUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": window.PosUI ? window.PosUI.getCsrfToken() : ""
        },
        body: JSON.stringify({
          checkout_token: cfg.checkoutToken,
          customer_id: customerSelect ? customerSelect.value || null : null,
          order_discount: orderDiscountInput ? orderDiscountInput.value || "0.00" : "0.00",
          items: itemsPayload,
          payments: paymentsPayload
        })
      })
        .then(function (resp) {
          return resp.json().then(function (data) {
            return { ok: resp.ok, data: data };
          });
        })
        .then(function (result) {
          if (!result.ok || !result.data.ok) {
            if (paymentErrorBox) {
              paymentErrorBox.textContent = result.data.error || "Checkout failed.";
              paymentErrorBox.classList.remove("d-none");
            }
            return;
          }

          const saleInfo = result.data.sale;
          cfg.checkoutToken = result.data.next_checkout_token || cfg.checkoutToken;
          cart.clear();
          if (orderDiscountInput) orderDiscountInput.value = "0.00";
          if (customerSelect) customerSelect.value = "";
          syncCartWithBackend();
          fetchProducts();

          const modal = window.bootstrap.Modal.getInstance(paymentModalEl);
          if (modal) modal.hide();

          showFeedback(
            "Sale " + saleInfo.invoice_number + " completed! Change: " + cfg.currency + " " + saleInfo.change_amount + ".",
            "success"
          );

          if (saleInfo.receipt_url) {
            window.open(saleInfo.receipt_url, "_blank", "noopener");
          }
        })
        .catch(function (err) {
          console.error(err);
          if (paymentErrorBox) {
            paymentErrorBox.textContent = "Network error while completing checkout.";
            paymentErrorBox.classList.remove("d-none");
          }
        })
        .finally(function () {
          isSubmittingSale = false;
          completeSaleBtn.disabled = false;
          if (window.PosUI) window.PosUI.setLoading(false);
        });
    });
  }

  // Quick Customer Modal
  const quickCustomerForm = document.getElementById("quickCustomerForm");
  const quickCustomerError = document.getElementById("quickCustomerError");

  if (quickCustomerForm) {
    quickCustomerForm.addEventListener("submit", function (event) {
      event.preventDefault();
      quickCustomerError.classList.add("d-none");
      const formData = new FormData(quickCustomerForm);
      fetch(cfg.quickCustomerUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": window.PosUI ? window.PosUI.getCsrfToken() : ""
        },
        body: JSON.stringify({
          full_name: formData.get("full_name"),
          phone: formData.get("phone"),
          email: formData.get("email")
        })
      })
        .then(function (resp) {
          return resp.json().then(function (data) {
            return { ok: resp.ok, data: data };
          });
        })
        .then(function (result) {
          if (!result.ok || !result.data.ok) {
            quickCustomerError.textContent = result.data.error || "Could not register customer.";
            quickCustomerError.classList.remove("d-none");
            return;
          }
          const c = result.data.customer;
          const opt = document.createElement("option");
          opt.value = c.id;
          opt.textContent = c.full_name + " (" + c.phone + ")";
          customerSelect.appendChild(opt);
          customerSelect.value = String(c.id);
          quickCustomerForm.reset();
          const modal = window.bootstrap.Modal.getInstance(document.getElementById("quickCustomerModal"));
          if (modal) modal.hide();
          showFeedback("Customer '" + c.full_name + "' registered and selected.", "success");
        });
    });
  }
})();