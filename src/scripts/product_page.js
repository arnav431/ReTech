// Product page dynamic rendering
window.addEventListener('DOMContentLoaded', function() {
  // Get product data from template context
  const product = window.productData || {};

  // If product is injected as JSON, use it
  if (!product.id && window.PRODUCT_JSON) {
    Object.assign(product, window.PRODUCT_JSON);
  }

  // Set fields
  const hero = document.getElementById('product-image');
  hero.src = product.image || '/src/images/default-product.png';
  hero.alt = product.name || 'Device';
  const thumbnails = document.querySelectorAll('#product-gallery button');
  thumbnails.forEach((button, index) => {
    button.addEventListener('click', () => {
      hero.src = button.querySelector('img').src;
      hero.alt = product.name + ', photo ' + (index + 1);
      thumbnails.forEach(item => item.setAttribute('aria-pressed', String(item === button)));
    });
  });
  document.getElementById('product-name').textContent = product.name || '';
  document.getElementById('product-brand').textContent = product.brand || '';
  document.getElementById('product-price').textContent = product.price ? `₹${product.price}` : '';
  document.getElementById('product-original-price').textContent = product.original_price ? `₹${product.original_price}` : '';
  document.getElementById('product-discount').textContent = product.discount_percentage ? `-${product.discount_percentage}%` : '';
  document.getElementById('product-rating').textContent = product.rating || '0';
  document.getElementById('product-reviews').textContent = product.reviews || '0';
  document.getElementById('product-condition').textContent = product.condition || '';
  document.getElementById('product-stock').textContent = product.stock || '';

  // Tags
  const tagsDiv = document.getElementById('product-tags');
  if (Array.isArray(product.tags)) {
    tagsDiv.innerHTML = '';
    product.tags.forEach(tag => {
      const span = document.createElement('span');
      span.className = 'bg-gray-200 text-gray-700 px-2 py-1 rounded text-xs mr-1 mb-1';
      span.textContent = tag;
      tagsDiv.appendChild(span);
    });
  }

  // Description
  const description = product.description || '';
  const sections = description.split(/\r?\nSpecifications\r?\n/);
  const rows = sections.length === 2 ? sections[1].trim().split(/\r?\n/) : [];
  const formatted = rows.length && rows.every(row => /^- [^:]+: .+/.test(row));
  document.getElementById('product-description').textContent = formatted ? sections[0] : description;

  // Specs
  const specsList = document.getElementById('product-specs');
  const specs = new Map();
  if (formatted) {
    for (const row of rows) {
      const key = row.slice(2, row.indexOf(':'));
      specs.set(key.toLowerCase(), row.slice(2));
    }
  }
  for (const [key, value] of Object.entries(product.specs || {})) {
    if (value) specs.set(key.toLowerCase(), `${key.charAt(0).toUpperCase() + key.slice(1)}: ${value}`);
  }
  specsList.replaceChildren();
  for (const text of specs.values()) {
    const li = document.createElement('li');
    li.textContent = text;
    specsList.appendChild(li);
  }
});
