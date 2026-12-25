document.addEventListener('DOMContentLoaded', function() {
  const submitBtn = document.getElementById('submit-listing-btn');
  const photo = document.getElementById('device-photo');
  const preview = document.getElementById('device-preview');
  const drop = document.getElementById('photo-drop');
  const feedback = document.getElementById('photo-feedback');
  const photos = [];
  let main = null;
  const form = document.getElementById('listing');
  const listing = form.dataset.listing ? JSON.parse(form.dataset.listing) : null;
  const submitLabel = submitBtn.textContent.trim();
  if (listing) {
    const values = {...listing, ...listing.specs, model: listing.name, expected_price: listing.price};
    for (const key of ['brand', 'category', 'model', 'condition', 'color', 'storage', 'expected_price', 'original_price', 'description', 'age']) {
      const field = form.elements.namedItem(key);
      let value = String(values[key] ?? '');
      if (field instanceof HTMLSelectElement) {
        const option = Array.from(field.options).find(o => o.value.toLowerCase() === value.toLowerCase());
        if (option) value = option.value;
        else field.add(new Option(value, value));
      }
      if (key !== 'age' || value) field.value = value;
    }
    form.elements.age.dispatchEvent(new Event('input'));
    form.elements.description.rows = Math.min(20, listing.description.split('\n').length + 4);
    listing.photos.forEach((url, index) => photos.push({url, index}));
    main = photos[0] || null;
    renderPhotos();
  }

  function renderPhotos() {
    preview.replaceChildren();
    document.getElementById('photo-count').textContent = photos.length + ' / 6';
    feedback.textContent = photos.length
      ? 'Choose a main photo for your shop card. Buyers can view all photos on the listing.'
      : 'Show the front, back and any signs of wear. Hide serial numbers.';
    photos.forEach((item, index) => {
      const tile = document.getElementById('photo-tile').content.cloneNode(true);
      const [select, remove] = tile.querySelectorAll('button');
      select.querySelector('img').src = item.url;
      select.setAttribute('aria-label', 'Use photo ' + (index + 1) + ' as main photo');
      select.setAttribute('aria-pressed', String(item === main));
      select.querySelector('span span').textContent = item === main ? 'Main photo' : 'Make main';
      select.onclick = () => {
        main = item;
        renderPhotos();
        preview.children[index].firstElementChild.focus();
      };
      remove.setAttribute('aria-label', 'Remove photo ' + (index + 1));
      remove.onclick = () => {
        if (item.file) URL.revokeObjectURL(item.url);
        photos.splice(index, 1);
        if (main === item) main = photos[0] || null;
        renderPhotos();
        (preview.children[Math.min(index, photos.length - 1)]?.lastElementChild || photo).focus();
      };
      preview.append(tile);
    });
  }

  function addPhotos(files) {
    let error = '';
    for (const file of files) {
      if (photos.length >= 6) {
        error = 'Six photos added. Remove one to add another.';
        break;
      }
      if (!file.size || file.size > 5 * 1024 * 1024 || !['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
        error = 'Some files were skipped. Choose JPG, PNG or WebP up to 5 MB each.';
        continue;
      }
      photos.push({file, url: URL.createObjectURL(file)});
      main ||= photos[0];
    }
    renderPhotos();
    if (error) feedback.textContent = error;
  }

  photo.onchange = () => {
    addPhotos(photo.files);
    photo.value = '';
  };
  drop.ondragover = event => {
    event.preventDefault();
    drop.classList.add('ring-2', 'ring-green-600');
  };
  drop.ondragleave = () => drop.classList.remove('ring-2', 'ring-green-600');
  drop.ondrop = event => {
    event.preventDefault();
    drop.classList.remove('ring-2', 'ring-green-600');
    addPhotos(event.dataTransfer.files);
  };
  document.querySelector('#listing').addEventListener('submit', async function(event) {
    event.preventDefault();
    submitBtn.disabled = true;
    submitBtn.innerHTML = 'Submitting...';
    try {
      const body = new FormData(this);
      if (listing) {
        body.set('revision', listing.revision || '');
        body.set('keep_photos', JSON.stringify(photos.filter(p => !p.file).map(p => p.index)));
      }
      for (const item of photos) if (item.file) body.append('photo', item.file);
      if (main) body.set('main_photo', String(photos.indexOf(main)));
      const res = await apiFetch(this.getAttribute('action'), {
        method: 'POST',
        body
      });
      if (res.status === 413) throw new Error('Choose up to six photos of 5 MB each.');
      if (res.status === 404) throw new Error('This listing is no longer available for editing.');
      const result = await res.json();
      if(result.status === 'success') {
        if ('BroadcastChannel' in window) {
          const channel = new BroadcastChannel('retech-listings');
          channel.postMessage('updated');
          channel.close();
        }
        window.location.href = '/product/' + result.product_id;
      } else {
        alert(result.message || 'Failed to submit listing.');
      }
    } catch(e) {
      alert('Error: ' + e.message);
    }
    submitBtn.disabled = false;
    submitBtn.textContent = submitLabel;
  });
});
