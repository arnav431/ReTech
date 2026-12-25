document.addEventListener('DOMContentLoaded', () => {
  const form = document.querySelector('#listing');
  const box = form.elements.description;
  const status = document.querySelector('#draft-status');
  const ai = document.querySelector('#ai-draft');
  const basic = document.querySelector('#basic-draft');

  function details() {
    const data = {};
    for (const key of ['brand', 'model', 'category', 'storage', 'color', 'condition']) {
      const field = form.elements[key];
      if (/^(?:other|none|null|n\/a|unknown|not applicable|not available|not specified|undefined)?$/i.test(field.value.trim())) continue;
      data[key] = (field.selectedOptions?.[0]?.text || field.value).trim();
    }
    if (!data.model) {
      status.textContent = 'Enter the device model first.';
      form.elements.model.focus();
      return;
    }
    if (box.value.trim() && !confirm('Replace the current description?')) return;
    return data;
  }

  basic.addEventListener('click', () => {
    const data = details();
    if (!data) return;
    const name = [data.brand, data.model].filter(Boolean).join(' ');
    const extras = ['category', 'storage', 'color', 'condition']
      .filter(key => data[key])
      .map(key => key[0].toUpperCase() + key.slice(1) + ': ' + data[key]);
    box.value = [name, ...extras].join('\n');
    status.textContent = 'Basic draft created from your details. No AI used.';
  });

  ai.addEventListener('click', async () => {
    const data = details();
    if (!data) return;
    const previous = box.value;
    ai.disabled = basic.disabled = true;
    status.textContent = 'Generating description…';
    try {
      const response = await apiFetch('/api/generate-specs', {
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)
      });
      const result = await response.json();
      if (!response.ok || !result.description) {
        status.textContent = result.message || 'Could not generate a description.';
        return;
      }
      if (previous !== box.value) {
        status.textContent = 'Your edits have been kept. Generate again to replace them.';
        return;
      }
      box.value = result.description;
      box.rows = Math.min(20, result.description.split('\n').length + 3);
      status.textContent = 'AI draft ready. Verify specs against your exact model and region before publishing.';
    } catch {
      status.textContent = 'Unable to reach the generator. Try a basic draft.';
    } finally {
      ai.disabled = basic.disabled = false;
    }
  });
});
