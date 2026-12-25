document.addEventListener('click', event => {
  const button = event.target.closest('[data-action]');
  if (!button) return;
  switch (button.dataset.action) {
    case 'theme': toggleDarkMode(); break;
    case 'remove-listing': removeListing(); break;
    case 'back': history.back(); break;
    case 'password': togglePassword('passwordInput', 'passwordToggleIcon'); break;
    case 'confirm-password': togglePassword('confirmPasswordInput', 'confirmPasswordToggleIcon'); break;
  }
});
document.addEventListener('submit', event => {
  if (event.target.matches('[data-confirm-sale]') &&
      !confirm('Confirm this sale? This permanently closes the listing.')) event.preventDefault();
});
document.getElementById('deviceAge')?.addEventListener('input', event => updateDeviceAge(event.target.value));
document.querySelectorAll('img[data-avatar]').forEach(img => {
  img.addEventListener('error', () => img.remove());
  if (img.complete && !img.naturalWidth) img.remove();
});
