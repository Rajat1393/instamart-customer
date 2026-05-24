/* =========================================================
   InstaGrocery Customer App — app.js
   ========================================================= */

'use strict';

// ----- Service Worker Registration -----------------------
if ('serviceWorker' in navigator) {
  window.addEventListener('load', function () {
    navigator.serviceWorker.register('/sw.js', { scope: '/' })
      .then(function (reg) {
        console.log('[SW] Registered, scope:', reg.scope);
      })
      .catch(function (err) {
        console.warn('[SW] Registration failed:', err);
      });
  });
}

// ----- CSRF Token helper ---------------------------------
function getCsrfToken() {
  const meta = document.querySelector('meta[name="csrf-token"]');
  return meta ? meta.getAttribute('content') : '';
}

// ----- Cart Badge Update ---------------------------------
function updateCartBadge(count) {
  const badges = document.querySelectorAll('.cart-badge, .cart-badge-bottom');
  badges.forEach(function (badge) {
    if (count > 0) {
      badge.textContent = count;
      badge.style.display = '';
    } else {
      badge.style.display = 'none';
    }
  });

  // If there's no badge and count > 0, create one
  if (count > 0) {
    const cartLinks = document.querySelectorAll('a[href*="/cart"]');
    cartLinks.forEach(function (link) {
      if (!link.querySelector('.cart-badge') && link.classList.contains('text-white')) {
        const badge = document.createElement('span');
        badge.className = 'cart-badge badge rounded-pill bg-danger';
        badge.textContent = count;
        link.style.position = 'relative';
        link.appendChild(badge);
      }
    });
  }
}

// ----- Add to Cart AJAX ----------------------------------
function addToCart(productId, quantity, btn) {
  quantity = quantity || 1;
  const csrfToken = getCsrfToken();

  // Visual feedback
  if (btn) {
    btn.disabled = true;
    const original = btn.innerHTML;
    btn.innerHTML = '<span class="spinner-border spinner-border-sm" role="status"></span>';

    fetch('/cart/add', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': csrfToken,
      },
      body: JSON.stringify({ product_id: productId, quantity: quantity }),
    })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        btn.disabled = false;
        if (data.success) {
          btn.innerHTML = '<i class="bi bi-check-lg"></i>';
          updateCartBadge(data.cart_count);
          setTimeout(function () {
            btn.innerHTML = original;
          }, 1500);
        } else {
          btn.innerHTML = original;
          showToast(data.error || 'Could not add to cart.', 'danger');
        }
      })
      .catch(function (err) {
        btn.disabled = false;
        btn.innerHTML = original;
        showToast('Network error. Please try again.', 'danger');
        console.error('[Cart] Add error:', err);
      });
  } else {
    fetch('/cart/add', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': csrfToken,
      },
      body: JSON.stringify({ product_id: productId, quantity: quantity }),
    })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (data.success) {
          updateCartBadge(data.cart_count);
        } else {
          showToast(data.error || 'Could not add to cart.', 'danger');
        }
      })
      .catch(function (err) {
        console.error('[Cart] Add error:', err);
      });
  }
}

// ----- Toast Notification --------------------------------
function showToast(message, type) {
  type = type || 'info';
  const container = document.getElementById('toast-container') || createToastContainer();
  const toast = document.createElement('div');
  toast.className = 'toast align-items-center text-bg-' + type + ' border-0 show mb-2';
  toast.setAttribute('role', 'alert');
  toast.setAttribute('aria-live', 'assertive');
  toast.innerHTML = '<div class="d-flex">' +
    '<div class="toast-body small">' + message + '</div>' +
    '<button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast" aria-label="Close"></button>' +
    '</div>';
  container.appendChild(toast);
  setTimeout(function () { toast.remove(); }, 4000);
}

function createToastContainer() {
  const el = document.createElement('div');
  el.id = 'toast-container';
  el.className = 'position-fixed bottom-0 start-50 translate-middle-x p-3';
  el.style.zIndex = '1055';
  document.body.appendChild(el);
  return el;
}

// ----- Quantity Stepper (generic) ------------------------
document.addEventListener('DOMContentLoaded', function () {

  // Add to cart buttons (product cards)
  document.querySelectorAll('.add-to-cart-btn').forEach(function (btn) {
    btn.addEventListener('click', function (e) {
      e.preventDefault();
      const productId = this.dataset.productId;
      addToCart(productId, 1, this);
    });
  });

  // Generic qty stepper (product detail page)
  document.querySelectorAll('.qty-stepper').forEach(function (stepper) {
    const input = stepper.querySelector('.qty-input');
    if (!input) return;

    const maxStock = parseInt(input.getAttribute('max')) || 99;

    stepper.querySelector('.qty-minus') && stepper.querySelector('.qty-minus').addEventListener('click', function () {
      const val = parseInt(input.value) || 1;
      if (val > 1) input.value = val - 1;
    });

    stepper.querySelector('.qty-plus') && stepper.querySelector('.qty-plus').addEventListener('click', function () {
      const val = parseInt(input.value) || 1;
      if (val < maxStock) input.value = val + 1;
    });

    input.addEventListener('change', function () {
      let val = parseInt(this.value) || 1;
      if (val < 1) val = 1;
      if (val > maxStock) val = maxStock;
      this.value = val;
    });
  });

  // OTP auto-submit on 6th digit
  const otpInput = document.getElementById('otp-code');
  if (otpInput) {
    otpInput.addEventListener('input', function () {
      const digits = this.value.replace(/\D/g, '');
      this.value = digits.slice(0, 6);
      if (digits.length >= 6) {
        const form = this.closest('form');
        if (form) form.submit();
      }
    });
  }

  // Auto-dismiss flash alerts after 5 seconds
  document.querySelectorAll('.alert.alert-dismissible').forEach(function (alert) {
    setTimeout(function () {
      const bsAlert = bootstrap.Alert.getOrCreateInstance(alert);
      bsAlert.close();
    }, 5000);
  });
});
