// ---------- Skill bar lengths ----------
const bars = document.querySelectorAll('.bar');
bars.forEach((bar) => bar.style.setProperty('--level', `${bar.dataset.width}%`));

// ---------- Scroll animations ----------
if ('IntersectionObserver' in window) {
  document.documentElement.classList.add('animate');

  const observer = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting) return;
      // For a skill, watch its track and animate the bar inside it
      const target = entry.target.matches('.track') ? entry.target.firstElementChild : entry.target;
      target.classList.add('visible');
      observer.unobserve(entry.target);
    });
  }, { threshold: 0.15 });

  document.querySelectorAll('.reveal, .track').forEach((el) => observer.observe(el));
}

// ---------- Contact form ----------
const form = document.getElementById('contact-form');
const statusText = document.getElementById('form-status');
const button = form.querySelector('button');

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  form.querySelectorAll('[aria-invalid]').forEach((el) => el.removeAttribute('aria-invalid'));
  button.disabled = true;
  button.textContent = 'Sending';
  statusText.textContent = '';

  try {
    const response = await fetch(form.getAttribute('action'), {
      method: 'POST',
      body: new FormData(form),
      headers: { 'X-Requested-With': 'fetch' },
    });
    const result = await response.json();

    if (result.ok) {
      form.reset();
      statusText.textContent = result.message;
    } else {
      const errors = Object.entries(result.errors || {});
      errors.forEach(([name]) => form.elements[name].setAttribute('aria-invalid', 'true'));
      statusText.textContent = errors.length ? errors.map(([, text]) => text).join(' ') : result.message;
    }
  } catch (error) {
    statusText.textContent = 'Your message was not confirmed. Reload the page and try again, or email me.';
  } finally {
    button.disabled = false;
    button.textContent = 'Send';
  }
});
