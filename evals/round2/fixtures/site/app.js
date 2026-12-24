document.querySelector('form').addEventListener('submit', function (e) {
  e.preventDefault();
  document.getElementById('thanks').textContent = 'Thanks, we will confirm by email.';
});
initCarousel();
