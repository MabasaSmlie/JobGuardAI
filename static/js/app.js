const menu = document.querySelector('.menu');
menu.addEventListener('click', () => {
  const open = menu.getAttribute('aria-expanded') === 'true';
  menu.setAttribute('aria-expanded', String(!open));
});

const checker = document.querySelector('[data-analyse]');
if (checker) {
  const advert = checker.elements.advert;
  const count = document.querySelector('#count');
  const submit = checker.querySelector('[type="submit"]');
  const loading = checker.querySelector('.loading');
  const updateCount = () => {
    count.textContent = `${advert.value.length.toLocaleString()} / 12,000`;
  };

  advert.addEventListener('input', updateCount);
  checker.querySelector('[data-clear]').addEventListener('click', () => {
    checker.elements.title.value = '';
    checker.elements.company.value = '';
    advert.value = '';
    updateCount();
    advert.focus();
  });
  checker.addEventListener('submit', () => {
    submit.disabled = true;
    loading.hidden = false;
  });
  window.addEventListener('pageshow', () => {
    submit.disabled = false;
    loading.hidden = true;
    updateCount();
  });
}

document.querySelectorAll('[data-confirm]').forEach((form) => {
  form.addEventListener('submit', (event) => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
});

const motion = window.matchMedia('(prefers-reduced-motion: no-preference)');
if (motion.matches && 'IntersectionObserver' in window) {
  const reveal = new IntersectionObserver((entries, observer) => {
    entries.forEach(({isIntersecting, target}) => {
      if (!isIntersecting) return;
      target.classList.add('revealed');
      observer.unobserve(target);
    });
  }, {threshold: 0.18});

  document.querySelectorAll('[data-reveal]').forEach((element) => reveal.observe(element));
}