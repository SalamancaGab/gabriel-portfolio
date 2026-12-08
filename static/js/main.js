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
// ---------- Contact form ----------
const form = document.getElementById('contact-form');
const statusText = document.getElementById('form-status');
const button = form.querySelector('button');

form.addEventListener('submit', async (event) => {
  event.preventDefault();

  button.disabled = true;
  button.textContent = 'Sending...';
  statusText.textContent = '';

  try {
    const response = await fetch(form.action, {
      method: 'POST',
      body: new FormData(form),
      headers: {
        'Accept': 'application/json'
      }
    });

    if (response.ok) {
      statusText.textContent =
        'Thanks! Your message was sent successfully.';
      form.reset();
    } else if (response.status === 429) {
      statusText.textContent =
        'Too many submissions. Please try again later.';
    } else {
      statusText.textContent =
        'Unable to send your message. Please try again.';
    }
  } catch (error) {
    statusText.textContent =
      'Connection error. Please try again.';
  } finally {
    button.disabled = false;
    button.textContent = 'Send';
  }
});