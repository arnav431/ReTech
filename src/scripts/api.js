function apiFetch(path, options) {
  const headers = new Headers(options.headers);
  headers.set('X-CSRFToken', document.querySelector('meta[name="csrf-token"]').content);
  return fetch(path, {...options, headers, mode: 'same-origin'});
}

async function removeListing() {
  if (!confirm('Permanently remove this listing?')) return;
  const response = await apiFetch('/api/products/' + window.productData.id, {method: 'DELETE'});
  if (response.ok) location.assign('/shop');
  else alert('Could not remove listing. Refresh and try again.');
}
